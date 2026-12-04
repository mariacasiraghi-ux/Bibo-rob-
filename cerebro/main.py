"""Terminal do BIBOU conectado a API local do BIBOU OS."""

import json
import sys
from collections import deque
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import PORTA_API


def consultar_api(rota, dados=None):
    requisicao = Request(
        f"http://127.0.0.1:{PORTA_API}/api/{rota}",
        data=json.dumps(dados).encode("utf-8") if dados is not None else None,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urlopen(requisicao, timeout=35 if rota == "conversar" else 3) as resposta:
            return json.load(resposta)
    except HTTPError as erro:
        with erro:
            try:
                return {"erro": json.load(erro).get("erro", "Falha na API.")}
            except (ValueError, AttributeError):
                return {"erro": "Falha na API do BIBOU."}
    except (URLError, TimeoutError, ValueError):
        return {"erro": "API local indisponivel. Inicie com python -m cerebro.api."}


def main():
    print("BIBOU | Terminal do ESP32 virtual")
    print("Digite status, piscar, uma mensagem ou sair.")
    expressoes = {
        "normal", "neutro", "feliz", "triste", "bravo", "assustado",
        "curioso", "sono", "sonolento", "surpreso", "calmo", "carinho", "animado"
    }
    referencia = None
    historico = deque(maxlen=12)
    while True:
        try:
            mensagem = input("Voce: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        comando = mensagem.lower()
        if comando == "sair":
            break
        if not comando:
            continue
        if comando == "status":
            resposta = consultar_api("status")
        elif comando in expressoes or comando == "piscar":
            resposta = consultar_api("rosto", {"piscar": True} if comando == "piscar"
                                      else {"expressao": comando})
        else:
            resposta = consultar_api("conversar", {
                "mensagem": mensagem, "referencia_comando": referencia,
                "historico": list(historico), "contexto_local": True
            })
            if isinstance(resposta.get("texto"), str) and resposta.get("origem") != "privacidade":
                historico.extend((
                    {"role": "user", "texto": mensagem},
                    {"role": "model", "texto": resposta["texto"][:4000], "origem": resposta.get("origem")}
                ))
            acoes = resposta.get("comando", {}).get("acoes_confirmadas")
            if acoes and resposta["comando"]["sucesso"]:
                referencia = None if "parar" in acoes else acoes
        print("BIBOU:", resposta.get("erro") or resposta.get("texto") or json.dumps(
            resposta, ensure_ascii=False
        ))


if __name__ == "__main__":
    main()
