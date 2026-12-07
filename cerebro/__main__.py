"""Inicia e supervisiona somente o processo do BIBOU criado nesta execução."""

from collections import deque
import json
import signal
import socket
import subprocess
import sys
import time
from http.client import HTTPConnection, HTTPException

from config import PORTA_API
from .operacao import EVENTOS, configurar_logs


def porta_livre():
    try:
        with socket.socket() as servidor:
            servidor.bind(("127.0.0.1", PORTA_API))
        return True
    except OSError:
        return False


def saudavel(pid):
    cliente = HTTPConnection("127.0.0.1", PORTA_API, timeout=1)
    try:
        cliente.request("GET", "/api/saude")
        resposta = cliente.getresponse()
        if resposta.status != 200:
            return False
        dados = json.loads(resposta.read(4096))
        return dados.get("pid") == pid and dados.get("saudavel") is True
    except (OSError, HTTPException, ValueError, AttributeError):
        return False
    finally:
        cliente.close()


def encerrar(processo, *, aguardar=False):
    if processo.poll() is not None:
        return
    if not aguardar:
        processo.terminate()
    try:
        processo.wait(timeout=4)
    except subprocess.TimeoutExpired:
        processo.kill()
        processo.wait()


def supervisionar():
    reinicios = deque()
    while porta_livre():
        processo = subprocess.Popen([sys.executable, "-B", "-m", "cerebro.api"])
        EVENTOS.info("api_iniciada pid=%d", processo.pid)
        falhas = 0
        inicio = time.monotonic()
        try:
            while processo.poll() is None:
                time.sleep(2)
                if saudavel(processo.pid):
                    falhas = 0
                elif time.monotonic() - inicio > 15:
                    falhas += 1
                    if falhas >= 3:
                        break
            EVENTOS.warning("api_interrompida pid=%d", processo.pid)
            encerrar(processo)
        except KeyboardInterrupt:
            encerrar(processo, aguardar=True)
            EVENTOS.info("encerramento_solicitado")
            return 0
        finally:
            encerrar(processo)

        agora = time.monotonic()
        while reinicios and agora - reinicios[0] > 300:
            reinicios.popleft()
        if len(reinicios) >= 3:
            EVENTOS.error("limite_de_reinicios")
            print("O BIBOU encerrou após três reinícios em cinco minutos. Consulte o diagnóstico.")
            return 1
        reinicios.append(agora)
        time.sleep(2)

    print(f"A porta {PORTA_API} está ocupada. Encerre a instância pelo terminal de origem.")
    return 1


def _solicitar_encerramento(_sinal, _quadro):
    raise KeyboardInterrupt


if __name__ == "__main__":
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _solicitar_encerramento)
    signal.signal(signal.SIGTERM, _solicitar_encerramento)
    configurar_logs("supervisor")
    print(f"BIBOU OS em http://127.0.0.1:{PORTA_API}/. Use Ctrl+C para encerrar.", flush=True)
    try:
        sys.exit(supervisionar())
    except KeyboardInterrupt:
        sys.exit(0)
