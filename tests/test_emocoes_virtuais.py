import contextlib
import io
import unittest
from unittest.mock import patch

from cerebro import api
import ia_gemini


class EmocoesVirtuais(unittest.TestCase):
    def setUp(self):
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

    def dizer(self, mensagem, **dados):
        resposta = self.cliente.post("/api/conversar", json={
            "mensagem": mensagem, "perfil": {}, "historico": [], **dados
        })
        self.assertEqual(resposta.status_code, 200)
        return resposta.json

    def rosto(self):
        return self.cliente.get("/api/rosto").json["expressao"]

    def test_oito_sinais_offline_e_expressoes_simuladas_sem_movimento(self):
        casos = (
            ("Passei na prova!", "alegria", "feliz"),
            ("Estou triste.", "tristeza", "calmo"),
            ("Fiquei surpresa.", "surpresa", "surpreso"),
            ("Estou preocupada com a prova.", "preocupacao", "calmo"),
            ("Descobri algo interessante.", "curiosidade", "curioso"),
            ("Estou frustrada com o trabalho.", "frustracao", "calmo"),
            ("Estou empolgada!", "empolgacao", "animado"),
            ("Estou neutro.", "neutro", "neutro")
        )
        with patch.object(self.esp, "INTERVALO_EXPRESSAO_CONVERSA", 0):
            for frase, sinal, expressao in casos:
                with self.subTest(frase=frase):
                    resposta = self.dizer(frase)
                    self.assertEqual(resposta["origem"], "personalidade_local")
                    self.assertEqual(resposta["sinal_emocional"], sinal)
                    self.assertEqual(resposta["expressao"], expressao)
                    self.assertEqual(self.rosto(), expressao)
                    estado = self.esp.consultar_estado()
                    self.assertEqual((estado["roda_esquerda"], estado["roda_direita"]), (0, 0))
                    self.assertIsNone(estado["gesto"])
        self.sdk.assert_not_called()
        self.assertTrue(all(chamada.args[0]["sistema"] == "rosto" for chamada in self.enviar.call_args_list))

    def test_descobertas_naturais_ativam_curioso_localmente_e_sincronizam(self):
        self.chave.return_value = "ficticia"
        for frase in (
            "BIBOU, descobri algo muito interessante hoje!",
            "Hoje acabei de descobrir uma coisa bem interessante!",
            "Encontrei um detalhe realmente intrigante.",
            "Fiz uma descoberta fascinante.",
            "Fiquei muito curiosa sobre como isso funciona.",
            "Isso despertou minha curiosidade."
        ):
            with self.subTest(frase=frase):
                resposta = self.dizer(frase, personalidade="curioso")
                self.assertEqual(resposta["origem"], "personalidade_local")
                self.assertIn("investigar", resposta["texto"])
                self.assertEqual(resposta["sinal_emocional"], "curiosidade")
                self.assertEqual(resposta["expressao"], "curioso")
                self.assertEqual(self.rosto(), "curioso")
                self.assertEqual(self.cliente.get("/api/status").json["expressao"], "curioso")
        self.sdk.assert_not_called()

    def test_descobertas_respeitam_o_tom_selecionado_sem_gemini(self):
        respostas = {
            self.dizer("Descobri algo muito interessante.", personalidade=tom)["texto"]
            for tom in ("carinhoso", "divertido", "curioso", "tranquilo")
        }
        self.assertEqual(len(respostas), 4)
        self.sdk.assert_not_called()

    def test_descoberta_negada_indireta_ou_ambigua_nao_ativa_curioso(self):
        for frase in (
            "Nao descobri algo interessante hoje.",
            "Descobri algo nada interessante.",
            "Descobri algo interessante, mas nao era bem isso.",
            "Talvez eu tenha descoberto algo muito interessante.",
            "Minha amiga descobriu algo fascinante.",
            "Descobri algo interessante ou foi coincidencia?",
            "Descobri algo interessante, mas fiquei triste."
        ):
            with self.subTest(frase=frase):
                resposta = self.dizer(frase)
                self.assertNotIn("sinal_emocional", resposta)
                self.assertNotEqual(self.rosto(), "curioso")
        self.sdk.assert_not_called()

    def test_personalidades_e_variacao_usam_apenas_o_historico_ativo(self):
        mensagens = {
            self.dizer("Passei na prova!", personalidade=tom)["texto"]
            for tom in ("carinhoso", "divertido", "curioso", "tranquilo")
        }
        self.assertEqual(len(mensagens), 4)
        primeira = self.dizer("Passei na prova!", perfil={"nome": "Lina"})["texto"]
        repeticao = self.dizer("Passei na prova!", perfil={"nome": "Lina"},
                               historico=[{"role": "model", "texto": primeira}])["texto"]
        self.assertNotEqual(primeira, repeticao)
        gabi = self.dizer("Ainda me sinto assim.", perfil={"nome": "Lina"},
                          historico=[{"role": "user", "texto": "Estou triste."}])
        duda = self.dizer("Ainda me sinto assim.", perfil={"nome": "Caio"}, historico=[])
        self.assertEqual(gabi["sinal_emocional"], "tristeza")
        self.assertNotIn("sinal_emocional", duda)
        self.sdk.assert_not_called()

    def test_negacao_hipotese_terceiros_e_sentimento_misto_nao_sao_presumidos(self):
        for frase in ("Nao estou triste.", "Se eu estivesse feliz?", "Minha amiga esta triste.",
                      "Estou feliz mas estou preocupada.", "Estou triste?"):
            with self.subTest(frase=frase):
                self.assertNotIn("sinal_emocional", self.dizer(frase))

    def test_gemini_escolhe_expressao_neutra_ou_coerente_com_a_resposta(self):
        self.chave.return_value = "ficticia"
        with patch.object(self.esp, "INTERVALO_EXPRESSAO_CONVERSA", 0):
            self.gerar.return_value.text = "Uma lista pode ser organizada em ordem alfabetica."
            neutra = self.dizer("Como funcionam as listas do dicionario?")
            self.assertEqual((neutra["origem"], neutra["expressao"]), ("gemini", "neutro"))
            self.gerar.return_value.text = "Sinto muito que esteja dando trabalho. Vamos testar um passo por vez."
            calma = self.dizer("O computador nao inicia. O que posso conferir primeiro?")
            self.assertEqual(calma["expressao"], "calmo")
            self.assertIn("simuladas", self.gerar.call_args.kwargs["config"].system_instruction)
            self.assertNotIn("sinal_emocional", calma)
        self.assertEqual(self.rosto(), "calmo")

    def test_ritmo_consolida_expressoes_e_mantem_rosto_e_status_sincronizados(self):
        with patch.object(self.esp, "INTERVALO_EXPRESSAO_CONVERSA", .25):
            self.assertEqual(self.dizer("Passei na prova!")["expressao"], "feliz")
            self.assertEqual(self.dizer("Fiquei surpresa.")["expressao"], "feliz")
            self.dizer("Estou frustrada.")
            with self.esp._condition:
                self.assertTrue(self.esp._condition.wait_for(lambda: self.esp.expressao == "calmo", timeout=2))
            self.assertEqual(self.rosto(), "calmo")
            self.assertEqual(self.cliente.get("/api/status").json["expressao"], "calmo")
            self.dizer("Descobri algo interessante.")
            self.cliente.post("/api/rosto", json={"expressao": "triste"})
            self.assertIsNone(self.esp._expressao_pendente)
            self.assertEqual(self.rosto(), "triste")

    def test_recarga_preserva_expressao_operacional_mesmo_com_noticia_boa(self):
        resposta = self.cliente.post("/api/energia", json={"comando": "retornar_base"}).json
        self.assertEqual(resposta["expressao"], "curioso")
        conversa = self.dizer("Passei na prova!")
        self.assertEqual(conversa["sinal_emocional"], "alegria")
        self.assertEqual(conversa["expressao"], "curioso")
        self.assertEqual(self.rosto(), "curioso")
        self.assertEqual(self.esp.consultar_estado()["recarga"], "procurando")
