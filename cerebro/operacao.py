"""Diagnóstico e registros operacionais sem conteúdo de conversas."""

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sqlite3
from contextlib import closing

from config import PASTA_DADOS


EVENTOS = logging.getLogger("bibou.operacao")
EVENTOS.addHandler(logging.NullHandler())
EVENTOS.propagate = False


def configurar_logs(componente):
    pasta = PASTA_DADOS / ".privado"
    pasta.mkdir(mode=0o777 if os.name == "nt" else 0o700, parents=True, exist_ok=True)
    destino = pasta / f"{componente}.log"
    arquivo = RotatingFileHandler(destino, maxBytes=512_000, backupCount=3, encoding="utf-8")
    arquivo.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    EVENTOS.setLevel(logging.INFO)
    EVENTOS.addHandler(arquivo)


def modo_operacao():
    return "desenvolvedor" if os.getenv("BIBOU_MODO") == "desenvolvedor" else "usuario"


def integridade(caminho, *, completa=False):
    arquivo = Path(caminho).resolve()
    if not arquivo.is_file():
        return {"estado": "ausente"}
    try:
        with closing(sqlite3.connect(arquivo.as_uri() + "?mode=ro", uri=True, timeout=1)) as conexao:
            versao = conexao.execute("PRAGMA user_version").fetchone()[0]
            teste = "integrity_check" if completa else "quick_check"
            valido = conexao.execute(f"PRAGMA {teste}(1)").fetchone() == ("ok",)
            if completa and valido:
                valido = conexao.execute("PRAGMA foreign_key_check").fetchone() is None
            return {"estado": "integro" if valido else "inconsistente", "esquema": versao}
    except sqlite3.Error as erro:
        codigo = getattr(erro, "sqlite_errorcode", 0) & 255
        estado = "inconsistente" if codigo in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB) else "indisponivel"
        return {"estado": estado}
