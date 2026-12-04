import contextlib
import io
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from cerebro import api
import ia_gemini
from google.genai.errors import ClientError, ServerError


class ConversaGemini(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(api.app.config, {"TESTING": True, "BIBOU_TESTAR_CONTEXTO_ONLINE": True}))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.gateway = ia_gemini.IAGeminiBibo()
        self.enterContext(patch.object(api.bibo.inteligencia, "ia_gemini", self.gateway))
        self.enterContext(patch.object(ia_gemini, "obter_chave_gemini", return_value="chave-ficticia"))
        self.enterContext(patch.object(api, "obter_chave_gemini", return_value="chave-ficticia"))
        self.cliente = self.enterContext(patch.object(ia_gemini.genai, "Client"))
        self.gerar = self.cliente.return_value.models.generate_content
        self.gerar.return_value.text = "Posso sugerir um caminho para esse projeto."
        self.relogio = self.enterContext(patch.object(ia_gemini, "time"))
        self.relogio.monotonic.return_value = 100

    def mensagem(self, nome=None, texto="Como posso estruturar meu projeto de Python?"):
        marca = nome or "sem-perfil"
        perfil = {"nome": nome, "memorias": [f"Lembranca exclusiva de {marca}"]} if nome else {}
        return api.app.test_client().post("/api/conversar", json={
            "mensagem": texto, "perfil": perfil, "estilo": "calmo",
            "historico": [
                {"role": "user", "texto": f"Historico exclusivo de {marca}"},
                {"role": "model", "texto": "Aviso temporario", "origem": "contingencia"}
            ],
            "memoria_geral": ["Projeto: memoria compartilhada"]
        }).get_json()

    def test_gabi_duda_e_sem_perfil_usam_mesmo_modelo_com_contextos_isolados(self):
        for nome in ("Gabi", "Duda", None, "Gabi"):
            with self.subTest(perfil=nome):
                resposta = self.mensagem(nome)
                self.assertEqual(resposta["origem"], "gemini")
                chamada = self.gerar.call_args.kwargs
                self.assertEqual(chamada["model"], self.gateway.modelo)
                historico, pergunta = chamada["contents"]
                self.assertEqual(historico.parts[0].text, f"Historico exclusivo de {nome or 'sem-perfil'}")
                dados = json.loads(pergunta.parts[1].text.split(": ", 1)[1])
                self.assertEqual(dados["geral"], ["Projeto: memoria compartilhada"])
                esperado = {"nome": nome, "memorias": [f"Lembranca exclusiva de {nome}"]} if nome else {}
                self.assertEqual(dados["perfil_ativo"], esperado)
        self.assertEqual(self.gerar.call_count, 4)

    def test_pergunta_longa_e_resposta_local_com_origem(self):
        self.assertEqual(self.mensagem("Gabi", "Pode sugerir um apelido?")["origem"], "gemini")
        self.assertEqual(self.mensagem("Gabi", "Qual e meu nome?")["origem"], "personalidade_local")
        pergunta = "Explique este problema: " + "exemplo " * 100
        self.assertEqual(self.mensagem("Duda", pergunta)["origem"], "gemini")
        self.assertEqual(self.gerar.call_args.kwargs["contents"][-1].parts[0].text, pergunta.strip())

    def test_limite_respeita_retry_info_e_recupera_com_outro_perfil(self):
        self.gerar.side_effect = ClientError(429, {"error": {"details": [{
            "@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "12.5s"
        }]}})
        falha = self.mensagem("Gabi")
        self.assertEqual((falha["origem"], falha["motivo_ia"], falha["espera_segundos"]),
                         ("contingencia", "limite_atingido", 13))
        self.assertEqual(self.mensagem("Duda")["origem"], "contingencia")
        self.assertEqual(self.gerar.call_count, 1)
        self.relogio.monotonic.return_value = 113
        status = api.app.test_client().get("/api/status").json["gemini"]
        self.assertEqual(status["estado"], "pronto_para_tentar")
        self.gerar.side_effect = None
        self.assertEqual(self.mensagem()["origem"], "gemini")
        self.assertEqual(api.app.test_client().get("/api/status").json["gemini"]["estado"], "disponivel")

    def test_sobrecarga_respeita_retry_after_sem_sondagens(self):
        resposta = SimpleNamespace(headers={"Retry-After": "17"})
        self.gerar.side_effect = ServerError(503, {}, resposta)
        self.assertEqual(self.mensagem("Duda")["espera_segundos"], 17)
        self.assertEqual(api.app.test_client().get("/api/status").json["gemini"]["estado"],
                         "servico_indisponivel")
        self.assertEqual(self.mensagem()["espera_segundos"], 17)
        self.assertEqual(self.gerar.call_count, 1)
        self.relogio.monotonic.return_value = 117
        self.gerar.side_effect = None
        self.assertEqual(self.mensagem("Gabi")["origem"], "gemini")
        self.assertEqual(self.gerar.call_count, 2)
        self.assertEqual(self.cliente.call_args.kwargs["http_options"].retry_options.attempts, 1)

    def test_campos_privados_nao_sao_enviados_ao_sdk(self):
        resposta = api.app.test_client().post("/api/conversar", json={
            "mensagem": "Sugira uma atividade para hoje.",
            "perfil": {"nome": "Gabi", "preferencias": "Minha senha e INTEIRAMENTE-FICTICIA",
                       "memorias": ["Minha senha e SIMULADA", "Gosta de xadrez"]},
            "historico": [],
            "memoria_geral": ["Meu telefone e FICTICIO", "Identidade: BIBOU"]
        })
        self.assertEqual(resposta.json["origem"], "gemini")
        partes = self.gerar.call_args.kwargs["contents"][-1].parts
        dados = json.loads(partes[1].text.split(": ", 1)[1])
        self.assertEqual(dados, {"geral": ["Identidade: BIBOU"], "perfil_ativo": {
            "nome": "Gabi", "memorias": ["Gosta de xadrez"]
        }})

    def test_consulta_simultanea_nao_mistura_contextos_nem_duplica_requisicao(self):
        entrou, liberar = threading.Event(), threading.Event()

        def consulta(**_):
            entrou.set()
            if not liberar.wait(timeout=3):
                raise TimeoutError
            return SimpleNamespace(text="Resposta de teste.")

        self.gerar.side_effect = consulta
        with ThreadPoolExecutor(max_workers=1) as executor:
            primeira = executor.submit(self.mensagem, "Gabi")
            try:
                self.assertTrue(entrou.wait(timeout=2))
                self.assertEqual(self.mensagem("Duda")["motivo_ia"], "ocupado")
            finally:
                liberar.set()
            self.assertEqual(primeira.result(timeout=3)["origem"], "gemini")
        self.assertEqual(self.gerar.call_count, 1)
