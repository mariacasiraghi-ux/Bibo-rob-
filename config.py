import os
from pathlib import Path

from dotenv import dotenv_values


# CONFIGURAÇÕES GERAIS DO BIBO

# Modo de inteligência artificial
MODO_IA = "gemini"

# Modelo para a futura conexão online
MODELO_IA = "gpt-4.1-mini"
MODELO_GEMINI = os.getenv("BIBOU_MODELO_GEMINI", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

# Limites de segurança e economia
MAX_CARACTERES_PERGUNTA = 2000
MAX_TOKENS_RESPOSTA = 150

# Tempo máximo de resposta
TIMEOUT_IA = 20
ARQUIVO_ENV = Path(__file__).resolve().with_name(".env")
PASTA_DADOS = Path(os.getenv("BIBOU_DADOS_DIR") or ARQUIVO_ENV.parent / "cerebro").expanduser().resolve()
VERSAO_BIBOU = "7.1.0"
PROTOCOLO_BIBOU = 1
PORTA_API = int(os.getenv("PORTA_API", "5002"))


def obter_chave_gemini():
    if os.getenv("BIBOU_IA_ONLINE", "1") == "0":
        return ""
    chave = os.getenv("GEMINI_API_KEY", "").strip()
    if chave:
        return chave

    dados = dotenv_values(ARQUIVO_ENV, encoding="utf-8-sig", interpolate=False)
    return (dados.get("GEMINI_API_KEY") or "").strip()
