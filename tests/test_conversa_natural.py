import contextlib
import io
import socket
import unittest
from unittest.mock import patch

from cerebro import api
import ia_gemini


class NaturalidadeVirtual(unittest.TestCase):
    def setUp(self):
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
        perfil = {"nome": "Gabi"}
        primeiro = self.falar("Oi", perfil=perfil, personalidade="divertido")
        historico = [{"role": "model", "texto": primeiro["texto"]}]
        segundo = self.falar("Oi", perfil=perfil, personalidade="divertido", historico=historico)
        self.assertNotEqual(primeiro["texto"], segundo["texto"])
        self.assertIn("[[bibou:feliz]]", segundo["texto"])
        duda = self.falar("Oi", perfil={"nome": "Duda"}, personalidade="tranquilo")
        self.assertIn("Duda", duda["texto"])
        self.assertNotIn("Gabi", duda["texto"])
        agradecimento = self.falar("Obrigada", perfil=perfil, personalidade="tranquilo")
        self.assertEqual(agradecimento["texto"], "De nada.")
        self.sdk.assert_not_called()

    def test_continuidade_offline_so_retoma_ultimo_convite_do_contexto_ativo(self):
        noticia = self.falar("Passei na prova!", perfil={"nome": "Gabi"})
        historico = [{"role": "user", "texto": "Passei na prova!"},
                     {"role": "model", "texto": noticia["texto"]}]
        gaba = self.falar("Sim", perfil={"nome": "Gabi"}, historico=historico)
        self.assertEqual(gaba["origem"], "personalidade_local")
        self.assertIn("Pode contar", gaba["texto"])
        duda = self.falar("Sim", perfil={"nome": "Duda"})
        self.assertEqual(duda["origem"], "contingencia")
        antigo = self.falar("Sim", perfil={"nome": "Gabi"}, historico=[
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
            primeira = self.falar(inicio, perfil={"nome": "Gabi"}, personalidade="divertido", historico=[
                {"role": "model", "texto": "Eba, not\u00edcia boa merece um confete virtual! Qual foi a melhor parte?"}
            ])
            self.assertEqual(primeira["texto"], "Que not\u00edcia boa! Parab\u00e9ns. Qual foi a melhor parte?")
            self.assertEqual(primeira["origem"], "personalidade_local")
            historico = [{"role": "user", "texto": inicio}, {"role": "model", "texto": primeira["texto"]}]
            resposta = self.falar(seguimento, perfil={"nome": "Gabi"}, historico=historico)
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
                               perfil={"nome": "Duda"})
            self.assertEqual(dados["origem"], "contingencia")
            self.assertEqual(dados["motivo_ia"], "falha_conexao")
            self.assertGreater(dns.call_count + conectar.call_count, 0)
            self.assertEqual(self.cliente.get("/api/status").json["gemini"]["estado"], "falha_conexao")
            self.assertFalse(self.gateway._consulta.locked())
            self.assertEqual(self.falar("Obrigada", perfil={"nome": "Duda"})["origem"], "personalidade_local")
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
        dados = self.falar("Como posso preparar meu cartaz?", personalidade="curioso", estilo="objetivo")
        self.assertEqual(dados["origem"], "gemini")
        self.assertNotIn("Fato verificado", dados["texto"])
        self.assertNotIn("Opini\u00e3o:", dados["texto"])
        self.assertEqual(dados["texto"].count("[[bibou:"), 2)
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
