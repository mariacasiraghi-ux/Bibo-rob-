"""Conversa local opcional via Ollama em loopback, com contexto por turno."""

from http.client import HTTPConnection, HTTPException
import json
import os
import re
from threading import Lock

from .aprendizado import SENSIVEL, declaracao_privada, normalizar
from .identidade import PERSONALIDADE_PADRAO, instrucao_identidade


_consulta = Lock()


def modelo_local():
    modelo = os.getenv("BIBOU_OLLAMA_MODELO", "").strip()
    return modelo if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,100}", modelo) else None


def responder_local_generativo(pergunta, historico=(), personalidade=PERSONALIDADE_PADRAO):
    modelo = modelo_local()
    texto = normalizar(pergunta)
    if (not modelo or declaracao_privada(pergunta) or SENSIVEL.search(texto)
        or not _consulta.acquire(blocking=False)):
        return None
    cliente = HTTPConnection("127.0.0.1", 11434, timeout=4)
    try:
        mensagens = [{"role": "system", "content": instrucao_identidade(personalidade)
                      + "Use o contexto recente para continuar o assunto. Não execute ações nem invente leituras."}]
        mensagens.extend(
            {"role": "assistant" if item["role"] == "model" else "user", "content": item["texto"][:900]}
            for item in historico[-8:]
            if item.get("role") in ("user", "model") and item.get("origem") != "contingencia"
            and not declaracao_privada(item["texto"]) and not SENSIVEL.search(normalizar(item["texto"]))
        )
        mensagens.append({"role": "user", "content": pergunta})
        dados = {"model": modelo, "messages": mensagens, "stream": False,
                 "options": {"num_predict": 200}, "keep_alive": "60s"}
        cliente.request("POST", "/api/chat", json.dumps(dados).encode(), {"Content-Type": "application/json"})
        resposta = cliente.getresponse()
        if resposta.status != 200:
            return None
        resultado = json.loads(resposta.read(16_384))
        if not isinstance(resultado, dict) or resultado.get("done") is not True:
            return None
        mensagem = resultado.get("message")
        resposta_texto = mensagem.get("content") if isinstance(mensagem, dict) else None
        if isinstance(resposta_texto, str) and resposta_texto.strip():
            return {"texto": resposta_texto.strip()[:2000], "origem": "ia_offline", "expressao": "calmo"}
    except (OSError, HTTPException, ValueError):
        return None
    finally:
        cliente.close()
        _consulta.release()
    return None
