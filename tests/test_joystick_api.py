import contextlib
import io
import time
import unittest
import uuid
from unittest.mock import patch

from cerebro import api


class JoystickAPI(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.client = api.app.test_client()
        self.assertEqual(api.controlador.comunicacao.modo, "virtual")
        self.sessao = self.abrir_sessao()
        self.addCleanup(self.enviar, "parar", sequencia=1000, endpoint="parar")

    def abrir_sessao(self):
        sessao = str(uuid.uuid4())
        resposta = self.client.post("/api/controle/sessao", json={"sessao": sessao})
        self.assertEqual(resposta.status_code, 200)
        return {"sessao": sessao, "geracao": resposta.json["geracao"]}

    def enviar(self, comando, sequencia=1, endpoint="movimento", **campos):
        return self.client.post("/api/controle/" + endpoint, json={
            **self.sessao, "comando": comando, "sequencia": sequencia, **campos
        })

    def rodas(self):
        estado = api.controlador.esp32.consultar_estado()
        return estado["roda_esquerda"], estado["roda_direita"]

    def test_oito_direcoes_e_escala_das_rodas(self):
        direcoes = {
            "frente": (60, 60),
            "tras": (-60, -60),
            "esquerda": (-60, 60),
            "direita": (60, -60),
            "frente_esquerda": (30, 60),
            "frente_direita": (60, 30),
            "tras_esquerda": (-30, -60),
            "tras_direita": (-60, -30)
        }
        for i, (direcao, esperado) in enumerate(direcoes.items(), start=1):
            with self.subTest(direcao=direcao):
                self.assertEqual(self.enviar(direcao, i, velocidade=60).status_code, 200)
                self.assertEqual(self.rodas(), esperado)
        self.assertEqual(self.enviar("frente", 9, velocidade=30).status_code, 200)
        self.assertEqual(self.rodas(), (30, 30))

    def test_compatibilidade_botoes_sem_velocidade(self):
        self.assertEqual(self.enviar("esquerda").status_code, 200)
        self.assertEqual(self.rodas(), (-40, 40))
        with patch.object(api.controlador, "atualizar_servidor"):
            resposta = self.client.post("/api/controle/parar", json={"comando": "parar"})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.rodas(), (0, 0))
        self.assertEqual(self.enviar("esquerda", 2).status_code, 409)

    def test_velocidades_invalidas_e_direcao_invalida(self):
        for velocidade in (0, -1, 101, True, 40.5, "40", None):
            with self.subTest(velocidade=velocidade):
                self.assertEqual(self.enviar("frente", velocidade=velocidade).status_code, 400)
        self.assertEqual(self.enviar("diagonal").status_code, 400)
        self.assertEqual(self.rodas(), (0, 0))

    def test_parada_bloqueia_movimento_que_chega_atrasado(self):
        self.assertEqual(self.enviar("frente", velocidade=50).status_code, 200)
        parada = self.enviar("parar", 3, "parar")
        self.assertEqual(parada.status_code, 200)
        self.assertEqual(parada.json["rodas"], {"esquerda": 0, "direita": 0})
        for sequencia in (1, 2, 3):
            self.assertEqual(self.enviar("tras", sequencia, velocidade=80).status_code, 409)
        self.assertEqual(self.rodas(), (0, 0))

    def test_nova_sessao_descarta_comandos_e_paradas_da_anterior(self):
        self.assertEqual(self.enviar("frente", velocidade=70).status_code, 200)
        anterior = self.sessao
        self.sessao = self.abrir_sessao()
        self.assertEqual(self.rodas(), (0, 0))
        self.assertEqual(self.enviar("direita", velocidade=80).status_code, 200)
        self.assertEqual(self.enviar("tras", 9, **anterior).status_code, 409)
        self.assertEqual(self.enviar("parar", 10, "parar", **anterior).status_code, 409)
        self.assertEqual(self.rodas(), (80, -80))

    def test_watchdog_de_15_segundo_renova_com_movimento_e_para_sem_renovacao(self):
        esp32 = api.controlador.esp32
        self.assertEqual(esp32.timeout_watchdog, 1.5)
        self.assertEqual(self.enviar("frente_direita", velocidade=70).status_code, 200)
        time.sleep(0.45)
        with esp32._condition:
            prazo_anterior = esp32._prazo_movimento
        self.assertEqual(self.enviar("frente_direita", 2, velocidade=70).status_code, 200)
        with esp32._condition:
            prazo = esp32._prazo_movimento
            self.assertGreater(prazo, prazo_anterior)
            self.assertFalse(esp32._condition.wait_for(
                lambda: esp32.estado == "DISPONIVEL", timeout=0.8
            ))
            self.assertTrue(esp32._condition.wait_for(
                lambda: esp32.estado == "DISPONIVEL", timeout=1.2
            ))
            self.assertGreaterEqual(time.monotonic(), prazo)
        self.assertEqual(self.rodas(), (0, 0))

    def test_controle_recusa_modo_fisico_sem_enviar(self):
        with (
            patch.object(api.controlador.comunicacao, "modo", "fisico"),
            patch.object(api.controlador.comunicacao, "enviar") as enviar
        ):
            resposta = self.client.post("/api/controle/sessao", json={"sessao": str(uuid.uuid4())})
            self.assertEqual(resposta.status_code, 503)
            self.assertEqual(self.enviar("frente", velocidade=50).status_code, 409)
            self.assertEqual(self.enviar("parar", 2, "parar").status_code, 502)
            enviar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
