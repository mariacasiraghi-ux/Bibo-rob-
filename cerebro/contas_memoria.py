"""Autenticação local dos perfis do SQLite."""

import re
import secrets
import time
from datetime import datetime, timezone
from hashlib import sha256
from functools import lru_cache

from werkzeug.security import check_password_hash, generate_password_hash

from .armazenamento import texto_valido


COOKIE = "bibou_perfil"
DURACAO_SESSAO = 8 * 60 * 60


def usuario_valido(usuario):
    return isinstance(usuario, str) and bool(re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,39}", usuario))


def senha_valida(senha):
    return isinstance(senha, str) and 12 <= len(senha) <= 128


def campos_perfil(dados):
    limites = {"nome": 60, "apelido": 60, "cor": 60, "preferencias": 350, "avatar": 12}
    perfil = {campo: dados[campo].strip() for campo, limite in limites.items()
              if texto_valido(dados.get(campo), limite)}
    if "nome" not in perfil:
        raise ValueError("Informe um nome válido.")
    estilos = ("fofo", "animado", "objetivo", "calmo")
    perfil["estilo"] = dados["estilo"] if dados.get("estilo") in estilos else "fofo"
    perfil["historico_autorizado"] = dados.get("historico_autorizado") is True
    perfil["aprendizado_autorizado"] = dados.get("aprendizado_autorizado") is True
    perfil["origem"] = "cadastro_autorizado"
    return perfil


def criar_conta(banco, usuario, senha, dados):
    perfil = campos_perfil(dados)
    senha_hash = generate_password_hash(senha)
    with banco.transacao(escrita=True) as conexao:
        if conexao.execute("SELECT 1 FROM contas WHERE usuario = ?", (usuario,)).fetchone():
            return False
        perfil_id, _ = banco.gravar(conexao, "perfis", perfil)
        conexao.execute("INSERT INTO contas VALUES (?, ?, ?, ?)",
                        (usuario, perfil_id, senha_hash, datetime.now(timezone.utc).isoformat()))
    return True


@lru_cache(maxsize=1)
def hash_sem_conta():
    return generate_password_hash(secrets.token_urlsafe(32))


def iniciar_sessao(banco, usuario, senha, sessao_anterior):
    with banco.transacao() as conexao:
        conta = conexao.execute("SELECT perfil_id, senha_hash FROM contas WHERE usuario = ?", (usuario,)).fetchone()
    senha_confere = check_password_hash(conta["senha_hash"] if conta else hash_sem_conta(), senha)
    if not senha_confere or conta is None:
        return None
    token = secrets.token_urlsafe(32)
    agora = int(time.time())
    with banco.transacao(escrita=True) as conexao:
        conexao.execute("DELETE FROM sessoes_perfil WHERE expira_em <= ? OR token_hash = ?",
                        (agora, resumo_token(sessao_anterior)))
        conexao.execute("INSERT INTO sessoes_perfil VALUES (?, ?, ?)",
                        (resumo_token(token), conta["perfil_id"], agora + DURACAO_SESSAO))
    return token


def resumo_token(token):
    return sha256(token.encode()).hexdigest() if isinstance(token, str) and len(token) == 43 else None


def perfil_autenticado(banco, token):
    digest = resumo_token(token)
    if digest is None:
        return None
    with banco.transacao() as conexao:
        linha = conexao.execute(
            "SELECT perfil_id FROM sessoes_perfil WHERE token_hash = ? AND expira_em > ?",
            (digest, int(time.time()))
        ).fetchone()
    return linha["perfil_id"] if linha else None


def encerrar_sessao(banco, token):
    digest = resumo_token(token)
    if digest:
        with banco.transacao(escrita=True) as conexao:
            conexao.execute("DELETE FROM sessoes_perfil WHERE token_hash = ?", (digest,))
