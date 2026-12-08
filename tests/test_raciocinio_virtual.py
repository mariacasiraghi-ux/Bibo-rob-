import contextlib
import io
import json
import os
import unittest
from unittest.mock import patch

from cerebro import api
import ia_gemini


class RaciocinioVirtual(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(api.app.config, {"TESTING": True, "BIBOU_TESTAR_CONTEXTO_ONLINE": True}))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        controlador = api.ControladorBibo()
        self.esp = controlador.esp32
        self.addCleanup(self.esp.fechar)
        self.enterContext(patch.multiple(
            api, controlador=controlador, controle_lock=self.esp.estado_lock,
            sessao_controle_ativa=None, geracao_controle=0, sequencia_controle=0, ciclo_sessao=None
        ))
        self.gateway = ia_gemini.IAGeminiBibo()
        self.enterContext(patch.object(api.bibo.inteligencia, "ia_gemini", self.gateway))
        self.chave = self.enterContext(patch.object(ia_gemini, "obter_chave_gemini", return_value=""))
        self.sdk = self.enterContext(patch.object(ia_gemini.genai, "Client"))
        self.gerar = self.sdk.return_value.models.generate_content
        self.enviar = self.enterContext(patch.object(controlador, "enviar_comando", wraps=controlador.enviar_comando))
        self.cliente = api.app.test_client()

    def perguntar(self, texto, anteriores=(), perfil=None):
        resposta = self.cliente.post("/api/conversar", json={
            "mensagem": texto,
            "historico": [{"role": "user", "texto": item} for item in anteriores],
            "perfil": perfil or {}
        })
        self.assertEqual(resposta.status_code, 200)
        return resposta.json

    def test_aritmetica_offline_com_prioridade_fracao_e_divisao_por_zero(self):
        for pergunta, esperado in (
            ("Quanto e 2 + 3 * 4?", "14"),
            ("Calcule (8 + 4) / 2", "6"),
            ("Calcule 1,5 vezes 2", "3"),
            ("Calcule 1 / 3", "1/3"),
            ("Quanto e 20% de 50?", "10"),
            ("Quanto e 7 / 0?", "por zero"),
            ("Tenho 7 lapis e ganhei 3. Quantos tenho agora?", "10")
        ):
            with self.subTest(pergunta=pergunta):
                resposta = self.perguntar(pergunta)
                self.assertEqual(resposta["origem"], "raciocinio_local")
                self.assertIn(esperado, resposta["texto"])
        self.sdk.assert_not_called()

    def test_logica_encadeia_premissas_sem_inverter_a_regra(self):
        resposta = self.perguntar(
            "Todo gato e mamifero. Todo mamifero e animal. Mimi e gato. Mimi e animal?"
        )
        self.assertIn("Sim, pelas premissas", resposta["texto"])
        resposta = self.perguntar("Se todo gato e mamifero e Mimi e gato, Mimi e mamifero?")
        self.assertIn("Sim, pelas premissas", resposta["texto"])
        insuficiente = self.perguntar(
            "Todo gato e mamifero. Mimi e mamifero. Mimi e gato?"
        )
        self.assertIn("bastam para concluir", insuficiente["texto"])
        self.sdk.assert_not_called()

    def test_deducoes_da_validacao_manual_usam_origem_local(self):
        self.chave.return_value = "ficticia"
        frases = (
            "Todo rob\u00f4 precisa de energia. BIBOU \u00e9 um rob\u00f4. Ent\u00e3o, o BIBOU precisa de energia?",
            "Todos os gatos s\u00e3o mam\u00edferos. Mimi \u00e9 um gato. Mimi \u00e9 um mam\u00edfero?"
        )
        for frase in frases:
            with self.subTest(frase=frase):
                resposta = self.perguntar(frase)
                self.assertEqual(resposta["origem"], "raciocinio_local")
                self.assertTrue(resposta["texto"].startswith("Sim, pelas premissas"))
                self.assertNotIn("comando", resposta)
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_deducoes_encadeiam_predicados_artigos_plural_e_nomes_compostos(self):
        frases = (
            "Todas as plantas usam agua. A Rosa do Jardim e uma planta. Logo, a Rosa do Jardim usa agua?",
            "Todos os pardais sao aves. Toda ave e um animal. Nino e um pardal. Podemos concluir que Nino e um animal?",
            "Todo aparelho requer energia. O Radio Azul e um aparelho. Portanto, o Radio Azul precisa de energia?",
            "Nenhum quadrado e um circulo. A Peca Azul e um quadrado. A Peca Azul nao e um circulo?"
        )
        for frase in frases:
            with self.subTest(frase=frase):
                resposta = self.perguntar(frase)
                self.assertEqual(resposta["origem"], "raciocinio_local")
                self.assertTrue(resposta["texto"].startswith("Sim, pelas premissas"))
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_deducoes_identificam_contradicao_negacao_e_premissas_insuficientes(self):
        for frase, esperado in (
            ("Todo gato e mamifero. Nenhum gato e mamifero. Mimi e gato. Mimi e mamifero?", "entram em conflito"),
            ("Todo gato e mamifero. Mimi e gato. Mimi nao e mamifero. Mimi e gato?", "entram em conflito"),
            ("Nenhum gato e ave. Mimi e gato. Mimi e ave?", "conclus\u00e3o oposta"),
            ("Todos os gatos sao mamiferos. Mimi e um mamifero. Mimi e um gato?", "bastam para concluir"),
            ("Todo gato e mamifero. Acho que Mimi e gato. Mimi e mamifero?", "bastam para concluir"),
            ("Todo gato e mamifero. Na minha opiniao, Mimi e gato. Mimi e mamifero?", "bastam para concluir")
        ):
            with self.subTest(frase=frase):
                resposta = self.perguntar(frase)
                self.assertEqual(resposta["origem"], "raciocinio_local")
                self.assertIn(esperado, resposta["texto"])
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_premissa_hipotetica_sobre_o_bibou_nao_vira_leitura_ou_acao(self):
        self.cliente.post("/api/sensores", json={"bateria": 57})
        resposta = self.perguntar(
            "Suponha que todo robo e carregado. BIBOU e um robo. BIBOU e carregado?"
        )
        self.assertIn("pelas premissas", resposta["texto"])
        self.assertNotIn("%", resposta["texto"])
        estado = self.esp.consultar_estado()
        self.assertEqual(estado["leituras"]["bateria"]["nivel"], 57)
        self.assertIsNone(estado["gesto"])
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_causa_hipotetica_explicita_condicao_e_consequencia(self):
        resposta = self.perguntar("Se chover, entao o chao molha. O que acontece?")
        self.assertEqual(resposta["origem"], "raciocinio_local")
        self.assertIn("se chover", resposta["texto"])
        self.assertIn("o chao molha", resposta["texto"])
        self.assertIn("depende", resposta["texto"])
        self.enviar.assert_not_called()

    def test_comparacao_aplica_criterio_e_pede_dado_quando_falta(self):
        resposta = self.perguntar("A custa 10 reais e B custa 15 reais. Qual e mais barata?")
        self.assertIn("A", resposta["texto"])
        self.assertIn("R$ 5,00", resposta["texto"])
        self.assertIn("crit", self.perguntar("Qual e a melhor opcao, A ou B?")["texto"])
        self.sdk.assert_not_called()

    def test_contextos_de_perfis_e_sem_perfil_nao_compartilham_premissas(self):
        gabi = self.perguntar("E se eu ganhar mais 3?", ["Tenho 7 fichas"], {"nome": "Lina"})
        duda = self.perguntar("E se eu ganhar mais 3?", ["Tenho 12 fichas"], {"nome": "Caio"})
        sem_perfil = self.perguntar("E se eu ganhar mais 3?")
        self.assertIn("10 (7 + 3)", gabi["texto"])
        self.assertIn("15 (12 + 3)", duda["texto"])
        self.assertIn("quantidade inicial", sem_perfil["texto"])
        self.assertIn("quantidade inicial", self.perguntar(
            "E se eu ganhar 3 moedas?", ["Tenho 7 fichas"], {"nome": "Lina"}
        )["texto"])
        self.sdk.assert_not_called()

    def test_hipotese_de_bateria_nao_muda_estado_nem_vira_comando(self):
        self.cliente.post("/api/sensores", json={"bateria": 57})
        resposta = self.perguntar("Se a bateria do BIBOU cair para 5%, o que acontece?")
        self.assertIn("5%", resposta["texto"])
        self.assertIn("seria bloqueada", resposta["texto"])
        self.assertNotIn("comando", resposta)
        self.assertEqual(self.esp.consultar_estado()["leituras"]["bateria"]["nivel"], 57)
        self.enviar.assert_not_called()
        self.sdk.assert_not_called()

    def test_hipoteses_operacionais_priorizam_cenario_sobre_deducoes_do_historico(self):
        self.chave.return_value = "ficticia"
        self.cliente.post("/api/sensores", json={"bateria": 57})
        anterior = self.esp.consultar_estado()
        deducao_anterior = ["Todo gato e mamifero. Mimi e gato. Mimi e mamifero?"]
        casos = (
            ("Se a sua bateria cair para 5%, o que acontece?", ("5%", "seria bloqueada")),
            ("O que aconteceria se voc\u00ea ficasse com 5% de bateria?", ("5%", "seria bloqueada")),
            ("E se sua bateria chegasse a 18%?", ("18%", "retorno autom\u00e1tico")),
            ("O que aconteceria se voc\u00ea encontrasse um obst\u00e1culo?", ("obst\u00e1culo", "pararia")),
            ("E se sua base de carregamento estivesse indispon\u00edvel?", ("retorno para recarga falharia", "interrompida"))
        )
        for perfil, historico in (({"nome": "Lina"}, deducao_anterior), ({"nome": "Caio"}, [])):
            for frase, trechos in casos:
                with self.subTest(perfil=perfil["nome"], frase=frase):
                    resposta = self.perguntar(frase, historico, perfil)
                    self.assertEqual(resposta["origem"], "raciocinio_local")
                    for trecho in trechos:
                        self.assertIn(trecho, resposta["texto"])
                    self.assertNotIn("comando", resposta)
                    self.assertEqual(self.esp.consultar_estado(), anterior)
                    self.assertTrue(self.esp.estacao.disponivel)
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_hipotese_consulta_os_limites_configurados_e_preserva_deducao(self):
        with patch.object(self.esp.monitor_bateria, "limite_critico", 6):
            resposta = self.perguntar("Como ficaria se voc\u00ea estivesse com 7 por cento de bateria?")
            self.assertIn("retorno autom\u00e1tico", resposta["texto"])
        resposta = self.perguntar("E se sua bateria ca\u00edsse?")
        self.assertIn("Qual percentual", resposta["texto"])
        resposta = self.perguntar("Mimi e mamifero?", ["Todo gato e mamifero.", "Mimi e gato."])
        self.assertIn("Sim, pelas premissas", resposta["texto"])
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_bateria_agora_le_retrato_novo_apos_hipotese_e_pausa_do_gemini(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = "Minha bateria est\u00e1 em 57%."
        perfil = {"nome": "Lina"}
        hipotese = "O que aconteceria se a bateria ca\u00edsse para 5%?"
        pergunta = "Qual \u00e9 o n\u00edvel da sua bateria agora?"
        self.cliente.post("/api/sensores", json={"bateria": 57})
        resposta = self.perguntar(hipotese, perfil=perfil)
        self.assertEqual(resposta["origem"], "raciocinio_local")
        self.assertIn("5%", resposta["texto"])
        primeiro = self.perguntar(pergunta, [hipotese], perfil)
        self.assertEqual(primeiro["origem"], "estado_local")
        self.assertIn("57%", primeiro["texto"])

        self.cliente.post("/api/sensores", json={"bateria": 83})
        self.gateway.bloqueado_ate = ia_gemini.time.monotonic() + 15
        self.gateway.motivo = "servico_indisponivel"
        # Reproduz o historico da interface, inclusive a resposta anterior do BIBOU.
        historico = [{"role": "user", "texto": hipotese},
                     {"role": "model", "texto": resposta["texto"]},
                     {"role": "user", "texto": pergunta},
                     {"role": "model", "texto": primeiro["texto"]}]
        with patch.object(self.gateway, "responder", wraps=self.gateway.responder) as gemini:
            for chave in ("ficticia", ""):
                self.chave.return_value = chave
                nova = self.cliente.post("/api/conversar", json={
                    "mensagem": pergunta, "perfil": perfil, "historico": historico
                }).json
                self.assertEqual(nova["origem"], "estado_local")
                self.assertEqual(nova["texto"], "Minha bateria virtual est\u00e1 em 83%.")
            gemini.assert_not_called()
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_consulta_operacional_reconhece_marcadores_de_tempo_sem_confundir_hipotese(self):
        self.cliente.post("/api/sensores", json={"bateria": 83})
        for frase, esperado in (
            ("Qual \u00e9 o n\u00edvel atual da sua bateria?", "83%"),
            ("Quanto de bateria voc\u00ea tem atualmente?", "83%"),
            ("Nesse momento, como est\u00e1 sua bateria?", "83%"),
            ("Pode me dizer agora mesmo o n\u00edvel da sua bateria?", "83%"),
            ("E agora, como est\u00e3o seus sensores?", "Dist\u00e2ncias virtuais"),
            ("Neste momento, voc\u00ea est\u00e1 conectado ao ESP32?", "conectado ao ESP32 virtual"),
            ("Qual \u00e9 seu estado operacional atualmente?", "DISPONIVEL")
        ):
            with self.subTest(frase=frase):
                resposta = self.perguntar(frase, ["Todo gato e mamifero. Mimi e gato."])
                self.assertEqual(resposta["origem"], "estado_local")
                self.assertIn(esperado, resposta["texto"])
        hipotese = self.perguntar("Se a sua bateria cair para 5% agora, o que acontece?")
        self.assertEqual(hipotese["origem"], "raciocinio_local")
        self.assertIn("5%", hipotese["texto"])
        self.assertEqual(self.esp.consultar_estado()["leituras"]["bateria"]["nivel"], 83)
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_recomendacao_considera_obstaculo_carga_e_desconexao(self):
        self.cliente.post("/api/sensores", json={
            "bateria": 57, "distancias": {"frente": 13, "esquerda": 40, "direita": 40}
        })
        self.assertIn("bloqueada", self.perguntar("O que voce recomenda para mover o BIBOU?")["texto"])
        self.cliente.post("/api/sensores", json={
            "bateria": 5, "distancias": {"frente": 40, "esquerda": 40, "direita": 40}
        })
        resposta = self.perguntar("O que voce recomenda para mover o BIBOU?")
        self.assertIn("5%", resposta["texto"])
        self.assertIn("bateria cr", resposta["texto"])
        with patch.object(api.controlador.comunicacao, "conectado", False):
            self.assertIn("confirmar o estado", self.perguntar("O que voce recomenda para mover o BIBOU?")["texto"])
        self.enviar.assert_not_called()
        self.sdk.assert_not_called()

    def test_plano_e_distincao_entre_fato_hipotese_e_opiniao_offline(self):
        plano = self.perguntar("Monte um plano para estudar matematica")
        self.assertEqual(plano["origem"], "raciocinio_local")
        self.assertIn("tr\u00eas passos", plano["texto"])
        self.assertIn("Qual objetivo", self.perguntar("Quero um plano")["texto"])
        tipos = self.perguntar("Qual a diferenca entre fato, hipotese e opiniao?")
        self.assertIn("evid\u00eancia", tipos["texto"])
        self.assertIn("a testar", tipos["texto"])
        self.assertIn("pessoal", tipos["texto"])
        self.enviar.assert_not_called()
        self.sdk.assert_not_called()

    def test_plano_de_gestos_da_validacao_manual_e_local_e_ordenado(self):
        self.chave.return_value = "ficticia"
        with patch.dict(os.environ, {"BIBOU_GEMINI_COMANDOS": "1"}):
            resposta = self.perguntar("Pode fazer um plano: dance, acene e pare")
        self.assertEqual(resposta["origem"], "raciocinio_local")
        self.assertIn("1. Dan\u00e7ar.\n2. Acenar.\n3. Parar.", resposta["texto"])
        self.assertNotIn("comando", resposta)
        self.assertIsNone(self.esp.consultar_estado()["gesto"])
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_estrategia_sugestao_e_organizacao_de_tarefas_offline(self):
        for frase, esperado in (
            ("Sugira uma estrat\u00e9gia para dan\u00e7a e aceno", "1. Dan\u00e7ar.\n2. Acenar."),
            ("Organize estas tarefas: preparar os materiais, montar o cartaz e revisar", "2. montar o cartaz."),
            ("Me d\u00e1 uma sugest\u00e3o para acenar e parar", "1. Acenar.\n2. Parar.")
        ):
            with self.subTest(frase=frase):
                resposta = self.perguntar(frase)
                self.assertEqual(resposta["origem"], "raciocinio_local")
                self.assertIn(esperado, resposta["texto"])
                self.assertNotIn("comando", resposta)
        self.sdk.assert_not_called()
        self.enviar.assert_not_called()

    def test_plano_considera_carga_critica_sem_mudar_estado(self):
        self.cliente.post("/api/sensores", json={"bateria": 5})
        anterior = self.esp.consultar_estado()
        resposta = self.perguntar("Monte um roteiro: dance e pare")
        self.assertIn("bateria est\u00e1 cr\u00edtica", resposta["texto"])
        self.assertEqual(self.esp.consultar_estado(), anterior)
        self.enviar.assert_not_called()

    def test_planejamento_complexo_usa_gemini_so_para_texto_com_contingencia_local(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = "Antes da feira, defina prazos e distribua as tarefas."
        pedido = "Monte um cronograma para a feira com or\u00e7amento e depend\u00eancias"
        with patch.dict(os.environ, {"BIBOU_GEMINI_COMANDOS": "1"}):
            resposta = self.perguntar(pedido)
            self.assertEqual(resposta["origem"], "gemini")
            self.assertIn("defina prazos", resposta["texto"])
            self.assertNotIn("comando", resposta)
            self.assertIsNone(self.gerar.call_args.kwargs["config"].response_schema)
            self.gerar.side_effect = ConnectionError
            resposta = self.perguntar(pedido)
            self.assertEqual(resposta["origem"], "raciocinio_local")
            self.assertIn("tr\u00eas passos", resposta["texto"])
        self.enviar.assert_not_called()

    def test_gemini_recebe_so_contexto_ativo_e_estado_observado(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = "Compare o tempo e a clareza das duas abordagens."
        self.cliente.post("/api/sensores", json={"bateria": 57})
        resposta = self.perguntar("Compare dois roteiros para apresentar o BIBOU", ["Prefiro roteiro curto"], {"nome": "Lina"})
        self.assertEqual(resposta["origem"], "gemini")
        chamada = self.gerar.call_args.kwargs
        conteudo = chamada["contents"]
        self.assertEqual(conteudo[0].parts[0].text, "Prefiro roteiro curto")
        estado = json.loads(conteudo[-1].parts[-1].text.split(": ", 1)[1])
        self.assertEqual(estado["bateria"], 57)
        self.assertIn("premissas", chamada["config"].system_instruction)
        self.enviar.assert_not_called()

    def test_gemini_invalido_ou_indisponivel_pede_dados_sem_executar(self):
        self.chave.return_value = "ficticia"
        for saida in ('{"acoes":["dancar"]}', ["dancar"], "", None):
            with self.subTest(saida=saida):
                self.gerar.return_value.text = saida
                resposta = self.perguntar("Compare formas de organizar a feira")
                self.assertEqual(resposta["origem"], "contingencia")
                self.assertIn("pode informar", resposta["texto"].lower())
                self.assertNotIn("comando", resposta)
        self.gerar.side_effect = ConnectionError
        resposta = self.perguntar("Compare formas de organizar a feira")
        self.assertEqual(resposta["origem"], "contingencia")
        self.assertIn("pode informar", resposta["texto"].lower())
        self.assertIn("13", self.perguntar("Calcule 8 + 5")["texto"])
        self.enviar.assert_not_called()

    def test_sugestao_nao_aciona_catalogo_mas_parada_explicita_preserva_prioridade(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = "Sugiro dancar, acenar e parar."
        with patch.dict(os.environ, {"BIBOU_GEMINI_COMANDOS": "1"}):
            for mensagem in (
                "Sugira um roteiro: dance, acene e pare",
                "Imagine que eu diga dance e depois pare",
                "Pode fazer um plano: dance, acene e pare",
                "Sugestao: dance, acene e pare",
                "Voce recomenda que eu dance ou acene?"
            ):
                self.assertNotIn("comando", self.perguntar(mensagem))
            self.enviar.assert_not_called()
            self.assertEqual(self.perguntar("Dance")["comando"]["acoes_confirmadas"], ["dancar"])
            self.assertEqual(self.perguntar("Por favor, pare")["comando"]["acoes_confirmadas"], ["parar"])
        self.assertIsNone(self.esp.consultar_estado()["gesto"])
