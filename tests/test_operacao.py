"""Regressões da etapa operacional com dados e serviços fictícios."""

import contextlib
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

from cerebro import api, ia_offline
from cerebro import __main__ as supervisor
from cerebro.armazenamento import ArmazenamentoBibo
from cerebro.operacao import integridade


class Operacao(unittest.TestCase):
    def test_diagnostico_local_e_modos_respeitam_integridade(self):
        pasta = Path(__file__).parent / f".operacao-{uuid4().hex}"
        pasta.mkdir()
        self.addCleanup(pasta.rmdir)
        banco = ArmazenamentoBibo(pasta / "teste.sqlite3")
        self.addCleanup(banco.caminho.unlink, missing_ok=True)
        with banco.transacao():
            pass
        cliente = api.app.test_client()
        rota = "/api/diagnostico"
        self.assertEqual(cliente.get(rota, headers={"Origin": "https://externo.invalid"}).status_code, 403)
        with patch.object(api, "banco", banco), patch.dict(os.environ, {"BIBOU_MODO": "usuario"}):
            basico = cliente.get(rota).json
            self.assertEqual(basico["sqlite"], {"estado": "integro", "esquema": 3})
            self.assertTrue(basico["watchdog"])
            self.assertNotIn("registros", basico)
            self.assertEqual(cliente.get(rota + "?integridade=completa").status_code, 403)
            with patch.dict(os.environ, {"BIBOU_MODO": "desenvolvedor"}):
                completo = cliente.get(rota + "?integridade=completa").json
                self.assertEqual(completo["sqlite"]["estado"], "integro")
                self.assertEqual(completo["pid"], os.getpid())
                self.assertIn("registros", completo)
        self.assertEqual(cliente.get("/api/saude").json, {"saudavel": True, "pid": os.getpid()})

    def test_integridade_detecta_corrupcao_sem_criar_ou_escrever(self):
        arquivo = Path(__file__).parent / f".operacao-{uuid4().hex}.sqlite3"
        self.addCleanup(arquivo.unlink, missing_ok=True)
        self.assertEqual(integridade(arquivo)["estado"], "ausente")
        self.assertFalse(arquivo.exists())
        original = b"conteudo ficticio que nao e sqlite" * 16
        arquivo.write_bytes(original)
        self.assertEqual(integridade(arquivo)["estado"], "inconsistente")
        self.assertEqual(arquivo.read_bytes(), original)

    def test_modo_offline_continua_assunto_e_falha_com_graca(self):
        pergunta = "Como se formam os cânions?"
        with patch.dict(os.environ, {"BIBOU_OLLAMA_MODELO": "exemplo-local"}), patch.object(
            ia_offline, "HTTPConnection"
        ) as transporte:
            resposta = transporte.return_value.getresponse.return_value
            resposta.status = 200
            resposta.read.return_value = b'{"done":true,"message":{"content":"Rios escavam a rocha."}}'
            cliente = api.app.test_client()
            dados = {"mensagem": pergunta, "navegador_offline": True,
                     "historico": [{"role": "user", "texto": "As rochas sedimentares têm camadas."}]}
            resultado = cliente.post("/api/conversar", json=dados).json
            self.assertEqual(resultado["origem"], "ia_offline")
            transporte.assert_called_once_with("127.0.0.1", 11434, timeout=4)
            pacote = json.loads(transporte.return_value.request.call_args.args[2])
            self.assertEqual(transporte.return_value.request.call_args.args[1], "/api/chat")
            self.assertEqual(pacote["messages"][-1]["content"], pergunta)
            self.assertIn("As rochas sedimentares têm camadas.", str(pacote))
            resposta.read.side_effect = TimeoutError
            self.assertEqual(cliente.post("/api/conversar", json=dados).json["origem"], "contingencia")

    def test_recuperacao_tem_limite_e_nao_tenta_matar_outro_processo(self):
        with patch.object(supervisor, "porta_livre", return_value=True), patch.object(
            supervisor.subprocess, "Popen"
        ) as iniciar, patch.object(supervisor, "time"), contextlib.redirect_stdout(io.StringIO()):
            iniciar.return_value.poll.return_value = 1
            supervisor.time.monotonic.return_value = 50
            self.assertEqual(supervisor.supervisionar(), 1)
            self.assertEqual(iniciar.call_count, 4)
            iniciar.return_value.kill.assert_not_called()
        with patch.object(supervisor, "porta_livre", return_value=False), patch.object(
            supervisor.subprocess, "Popen"
        ) as iniciar, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(supervisor.supervisionar(), 1)
            iniciar.assert_not_called()
