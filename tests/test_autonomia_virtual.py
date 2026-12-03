import contextlib
import io
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from cerebro import api


class AutonomiaVirtual(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        controlador = api.ControladorBibo()
        self.esp = controlador.esp32
        self.addCleanup(self.esp.fechar)
        self.enterContext(patch.multiple(
            api, controlador=controlador, controle_lock=self.esp.estado_lock,
            sessao_controle_ativa=None, geracao_controle=0, sequencia_controle=0, ciclo_sessao=None
        ))
        self.client = api.app.test_client()

    def status(self):
        return self.client.get("/api/status").json

    def sensores(self, **dados):
        return self.client.post("/api/sensores", json=dados)

    def energia(self, comando):
        return self.client.post("/api/energia", json={"comando": comando})

    def sessao(self):
        dados = self.client.post("/api/controle/sessao", json={"sessao": str(uuid.uuid4())}).json
        return {chave: dados[chave] for chave in ("sessao", "geracao")}

    def aguardar(self, etapa, timeout=2):
        with self.esp._condition:
            self.assertTrue(self.esp._condition.wait_for(lambda: self.esp.recarga == etapa, timeout))

    def test_bateria_18_inicia_um_unico_ciclo_e_volta_ao_controle(self):
        sessao = self.sessao()
        with patch.multiple(self.esp, TEMPO_ATE_BASE=.08, TEMPO_ENCAIXE=.08, TEMPO_PASSO_CARGA=.008):
            resposta = self.sensores(bateria=18).json
            self.assertEqual(resposta["energia"]["estado"], "BAIXO")
            self.assertEqual(resposta["recarga"], "procurando")
            self.assertEqual(self.energia("retornar_base").status_code, 409)
            self.aguardar("encaixando")
            self.aguardar("carregando")
            self.aguardar("completa")
        self.assertEqual(self.status()["leituras"]["bateria"]["nivel"], 100)
        self.assertEqual(self.energia("sair_base").json["estado"], "DISPONIVEL")
        nova = self.sessao()
        self.assertNotEqual(nova, sessao)
        self.assertEqual(self.client.post("/api/controle/movimento", json={
            **nova, "comando": "frente", "sequencia": 1
        }).status_code, 200)

    def test_critico_para_e_bloqueia_rodas_e_gestos(self):
        self.client.post("/api/conversar", json={"mensagem": "acenar"})
        dados = self.sensores(bateria=5).json
        self.assertEqual(dados["estado"], "BATERIA_CRITICA")
        self.assertEqual(dados["energia"]["estado"], "CRITICO")
        self.assertIsNone(dados["gesto"])
        sessao = self.sessao()
        for endpoint, comando in (("movimento", "frente"), ("gesto", "acenar")):
            resposta = self.client.post(f"/api/controle/{endpoint}", json={
                **sessao, "comando": comando, "sequencia": 1 if endpoint == "movimento" else 2
            })
            self.assertEqual(resposta.status_code, 409)
            self.assertIn("Bateria critica", resposta.json["erro"])
        self.assertEqual(self.energia("retornar_base").status_code, 200)

    def test_monitor_funciona_sem_requisicao_e_parada_cancela_a_busca(self):
        sessao = self.sessao()
        with self.esp.estado_lock:
            self.esp.sensores.bateria = 18
        self.aguardar("procurando")
        with patch.object(api.controlador.comunicacao, "conectado", False):
            resposta = self.client.post("/api/controle/parar", json={
                **sessao, "comando": "parar", "sequencia": 2
            })
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json["rodas"], {"esquerda": 0, "direita": 0})
        self.assertEqual(self.status()["recarga"], "fora")
        self.assertEqual(self.client.post("/api/controle/movimento", json={
            **sessao, "comando": "frente", "sequencia": 1
        }).status_code, 409)
        self.assertEqual(self.sensores(inclinacao=0).json["recarga"], "fora")

    def test_base_indisponivel_e_obstaculo_sem_repetir_retorno(self):
        self.esp.estacao.disponivel = False
        status = self.sensores(bateria=18).json
        self.assertEqual(status["estado"], "FALHA_RECARGA")
        self.assertIn("Base virtual", status["falha_recarga"])
        self.esp.estacao.disponivel = True
        self.assertEqual(self.sensores(inclinacao=0).json["recarga"], "fora")
        self.assertEqual(self.energia("retornar_base").json["recarga"], "procurando")
        status = self.sensores(distancias={"frente": 10, "esquerda": 50, "direita": 50}).json
        self.assertEqual(status["recarga"], "fora")
        self.assertIn("bloqueado", status["falha_recarga"])

    def test_falha_no_encaixe_preserva_monitor_e_permite_nova_tentativa(self):
        with patch.multiple(self.esp, TEMPO_ATE_BASE=.03, TEMPO_ENCAIXE=.03):
            with patch.object(self.esp.estacao, "conectar", side_effect=OSError):
                self.sensores(bateria=18)
                self.aguardar("fora")
            self.assertIn("Falha", self.status()["falha_recarga"])
            self.assertEqual(self.energia("retornar_base").status_code, 200)
            self.aguardar("carregando")

    def test_movimento_e_bateria_critica_simultaneos_terminam_parados(self):
        sessao = self.sessao()
        prontos = threading.Barrier(2)

        def postar(rota, dados):
            prontos.wait(timeout=2)
            return api.app.test_client().post(rota, json=dados)

        with ThreadPoolExecutor(max_workers=2) as executor:
            movimento = executor.submit(postar, "/api/controle/movimento", {
                **sessao, "comando": "frente", "sequencia": 1
            })
            critica = executor.submit(postar, "/api/sensores", {"bateria": 5})
            self.assertIn(movimento.result().status_code, (200, 409))
            self.assertEqual(critica.result().status_code, 200)
        dados = self.status()
        self.assertEqual(dados["estado"], "BATERIA_CRITICA")
        self.assertEqual((dados["roda_esquerda"], dados["roda_direita"]), (0, 0))

    def test_api_nao_confirma_comando_quando_simulador_falha(self):
        with patch.object(self.esp, "receber", side_effect=OSError):
            self.assertEqual(self.energia("retornar_base").status_code, 502)
            self.assertEqual(self.client.post("/api/rosto", json={"expressao": "curioso"}).status_code, 502)
            conversa = self.client.post("/api/conversar", json={"mensagem": "acenar"}).json
            self.assertFalse(conversa["comando"]["sucesso"])
        self.assertEqual(self.status()["expressao"], "normal")
        self.assertEqual(self.status()["recarga"], "fora")


    def test_parada_prioritaria_concorrendo_com_movimento_atrasado(self):
        sessao = self.sessao()
        prontos = threading.Barrier(2)

        def postar(rota, comando, sequencia):
            prontos.wait(timeout=2)
            return api.app.test_client().post(f"/api/controle/{rota}", json={
                **sessao, "comando": comando, "sequencia": sequencia
            })

        with ThreadPoolExecutor(max_workers=2) as executor:
            movimento = executor.submit(postar, "movimento", "frente", 1)
            parada = executor.submit(postar, "parar", "parar", 2)
            self.assertIn(movimento.result().status_code, (200, 409))
            self.assertEqual(parada.result().status_code, 200)
        dados = self.status()
        self.assertEqual((dados["roda_esquerda"], dados["roda_direita"]), (0, 0))
