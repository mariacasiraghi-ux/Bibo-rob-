import contextlib
import io
import socket
import unittest
from unittest.mock import patch

from cerebro import api
import ia_gemini


class NaturalidadeVirtual(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(api.app.config, {"TESTING": True, "BIBOU_TESTAR_CONTEXTO_ONLINE": True}))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.gateway = ia_gemini.IAGeminiBibo()
        self.enterContext(patch.object(api.bibo.inteligencia, "ia_gemini", self.gateway))
        self.chave = self.enterContext(patch.object(ia_gemini, "obter_chave_gemini", return_value=""))
        self.sdk = self.enterContext(patch.object(ia_gemini.genai, "Client"))
        self.gerar = self.sdk.return_value.models.generate_content
        self.cliente = api.app.test_client()

    def falar(self, mensagem, **dados):
        resposta = self.cliente.post("/api/conversar", json={
            "mensagem": mensagem, "perfil": {}, "historico": [], **dados
        })
        self.assertEqual(resposta.status_code, 200)
        return resposta.json

    def test_saudacao_varia_no_perfil_ativo_e_cortesia_termina_sem_pergunta(self):
        perfil = {"nome": "Lina"}
        primeiro = self.falar("Oi", perfil=perfil, personalidade="divertido")
        historico = [{"role": "model", "texto": primeiro["texto"]}]
        segundo = self.falar("Oi", perfil=perfil, personalidade="divertido", historico=historico)
        self.assertNotEqual(primeiro["texto"], segundo["texto"])
        self.assertIn("[[bibou:feliz]]", segundo["texto"])
        duda = self.falar("Oi", perfil={"nome": "Caio"}, personalidade="tranquilo")
        self.assertIn("Caio", duda["texto"])
        self.assertNotIn("Lina", duda["texto"])
        agradecimento = self.falar("Obrigada", perfil=perfil, personalidade="tranquilo")
        self.assertEqual(agradecimento["texto"], "De nada.")
        self.sdk.assert_not_called()

    def test_continuidade_offline_so_retoma_ultimo_convite_do_contexto_ativo(self):
        noticia = self.falar("Passei na prova!", perfil={"nome": "Lina"})
        historico = [{"role": "user", "texto": "Passei na prova!"},
                     {"role": "model", "texto": noticia["texto"]}]
        gaba = self.falar("Sim", perfil={"nome": "Lina"}, historico=historico)
        self.assertEqual(gaba["origem"], "personalidade_local")
        self.assertIn("Pode contar", gaba["texto"])
        duda = self.falar("Sim", perfil={"nome": "Caio"})
        self.assertEqual(duda["origem"], "contingencia")
        antigo = self.falar("Sim", perfil={"nome": "Lina"}, historico=[
            *historico, {"role": "user", "texto": "Agora quero falar de outra coisa."}
        ])
        self.assertNotIn("Pode contar", antigo["texto"])
        self.sdk.assert_not_called()

    def test_frases_exatas_continuam_localmente_com_rede_externa_bloqueada(self):
        self.chave.return_value = "ficticia"
        inicio = "BIBOU, passei na prova!"
        seguimento = "Foi descobrir que tirei uma nota melhor do que esperava."
        with patch.object(socket, "getaddrinfo", side_effect=OSError("sem rede")) as dns, patch.object(
            socket.socket, "connect", side_effect=OSError("sem rede")
        ) as conectar:
            primeira = self.falar(inicio, perfil={"nome": "Lina"}, personalidade="divertido", historico=[
                {"role": "model", "texto": "Eba, not\u00edcia boa merece um confete virtual! Qual foi a melhor parte?"}
            ])
            self.assertEqual(primeira["texto"], "Que not\u00edcia boa! Parab\u00e9ns. Qual foi a melhor parte?")
            self.assertEqual(primeira["origem"], "personalidade_local")
            historico = [{"role": "user", "texto": inicio}, {"role": "model", "texto": primeira["texto"]}]
            resposta = self.falar(seguimento, perfil={"nome": "Lina"}, historico=historico)
            self.assertEqual(resposta["origem"], "personalidade_local")
            self.assertIn("nota melhor do que esperava", resposta["texto"])
            dns.assert_not_called()
            conectar.assert_not_called()
        self.sdk.assert_not_called()

    def test_sem_contexto_do_perfil_rede_bloqueada_gera_contingencia_e_chat_segue(self):
        self.chave.return_value = "ficticia"
        # Usar o SDK real, com uma chave ficticia e o transporte bloqueado antes de abrir conexao.
        import google.genai
        from google.genai.client import Client
        with patch.object(google.genai, "Client", Client), patch.object(
            api, "obter_chave_gemini", return_value="ficticia"
        ), patch.object(socket, "getaddrinfo", side_effect=OSError("sem rede")) as dns, patch.object(
            socket.socket, "connect", side_effect=OSError("sem rede")
        ) as conectar:
            dados = self.falar("Foi descobrir que tirei uma nota melhor do que esperava.",
                               perfil={"nome": "Caio"})
            self.assertEqual(dados["origem"], "contingencia")
            self.assertEqual(dados["motivo_ia"], "falha_conexao")
            self.assertGreater(dns.call_count + conectar.call_count, 0)
            self.assertEqual(self.cliente.get("/api/status").json["gemini"]["estado"], "falha_conexao")
            self.assertFalse(self.gateway._consulta.locked())
            self.assertEqual(self.falar("Obrigada", perfil={"nome": "Caio"})["origem"], "personalidade_local")
            self.assertEqual(self.falar("Qual e o nivel da sua bateria agora?")["origem"], "estado_local")

    def test_indicador_so_registra_disponivel_apos_resposta_valida(self):
        self.chave.return_value = "ficticia"
        with patch.object(api, "obter_chave_gemini", return_value="ficticia"):
            self.gerar.return_value.text = "Podemos dividir o trabalho em etapas."
            self.assertEqual(self.falar("O que ajuda na hora de estudar em grupo?")["origem"], "gemini")
            self.assertEqual(self.cliente.get("/api/status").json["gemini"]["estado"], "disponivel")
            self.gerar.return_value.text = ""
            resposta = self.falar("Pode explicar essa ideia?")
            self.assertEqual(resposta["origem"], "contingencia")
            self.assertEqual(self.cliente.get("/api/status").json["gemini"]["estado"], "sem_resposta")

    def test_resposta_emocional_pode_encerrar_sem_pergunta(self):
        primeira = self.falar("Passei na prova!", personalidade="tranquilo")
        self.assertEqual(primeira["origem"], "personalidade_local")
        self.assertNotIn("?", primeira["texto"])
        self.assertIn("comemorar", primeira["texto"])

    def test_gemini_conversa_com_moderacao_sem_rotulos_artificiais(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = (
            "**Fato verificado:** D\u00e1 para come\u00e7ar com um desenho. [[bibou:curioso]][[bibou:curioso]]"
            "\nOpini\u00e3o: Depois teste a ideia. [[bibou:feliz]][[bibou:rindo]]"
        )
        dados = self.falar("Como posso preparar meu cartaz?", personalidade="curioso", estilo="objetivo", rosto_no_cliente=True)
        self.assertEqual(dados["origem"], "gemini")
        self.assertNotIn("Fato verificado", dados["texto"])
        self.assertNotIn("Opini\u00e3o:", dados["texto"])
        self.assertNotIn("[[", dados["texto"])
        self.assertEqual(dados["expressao_conversa"], "curioso")
        instrucao = self.gerar.call_args.kwargs["config"].system_instruction
        self.assertIn("uma confirma\u00e7\u00e3o pode caber numa frase", instrucao)
        self.assertIn("somente se ela ajudar", instrucao)
        self.assertIn("depend\u00eancia emocional ou exclusividade", instrucao)
        self.assertIn("Curioso", instrucao)
        self.assertIn("breve e direta", instrucao)

    def test_gemini_preserva_formato_explicito_e_comandos_continuam_locais(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = "Hip\u00f3tese: testar dois materiais."
        dados = self.falar("Classifique esta ideia como hipotese ou opiniao.")
        self.assertEqual(dados["texto"], self.gerar.return_value.text)
        self.gerar.reset_mock()
        self.assertEqual(self.falar("Qual e o nivel da sua bateria agora?")["origem"], "estado_local")
        parada = self.falar("Por favor, pare")
        self.assertTrue(parada["comando"]["sucesso"])
        self.assertEqual(parada["comando"]["acoes_confirmadas"], ["parar"])
        self.gerar.assert_not_called()

    def test_consultas_e_comandos_locais_precedem_gemini_antes_e_durante_pausa(self):
        self.chave.return_value = "ficticia"
        nivel = api.controlador.esp32.consultar_estado()["leituras"]["bateria"]["nivel"]
        casos = {
            "Qual é a sua bateria?": f"{nivel}%",
            "BIBOU, pode me informar a sua carga atual?": f"{nivel}%",
            "Com quantos por cento de bateria você está?": f"{nivel}%",
            "Quero saber o status do simulador.": "Estado atual:",
            "Em que estado você está agora?": "Estado atual:",
            "Você sabe como estão os seus sensores?": "Distâncias virtuais:"
        }
        with patch.object(ia_gemini.time, "monotonic", return_value=100):
            for bloqueio in (0, 105):
                self.gateway.bloqueado_ate = bloqueio
                for frase, esperado in casos.items():
                    with self.subTest(frase=frase, bloqueio=bloqueio):
                        dados = self.falar(frase)
                        self.assertEqual(dados["origem"], "estado_local")
                        self.assertIn(esperado, dados["texto"])
                self.assertEqual(self.falar("Pode parar?")["comando"]["acoes_confirmadas"], ["parar"])
        self.sdk.assert_not_called()

    def test_conhecimento_local_e_contingencia_por_tipo_de_pedido(self):
        self.chave.return_value = "ficticia"
        for frase, esperado in (
            ("Por que o céu é azul?", "atmosfera"),
            ("BIBOU, pode me explicar por que o céu parece azul, por favor?", "atmosfera"),
            ("Como a Lua fica iluminada?", "luz do Sol"),
            ("O que significa inteligência artificial?", "padrões")
        ):
            with self.subTest(frase=frase):
                dados = self.falar(frase, navegador_offline=True)
                self.assertEqual(dados["origem"], "local")
                self.assertIn(esperado, dados["texto"])
        for frase in ("Por que o céu fica vermelho ao entardecer?", "Qual é a vida útil da bateria do meu celular?"):
            dados = self.falar(frase, navegador_offline=True)
            self.assertEqual(dados["origem"], "contingencia")
            self.assertIn("essa pergunta", dados["texto"])
        self.assertIn("retomar", self.falar("Sim", navegador_offline=True)["texto"])
        self.sdk.assert_not_called()

    def test_retomada_sem_pergunta_e_isolamento_de_perfis(self):
        perfis = ({"nome": "Lina"}, {"nome": "Caio"}, {})
        casos = (
            ("Passei na prova!", "Foi descobrir que tirei uma nota melhor do que esperava.", "nota melhor"),
            ("Estou preocupado com a apresentação.", "Além disso, preciso terminar o cartaz.", "preocupação"),
            ("Estou triste com o que aconteceu.", "E depois fiquei em silêncio.", "no seu ritmo")
        )
        for inicio, retomada, esperado in casos:
            with self.subTest(inicio=inicio):
                primeira = self.falar(inicio, perfil=perfis[0], personalidade="tranquilo", navegador_offline=True)
                self.assertNotIn("?", primeira["texto"])
                historico = [{"role": "user", "texto": inicio},
                             {"role": "model", "texto": primeira["texto"], "origem": primeira["origem"]}]
                for perfil in perfis[1:]:
                    dados = self.falar(retomada, perfil=perfil, navegador_offline=True)
                    self.assertEqual(dados["origem"], "contingencia")
                    self.assertNotIn(esperado, dados["texto"])
                dados = self.falar(retomada, perfil=perfis[0], historico=historico, navegador_offline=True)
                self.assertEqual(dados["origem"], "personalidade_local")
                self.assertIn(esperado, dados["texto"])
        self.sdk.assert_not_called()

    def test_contingencia_intermediaria_nao_reativa_convite_antigo(self):
        historico = [
            {"role": "user", "texto": "Passei na prova!"},
            {"role": "model", "texto": "Quer me contar como foi?"},
            {"role": "user", "texto": "Qual é a origem das montanhas?"},
            {"role": "model", "texto": "Posso tentar de novo depois.", "origem": "contingencia"}
        ]
        dados = self.falar("Sim", historico=historico, navegador_offline=True)
        self.assertEqual(dados["origem"], "contingencia")
        self.assertIn("retomar", dados["texto"])

    def test_chamada_direta_com_perfil_nao_herda_nem_altera_historico_legado(self):
        conversa = api.bibo
        legado = [{"role": "user", "texto": "Passei na prova!"},
                  {"role": "model", "texto": "Quer me contar como foi?"}]
        with patch.object(conversa, "historico", legado.copy()):
            resposta = conversa.responder("Sim", perfil={"nome": "Caio"}, navegador_offline=True)
            self.assertEqual(resposta["origem"], "contingencia")
            self.assertEqual(conversa.historico, legado)

    def test_reconexao_recupera_gemini_sem_reiniciar_e_sem_misturar_perfis(self):
        self.chave.return_value = "ficticia"
        pergunta = "Como se formam os cânions?"
        with patch.object(api, "obter_chave_gemini", return_value="ficticia"), patch.object(
            ia_gemini, "time"
        ) as relogio:
            relogio.monotonic.return_value = 100
            self.gerar.side_effect = OSError("sem rede")
            falha = self.falar(pergunta, perfil={"nome": "Lina"})
            self.assertEqual(falha["motivo_ia"], "falha_conexao")
            self.assertIn("atmosfera", self.falar("Por que o céu é azul?")["texto"])
            self.assertEqual(self.falar(pergunta, navegador_offline=True)["origem"], "contingencia")
            self.gerar.assert_called_once()
            relogio.monotonic.return_value = 105
            self.assertEqual(self.cliente.get("/api/status").json["gemini"]["estado"], "pronto_para_tentar")
            self.gerar.side_effect = None
            self.gerar.return_value.text = "Rios podem escavar a rocha ao longo de muito tempo."
            dados = self.falar(pergunta, perfil={"nome": "Caio"}, navegador_offline=False, historico=[
                {"role": "user", "texto": "Quero saber sobre geologia."},
                {"role": "model", "texto": falha["texto"], "origem": "contingencia"}
            ])
            self.assertEqual(dados["origem"], "gemini")
            self.assertEqual(self.cliente.get("/api/status").json["gemini"]["estado"], "disponivel")
            conteudo = self.gerar.call_args.kwargs["contents"]
            self.assertEqual(len(conteudo), 2)
            self.assertEqual(conteudo[0].parts[0].text, "Quero saber sobre geologia.")
            self.assertIn("Caio", conteudo[-1].parts[1].text)
            self.assertNotIn("Lina", str(conteudo))


class ConversaSocialOffline(unittest.TestCase):
    def test_noticias_cortesias_e_reciprocidade_ficam_locais(self):
        from cerebro import api
        cliente = api.app.test_client()
        frases = ("estou bem e você?", "Tô ótima, obrigada! E você, como vai?",
                  "tenho uma notícia", "Olha, trouxe uma novidade para te contar.",
                  "que coisa boa tenho uma noticia", "Posso te contar uma coisa?",
                  "Valeu pela ajuda!", "Até mais, BIBOU!", "Pode me contar uma piada?")
        with patch.object(api.bibo.inteligencia, "responder", side_effect=AssertionError("rede")):
            for frase in frases:
                with self.subTest(frase=frase):
                    resposta = cliente.post("/api/conversar", json={"mensagem": frase,
                                              "navegador_offline": True}).json
                    self.assertEqual(resposta["origem"], "personalidade_local")
                    self.assertNotIn("online", resposta["texto"])

    def test_conversa_web_entrega_expressao_sem_mudar_rosto_antes_do_aceite(self):
        from cerebro import api
        cliente = api.app.test_client()
        rosto = cliente.get("/api/rosto").json
        resposta = cliente.post("/api/conversar", json={"mensagem": "Tenho uma notícia.",
                                   "rosto_no_cliente": True, "navegador_offline": True}).json
        self.assertIn("expressao_conversa", resposta)
        self.assertEqual(cliente.get("/api/rosto").json["expressao"], rosto["expressao"])
        estado = cliente.post("/api/rosto", json={"expressao": resposta["expressao_conversa"]})
        self.assertEqual(estado.status_code, 200)
        self.assertEqual(cliente.get("/api/rosto").json["expressao"], resposta["expressao_conversa"])
        cliente.post("/api/rosto", json={"expressao": rosto["expressao"]})
