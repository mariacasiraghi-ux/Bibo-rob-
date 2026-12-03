import os
from pathlib import Path

from dotenv import dotenv_values


# CONFIGURAÇÕES GERAIS DO BIBO

# Modo de inteligência artificial
MODO_IA = "gemini"

# Modelo para a futura conexão online
MODELO_IA = "gpt-4.1-mini"
MODELO_GEMINI = "gemini-3.5-flash-lite"

# Limites de segurança e economia
MAX_CARACTERES_PERGUNTA = 2000
MAX_TOKENS_RESPOSTA = 150

# Tempo máximo de resposta
TIMEOUT_IA = 20
ARQUIVO_ENV = Path(__file__).resolve().with_name(".env")
PORTA_API = 5002


def obter_chave_gemini():
    chave = os.getenv("GEMINI_API_KEY", "").strip()
    if chave:
        return chave

    dados = dotenv_values(ARQUIVO_ENV, encoding="utf-8-sig", interpolate=False)
    return (dados.get("GEMINI_API_KEY") or "").strip()
