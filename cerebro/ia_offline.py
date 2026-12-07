"""Provedor opcional de conhecimento geral via Ollama em loopback."""

from http.client import HTTPConnection, HTTPException
import json
import os
import re
from threading import Lock

from .aprendizado import SENSIVEL, declaracao_privada, normalizar


_consulta = Lock()


def modelo_local():
    modelo = os.getenv("BIBOU_OLLAMA_MODELO", "").strip()
    return modelo if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,100}", modelo) else None


def responder_local_generativo(pergunta):
    modelo = modelo_local()
    texto = normalizar(pergunta)
    if (not modelo or declaracao_privada(pergunta) or SENSIVEL.search(texto)
        or not re.match(r"^(?:como (?:funciona|ocorre|se formam?)|o que (?:e|significa)|por que)\b", texto)
        or re.search(r"\b(?:meu|minha|nossa|voce|bibou|bibo|isso|anterior|conversa)\b", texto)
        or not _consulta.acquire(blocking=False)):
        return None
    cliente = HTTPConnection("127.0.0.1", 11434, timeout=4)
    try:
        dados = {
            "model": modelo, "prompt": pergunta,
            "system": "Explique em português brasileiro, em poucas frases. Indique incerteza. "
                      "Você responde apenas sobre conhecimentos gerais e não executa ações.",
            "stream": False, "options": {"num_predict": 150}, "keep_alive": "60s",
        }
        cliente.request("POST", "/api/generate", json.dumps(dados).encode(), {"Content-Type": "application/json"})
        resposta = cliente.getresponse()
        if resposta.status != 200:
            return None
        resultado = json.loads(resposta.read(16_384))
        if not isinstance(resultado, dict) or resultado.get("done") is not True:
            return None
        resposta_texto = resultado.get("response")
        if isinstance(resposta_texto, str) and resposta_texto.strip():
            return {"texto": resposta_texto.strip()[:2000], "origem": "ia_offline", "expressao": "calmo"}
    except (OSError, HTTPException, ValueError):
        return None
    finally:
        cliente.close()
        _consulta.release()
    return None
