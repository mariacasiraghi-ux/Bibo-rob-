import contextlib
import io
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from cerebro import api
import ia_gemini
from comandos import interpretar_intencao


class ComandosNaturais(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        controlador = api.ControladorBibo()
        self.esp = controlador.esp32
        self.addCleanup(self.esp.fechar)
        self.enterContext(patch.multiple(
            api, controlador=controlador, controle_lock=self.esp.estado_lock,
            sessao_controle_ativa=None, geracao_controle=0, sequencia_controle=0, ciclo_sessao=None
        ))
        self.enterContext(patch.dict(os.environ, {"BIBOU_GEMINI_COMANDOS": "0"}))
        self.gateway = ia_gemini.IAGeminiBibo()
        self.enterContext(patch.object(api.bibo.inteligencia, "ia_gemini", self.gateway))
        self.enterContext(patch.object(ia_gemini, "obter_chave_gemini", return_value=""))
        self.sdk = self.enterContext(patch.object(ia_gemini.genai, "Client"))
        self.enviar = self.enterContext(patch.object(controlador, "enviar_comando", wraps=controlador.enviar_comando))

    def mensagem(self, mensagem, **dados):
        return api.app.test_client().post("/api/conversar", json={
            "mensagem": mensagem, "perfil": {}, "historico": [], **dados
        }).get_json()

    def test_variacoes_sinonimos_abreviacoes_e_erros_leves_offline(self):
        casos = {
            "BIBOU, vc poderia virar a esquerda, pfv?": "esquerda",
            "Da um tchau, por favor!": "acenar",
            "Dace": "dancar",
            "Acne": "acenar",
            "Recuar um pouco": "tras",
            "Por gentileza, va em frente": "frente",
            "Vire pra esq": "esquerda",
            "Vire para a esqerda": "esquerda",
            "Balance a cabeca para mim.": "cabeca",
            "Pode voltar pra base?": "retornar_base",
            "Pode sair da base?": "sair_base",
            "Fique feliz": "feliz",
            "Mostre uma expressao feliz": "feliz"
        }
        for frase, acao in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(interpretar_intencao(frase), ("executar", [acao]))
        self.assertEqual(self.mensagem("BIBOU, vc poderia virar a esquerda, pfv?")["comando"]["acoes_confirmadas"],
                         ["esquerda"])
        self.assertLess(self.esp.consultar_estado()["roda_esquerda"], 0)
        self.sdk.assert_not_called()

    def test_pedidos_exatos_de_bracos_chegam_ao_simulador_sem_ia(self):
        for frase in ("Mexe os bracinhos.", "Movimente os bra\u00e7os, por favor."):
            with self.subTest(frase=frase), patch.object(self.esp, "DURACAO_POSE", 2):
                resposta = self.mensagem(frase)
                self.assertEqual(resposta["comando"]["acoes_confirmadas"], ["bracos"])
                self.enviar.assert_called_with({"sistema": "gestos", "acao": "bracos"})
                estado = self.esp.consultar_estado()
                self.assertEqual(estado["gesto"], "bracos")
                self.assertEqual(estado["articulacoes"]["braco_esquerdo"], 45)
                self.assertEqual(estado["articulacoes"]["braco_direito"], 135)
        self.assertEqual(self.enviar.call_count, 2)
        self.sdk.assert_not_called()

    def test_variacoes_de_bracos_e_conversas_sobre_bracos(self):
        for frase in ("Pode mexer os bracinhos?", "Balanca os bracos", "Agita seus bracinhos",
                      "Erga ambos os bracos", "Voce poderia movimentar o bracinho, pfv?"):
            with self.subTest(frase=frase):
                self.assertEqual(interpretar_intencao(frase), ("executar", ["bracos"]))
        for frase in ("Eu mexo os bracinhos.", "Meu boneco movimenta os bracos.",
                      "Como funciona o movimento dos bracos?"):
            with self.subTest(frase=frase):
                self.assertEqual(interpretar_intencao(frase), ("conversa", []))

    def test_cuidados_com_comandos_de_bracos(self):
        for frase in ("Nao mexa os bracinhos.", "Voce sabe movimentar os bracos?"):
            with self.subTest(frase=frase):
                self.assertNotIn("comando", self.mensagem(frase))
        self.enviar.assert_not_called()
        self.assertEqual(self.mensagem("Dance e depois pare de mexer os bracinhos.")[
            "comando"]["acoes_confirmadas"], ["parar"])
        self.mensagem("Mexe os bracinhos.")
        api.app.test_client().post("/api/sensores", json={"bateria": 5})
        self.assertIsNone(self.esp.consultar_estado()["gesto"])
        self.assertFalse(self.mensagem("Movimente os bracos.")["comando"]["sucesso"])

    def test_negacoes_e_conversa_nao_movem_o_simulador(self):
        for frase in ("Nao dance agora", "Eu nao quero que voce acene", "Nao repita", "Dance e depois nao acene"):
            with self.subTest(frase=frase):
                self.assertEqual(self.mensagem(frase)["origem"], "local")
        for frase in ("Eu gosto de dancar", "Como posso estudar Python?",
                      "Pode me explicar como organizar um projeto?", "Voce dancou ontem?",
                      "Como funciona um sensor?", "O que posso fazer para estudar melhor?"):
            with self.subTest(frase=frase):
                self.assertEqual(interpretar_intencao(frase), ("conversa", []))
        self.enviar.assert_not_called()

    def test_ambiguidade_ou_referencia_ausente_pede_esclarecimento(self):
        for frase in ("Vire", "Dance ou acene?", "Faca isso novamente", "Acene e depois faca aquilo"):
            with self.subTest(frase=frase):
                self.assertIn("Qual", self.mensagem(frase)["texto"])
        self.enviar.assert_not_called()

    def test_consultas_usam_o_estado_central_sem_rede(self):
        api.app.test_client().post("/api/sensores", json={
            "bateria": 57, "distancias": {"frente": 26, "esquerda": 47, "direita": 58}, "inclinacao": 7
        })
        self.assertIn("57%", self.mensagem("Pode me dizer o nivel da bateria?")["texto"])
        sensores = self.mensagem("Como estao os sensores?")["texto"]
        self.assertIn("26 cm", sensores)
        self.assertIn("7\u00b0", sensores)
        self.assertIn("oito", self.mensagem("Quais sao suas capacidades?")["texto"])
        self.enviar.assert_not_called()
        self.sdk.assert_not_called()

    def test_variacoes_de_bateria_usam_leitura_central_com_gemini_configurado(self):
        cliente = api.app.test_client()
        frases = (
            "Qual \xe9 o n\xedvel da sua bateria?",
            "Quanto de bateria voc\xea tem?",
            "Quantos por cento de carga voc\xea tem?",
            "Como est\xe1 sua bateria?",
            "Voc\xea precisa recarregar?"
        )
        with patch.object(ia_gemini, "obter_chave_gemini", return_value="chave-ficticia"):
            self.sdk.return_value.models.generate_content.return_value.text = "Minha bateria est\xe1 cheia."
            for nivel in (57, 86):
                self.assertEqual(cliente.post("/api/sensores", json={"bateria": nivel}).status_code, 200)
                for frase in frases:
                    with self.subTest(nivel=nivel, frase=frase):
                        resposta = self.mensagem(frase, estilo="animado")
                        self.assertEqual(resposta["origem"], "estado_local")
                        self.assertIn(f"{nivel}%", resposta["texto"])
                        self.assertNotIn("cheia", resposta["texto"])
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_consultas_apresentam_as_etapas_da_recarga_virtual_offline(self):
        cliente = api.app.test_client()
        with patch.multiple(self.esp, TEMPO_ATE_BASE=.12, TEMPO_ENCAIXE=.12, TEMPO_PASSO_CARGA=.12):
            cliente.post("/api/sensores", json={"bateria": 5})
            self.assertIn("preciso recarregar", self.mensagem("Voc\xea precisa recarregar?")["texto"])
            cliente.post("/api/sensores", json={"bateria": 99})
            cliente.post("/api/energia", json={"comando": "retornar_base"})
            for etapa, esperado in (
                ("procurando", "procurando"),
                ("encaixando", "encaixando"),
                ("carregando", "recarregando"),
                ("completa", "conclu\xedda")
            ):
                with self.subTest(etapa=etapa), self.esp._condition:
                    self.assertTrue(self.esp._condition.wait_for(lambda: self.esp.recarga == etapa, timeout=2))
                    resposta = self.mensagem("Voc\xea est\u00e1 carregando?")
                    self.assertEqual(resposta["origem"], "estado_local")
                    self.assertIn(esperado, resposta["texto"])
                    self.assertIn("100%" if etapa == "completa" else "99%", resposta["texto"])
        self.sdk.assert_not_called()

    def test_consultas_sobre_sensores_conexao_e_estado_operacional(self):
        api.app.test_client().post("/api/sensores", json={
            "distancias": {"frente": 13, "esquerda": 42, "direita": 80}, "inclinacao": 9
        })
        for frase, trecho in (
            ("Como est\xe3o seus sensores?", "13 cm"),
            ("Qual \xe9 a sua inclina\xe7\xe3o atual?", "9\xb0"),
            ("Voc\xea detecta um obst\xe1culo na frente?", "Detectei um obst\xe1culo"),
            ("Voc\xea est\u00e1 conectado ao ESP32?", "conectado ao ESP32 virtual"),
            ("Qual \xe9 seu estado operacional?", "DISPONIVEL")
        ):
            with self.subTest(frase=frase):
                resposta = self.mensagem(frase)
                self.assertEqual(resposta["origem"], "estado_local")
                self.assertIn(trecho, resposta["texto"])
        self.sdk.assert_not_called()

    def test_estado_indisponivel_nao_gera_nem_inventa_leituras(self):
        with patch.object(api.controlador.comunicacao, "conectado", False):
            self.assertIn("desconectado", self.mensagem("Como est\xe1 sua conex\xe3o?")["texto"])
            for frase in ("Qual o n\xedvel da sua bateria?", "Como est\xe3o seus sensores?",
                          "Qual seu estado operacional?", "Voc\xea precisa recarregar?"):
                resposta = self.mensagem(frase)
                self.assertEqual(resposta["origem"], "estado_local")
                self.assertIn("n\xe3o consigo confirmar", resposta["texto"].lower())
                self.assertNotIn("%", resposta["texto"])
        with patch.object(self.esp, "consultar_estado", side_effect=OSError):
            self.assertIn("N\xe3o consegui confirmar", self.mensagem("Qual sua velocidade?")["texto"])
        estado = self.esp.consultar_estado()
        estado["leituras"]["bateria"]["nivel"] = None
        with patch.object(self.esp, "consultar_estado", return_value=estado):
            resposta = self.mensagem("Como est\xe1 sua bateria?")
            self.assertIn("N\xe3o consegui confirmar", resposta["texto"])
            self.assertNotIn("%", resposta["texto"])
        self.sdk.assert_not_called()

    def test_sequencia_confirma_cada_gesto_apos_o_anterior_terminar(self):
        gestos_antes = []
        enviar = self.enviar._mock_wraps

        def registar(comando):
            gestos_antes.append(self.esp.consultar_estado()["gesto"])
            return enviar(comando)

        with patch.object(self.esp, "DURACAO_POSE", .015):
            self.enviar.side_effect = registar
            dados = self.mensagem("Dance e depois acene")
        self.assertTrue(dados["comando"]["sucesso"])
        self.assertEqual(dados["comando"]["acoes_confirmadas"], ["dancar", "acenar"])
        self.assertEqual(gestos_antes, [None, None])
        self.assertIsNone(self.esp.consultar_estado()["gesto"])

    def test_marcadores_de_repeticao_em_sequencias_preservam_a_ordem(self):
        esperadas = ["dancar", "acenar", "dancar"]
        with patch.object(self.esp, "DURACAO_POSE", .015):
            for marcador in ("novamente", "de novo", "mais uma vez"):
                with self.subTest(marcador=marcador):
                    frase = f"Dance e depois acene e depois dance {marcador}."
                    resposta = self.mensagem(frase, referencia_comando=["cabeca"])
                    self.assertTrue(resposta["comando"]["sucesso"])
                    self.assertEqual(resposta["comando"]["acoes_confirmadas"], esperadas)
        self.assertEqual([chamada.args[0]["acao"] for chamada in self.enviar.call_args_list], esperadas * 3)
        self.sdk.assert_not_called()

    def test_marcadores_preservam_limite_negacao_parada_e_contexto(self):
        quatro = "Dance e depois acene de novo e depois dance novamente e depois acene mais uma vez"
        self.assertEqual(interpretar_intencao(quatro), ("executar", ["dancar", "acenar", "dancar", "acenar"]))
        self.assertEqual(interpretar_intencao(quatro + " e depois dance de novo"), ("ambiguo", []))
        self.assertEqual(interpretar_intencao("Dance e depois nao acene mais uma vez"), ("negado", []))
        self.assertEqual(interpretar_intencao("Dance e depois pare novamente"), ("executar", ["parar"]))
        self.assertEqual(interpretar_intencao("Faca isso mais uma vez", ["acenar"]), ("executar", ["acenar"]))
        self.assertEqual(interpretar_intencao("Mais uma vez"), ("referencia", []))

    def test_repeticao_usa_apenas_contexto_fornecido_e_catalogado(self):
        plano = self.mensagem("Acene")["comando"]["acoes_confirmadas"]
        self.assertEqual(self.mensagem("Faca isso novamente", referencia_comando=plano)["comando"]["acoes_confirmadas"], plano)
        for contexto in (None, ["parar"], ["desconhecido"], [{"acao": "dancar"}]):
            dados = self.mensagem("Repita", referencia_comando=contexto)
            self.assertNotIn("comando", dados)
        self.assertEqual(self.enviar.call_count, 2)

    def test_parada_prioritaria_e_negacao_de_parada(self):
        self.mensagem("Dance")
        resposta = self.mensagem("Nao pare de dancar", somente_parada=True)
        self.assertIn("erro", resposta)
        self.assertEqual(self.esp.consultar_estado()["gesto"], "dancar")
        parada = self.mensagem("Nao acene e pare, pfv", somente_parada=True)
        self.assertEqual(parada["comando"]["acoes_confirmadas"], ["parar"])
        self.assertIsNone(self.esp.consultar_estado()["gesto"])

    def test_parada_concorrente_cancela_sequencia_no_chat(self):
        for frase, dados in (
            ("pare", {"somente_parada": True}),
            ("Por favor, pare", {"somente_parada": True}),
            ("Por favor, pare [[bibou:neutro]]", {"historico": "invalido"}),
        ):
            with self.subTest(frase=frase), ThreadPoolExecutor(max_workers=1) as executor:
                self.enviar.reset_mock()
                sequencia = executor.submit(self.mensagem, "Dance e depois acene")
                with self.esp._condition:
                    self.assertTrue(self.esp._condition.wait_for(lambda: self.esp.gesto == "dancar", timeout=1))
                self.assertTrue(self.mensagem(frase, **dados)["comando"]["sucesso"])
                resultado = sequencia.result(timeout=2)
                self.assertFalse(resultado["comando"]["sucesso"])
                self.assertEqual(resultado["origem"], "contingencia")
                self.assertIn("interrompida", resultado["texto"])
                self.assertEqual([chamada.args[0]["acao"] for chamada in self.enviar.call_args_list],
                                 ["dancar", "parar"])

    def test_409_de_mensagem_sem_parada_nao_cancela_sequencia(self):
        with patch.object(self.esp, "DURACAO_POSE", .06), ThreadPoolExecutor(max_workers=1) as executor:
            sequencia = executor.submit(self.mensagem, "Dance e depois acene")
            with self.esp._condition:
                self.assertTrue(self.esp._condition.wait_for(lambda: self.esp.gesto == "dancar", timeout=1))
            conflito = api.app.test_client().post("/api/conversar", json={
                "mensagem": "Nao pare", "somente_parada": True
            })
            self.assertEqual(conflito.status_code, 409)
            self.assertEqual(conflito.json["codigo"], "aguardando_parada")
            self.assertEqual(sequencia.result(timeout=2)["comando"]["acoes_confirmadas"], ["dancar", "acenar"])

    def test_falha_em_passo_impede_passos_restantes(self):
        receber = self.esp.receber

        def falhar(mensagem):
            if mensagem["comando"]["acao"] == "acenar":
                return {"status": "erro", "mensagem": "Falha virtual de teste"}
            return receber(mensagem)

        with patch.object(self.esp, "receber", side_effect=falhar):
            dados = self.mensagem("Fique feliz e depois acene e depois dance")
        self.assertFalse(dados["comando"]["sucesso"])
        self.assertEqual(dados["comando"]["acoes_confirmadas"], ["feliz"])
        self.assertEqual(dados["texto"], "Falha virtual de teste")
        self.assertEqual(self.enviar.call_count, 2)

    def test_protecoes_e_watchdog_continuam_ativos_em_comandos_naturais(self):
        cliente = api.app.test_client()
        cliente.post("/api/sensores", json={"distancias": {"frente": 10, "esquerda": 50, "direita": 50}})
        self.assertFalse(self.mensagem("Va para frente")["comando"]["sucesso"])
        cliente.post("/api/sensores", json={"distancias": {"frente": 50, "esquerda": 50, "direita": 50}})
        with patch.object(self.esp, "timeout_watchdog", .04):
            self.assertTrue(self.mensagem("Ande para frente")["comando"]["sucesso"])
            with self.esp._condition:
                self.assertTrue(self.esp._condition.wait_for(lambda: self.esp.movimentos.roda_esquerda == 0, timeout=1))
        cliente.post("/api/sensores", json={"bateria": 5})
        self.assertFalse(self.mensagem("Mova os bracos")["comando"]["sucesso"])

    def test_gemini_opcional_usa_catalogo_validado_e_mesmo_controlador(self):
        frase = "Pode inventar uma coreografia?"
        self.assertNotIn("comando", self.mensagem(frase))
        self.sdk.assert_not_called()
        with patch.dict(os.environ, {"BIBOU_GEMINI_COMANDOS": "1"}), patch.object(
            ia_gemini, "obter_chave_gemini", return_value="ficticia"
        ), patch.object(self.esp, "DURACAO_POSE", .015):
            gerar = self.sdk.return_value.models.generate_content
            for candidato in ('{"acoes":["acenar", "abrir_arquivo"]}', '{"acoes":["parar"]}',
                              '{"acoes":[{"sistema":"motores","acao":"frente"}]}', '{"acoes":[]}'):
                gerar.return_value.text = candidato
                self.assertNotIn("comando", self.mensagem(frase))
            self.enviar.assert_not_called()
            gerar.return_value.text = '{"acoes":["dancar", "acenar"]}'
            resposta = self.mensagem(frase)
        self.assertEqual(resposta["interpretacao"], "gemini")
        self.assertEqual(resposta["comando"]["acoes_confirmadas"], ["dancar", "acenar"])
        catalogo = gerar.call_args.kwargs["config"].response_schema["properties"]["acoes"]["items"]["enum"]
        self.assertIn("acenar", catalogo)
        self.assertNotIn("abrir_arquivo", catalogo)
        self.assertEqual(self.enviar.call_count, 2)

    def test_proposta_atrasada_do_gemini_nao_executa_apos_parada(self):
        entrou, liberar = threading.Event(), threading.Event()

        def interpretar(*_):
            entrou.set()
            liberar.wait(timeout=2)
            return ["dancar"]

        with patch.dict(os.environ, {"BIBOU_GEMINI_COMANDOS": "1"}), patch.object(
            self.gateway, "interpretar_acoes", side_effect=interpretar
        ), ThreadPoolExecutor(max_workers=1) as executor:
            futuro = executor.submit(self.mensagem, "Pode inventar uma coreografia?")
            try:
                self.assertTrue(entrou.wait(timeout=1))
                self.assertTrue(self.mensagem("Pare", somente_parada=True)["comando"]["sucesso"])
            finally:
                liberar.set()
            self.assertFalse(futuro.result(timeout=2)["comando"]["sucesso"])
        self.assertEqual([chamada.args[0]["acao"] for chamada in self.enviar.call_args_list], ["parar"])
