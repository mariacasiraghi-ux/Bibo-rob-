"""Armazenamento local do cérebro do BIBOU."""

import json
import sqlite3
import os
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


from config import PASTA_DADOS

CAMINHO_BANCO = PASTA_DADOS / "bibou.sqlite3"
COLECOES = {
    "perfis": "global",
    "memorias_individuais": "individual",
    "memorias_gerais": "global",
    "memorias_legadas": "global",
    "preferencias": "opcional",
    "eventos": "opcional",
    "historicos": "opcional",
    "aprendizados": "individual",
    "configuracoes": "opcional",
}
COLECOES_DA_CONTA = tuple(nome for nome, escopo in COLECOES.items() if escopo != "global")
FONTES_CONFIGURACAO = ("bibou_os_configuracoes_v1", "bibou_voz_v1", "bibou_os_olhos_v1")


def texto_valido(valor, limite):
    return isinstance(valor, str) and bool(valor.strip()) and len(valor) <= limite


def serializar(dados):
    return json.dumps(dados, allow_nan=False, ensure_ascii=False, sort_keys=True)


def validar_registro(colecao, dados, perfil_id):
    escopo = COLECOES[colecao]
    if (perfil_id is not None and (escopo == "global" or not texto_valido(perfil_id, 100))
        or perfil_id is None and escopo == "individual"):
        raise ValueError("Perfil inválido para esta coleção.")
    if not isinstance(dados, dict) or not dados:
        raise ValueError("Informe os dados do registro como um objeto.")
    if colecao == "perfis" and not texto_valido(dados.get("nome"), 60):
        raise ValueError("Informe o nome do perfil.")
    if colecao in ("memorias_individuais", "memorias_gerais", "memorias_legadas", "historicos", "aprendizados"):
        if not isinstance(dados.get("texto"), str) or len(dados["texto"]) > 4000:
            raise ValueError("Texto ausente ou longo demais.")
    if colecao == "historicos" and dados.get("role") not in ("user", "model"):
        raise ValueError("Autor da mensagem inválido.")
    if colecao == "eventos" and not texto_valido(dados.get("tipo"), 100):
        raise ValueError("Informe o tipo do evento.")
    if colecao == "preferencias" and (not texto_valido(dados.get("chave"), 100) or "valor" not in dados):
        raise ValueError("Informe a chave e o valor da preferência.")


class ArmazenamentoBibo:
    def __init__(self, caminho=CAMINHO_BANCO):
        self.caminho = caminho

    @contextmanager
    def transacao(self, escrita=False):
        conexao = sqlite3.connect(self.caminho)
        conexao.row_factory = sqlite3.Row
        try:
            conexao.execute("PRAGMA foreign_keys = ON")
            versao = conexao.execute("PRAGMA user_version").fetchone()[0]
            conexao.execute("BEGIN IMMEDIATE" if escrita or versao < 3 else "BEGIN")
            versao = conexao.execute("PRAGMA user_version").fetchone()[0]
            if versao not in (0, 1, 2, 3):
                raise ValueError("Versão do banco incompatível com este programa.")
            if versao == 0:
                for colecao, escopo in COLECOES.items():
                    if colecao in ("aprendizados", "configuracoes"):
                        continue
                    referencia = {
                        "global": "CHECK (perfil_id IS NULL)",
                        "individual": "NOT NULL REFERENCES perfis(id)",
                        "opcional": "REFERENCES perfis(id)",
                    }[escopo]
                    conexao.execute(f"""
                        CREATE TABLE IF NOT EXISTS {colecao} (
                            id TEXT PRIMARY KEY NOT NULL,
                            perfil_id TEXT {referencia},
                            dados TEXT NOT NULL,
                            criado_em TEXT NOT NULL,
                            atualizado_em TEXT NOT NULL
                        )
                    """)
                    conexao.execute(f"CREATE INDEX IF NOT EXISTS {colecao}_perfil ON {colecao}(perfil_id)")
            if versao < 2:
                conexao.execute("""
                    CREATE TABLE contas (
                        usuario TEXT PRIMARY KEY,
                        perfil_id TEXT NOT NULL UNIQUE REFERENCES perfis(id),
                        senha_hash TEXT NOT NULL,
                        criado_em TEXT NOT NULL
                    )
                """)
                conexao.execute("""
                    CREATE TABLE sessoes_perfil (
                        token_hash TEXT PRIMARY KEY,
                        perfil_id TEXT NOT NULL REFERENCES perfis(id),
                        expira_em INTEGER NOT NULL
                    )
                """)
                conexao.execute("PRAGMA user_version = 2")
                versao = 2
            if versao < 3:
                for colecao, escopo in (("aprendizados", "individual"), ("configuracoes", "opcional")):
                    referencia = "NOT NULL REFERENCES perfis(id)" if escopo == "individual" else "REFERENCES perfis(id)"
                    conexao.execute(f"""
                        CREATE TABLE IF NOT EXISTS {colecao} (
                            id TEXT PRIMARY KEY NOT NULL,
                            perfil_id TEXT {referencia},
                            dados TEXT NOT NULL,
                            criado_em TEXT NOT NULL,
                            atualizado_em TEXT NOT NULL
                        )
                    """)
                    conexao.execute(f"CREATE INDEX IF NOT EXISTS {colecao}_perfil ON {colecao}(perfil_id)")
                conexao.execute("PRAGMA user_version = 3")
            with conexao:
                yield conexao
        finally:
            conexao.close()

    @staticmethod
    def _registro(linha):
        registro = dict(linha)
        registro["dados"] = json.loads(registro["dados"])
        return registro

    @staticmethod
    def _filtro_publico(colecao):
        if colecao == "memorias_gerais":
            return " AND json_type(dados, '$.contexto_publico') = 'true'", ()
        if colecao == "preferencias":
            return (" AND perfil_id IS NULL AND json_extract(dados, '$.fonte') IN (?, ?, ?)",
                    FONTES_CONFIGURACAO)
        raise ValueError("Coleção reservada.")

    def obter(self, colecao, id_registro, *, publicos=False):
        if colecao not in COLECOES:
            raise ValueError("Coleção desconhecida.")
        filtro, parametros = self._filtro_publico(colecao) if publicos else ("", ())
        with self.transacao() as conexao:
            linha = conexao.execute(f"SELECT * FROM {colecao} WHERE id = ?" + filtro, (id_registro, *parametros)).fetchone()
        return self._registro(linha) if linha is not None else None

    def listar(self, colecao, perfil_id=None, limite=100, antes_de=None, *, publicos=False, sessao=None):
        if colecao not in COLECOES:
            raise ValueError("Coleção desconhecida.")
        consulta = f"SELECT rowid AS ordem, * FROM {colecao} WHERE perfil_id IS ?"
        parametros = [perfil_id]
        if publicos:
            filtro, permitidos = self._filtro_publico(colecao)
            consulta += filtro
            parametros.extend(permitidos)
        if sessao is not None:
            consulta += " AND json_extract(dados, '$.sessao') = ?"
            parametros.append(sessao)
        if antes_de is not None:
            consulta += " AND rowid < ?"
            parametros.append(antes_de)
        with self.transacao() as conexao:
            linhas = conexao.execute(consulta + " ORDER BY rowid DESC LIMIT ?", (*parametros, limite)).fetchall()
        return [self._registro(linha) for linha in linhas]

    def salvar(self, colecao, dados, perfil_id=None, id_registro=None):
        with self.transacao(escrita=True) as conexao:
            id_registro, _ = self.gravar(conexao, colecao, dados, perfil_id, id_registro)
            linha = conexao.execute(f"SELECT * FROM {colecao} WHERE id = ?", (id_registro,)).fetchone()
        return self._registro(linha)

    @staticmethod
    def gravar(conexao, colecao, dados, perfil_id=None, id_registro=None, *, somente_novo=False):
        if colecao not in COLECOES:
            raise ValueError("Coleção desconhecida.")
        validar_registro(colecao, dados, perfil_id)
        if id_registro is None:
            id_registro = str(uuid4())
        elif not texto_valido(id_registro, 100):
            raise ValueError("Identificador inválido.")
        agora = datetime.now(timezone.utc).isoformat()
        conflito = "DO NOTHING" if somente_novo else (
            f"DO UPDATE SET dados = excluded.dados, atualizado_em = excluded.atualizado_em "
            f"WHERE {colecao}.perfil_id IS excluded.perfil_id"
        )
        cursor = conexao.execute(
            f"INSERT INTO {colecao} (id, perfil_id, dados, criado_em, atualizado_em) VALUES (?, ?, ?, ?, ?) "
            f"ON CONFLICT(id) {conflito}",
            (id_registro, perfil_id, serializar(dados), agora, agora)
        )
        if not cursor.rowcount and not somente_novo:
            raise ValueError("O registro pertence a outro perfil.")
        return id_registro, bool(cursor.rowcount)

    def registrar_conversa(self, perfil_id, mensagem, resposta, *, sessao, exigir_autorizacao=False, token_hash=None, ciclo_historico=""):
        with self.transacao(escrita=True) as conexao:
            if token_hash is not None:
                sessao_ativa = conexao.execute(
                    "SELECT 1 FROM sessoes_perfil WHERE token_hash = ? AND perfil_id = ? AND expira_em > unixepoch()",
                    (token_hash, perfil_id)
                ).fetchone()
                if not sessao_ativa:
                    return
            if exigir_autorizacao:
                linha = conexao.execute("SELECT dados FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
                campos = self._registro(linha)["dados"] if linha else {}
                if campos.get("historico_autorizado") is not True or campos.get("ciclo_historico", "") != ciclo_historico:
                    return
            for item in ({"role": "user", "texto": mensagem},
                         {"role": "model", "texto": resposta["texto"][:4000], "origem": resposta.get("origem")}):
                item["sessao"] = sessao
                item["origem_registro"] = "conversa_autorizada"
                self.gravar(conexao, "historicos", item, perfil_id)

    def excluir(self, colecao, id_registro, perfil_id):
        if colecao not in COLECOES or COLECOES[colecao] == "global":
            raise ValueError("Coleção não permitida para exclusão individual.")
        with self.transacao(escrita=True) as conexao:
            cursor = conexao.execute(f"DELETE FROM {colecao} WHERE id = ? AND perfil_id = ? RETURNING dados",
                                     (id_registro, perfil_id))
            linha = cursor.fetchone()
            if linha and colecao in ("memorias_individuais", "aprendizados"):
                outro = "aprendizados" if colecao == "memorias_individuais" else "memorias_individuais"
                espelho = conexao.execute(f"DELETE FROM {outro} WHERE id = ? AND perfil_id = ?", (id_registro, perfil_id))
                dados = self._registro(linha)["dados"]
                if espelho.rowcount and dados.get("chave") == "favorito:cor" and dados.get("origem") == "aprendizado_confirmado":
                    conexao.execute("""UPDATE perfis SET dados = json_remove(dados, '$.cor'), atualizado_em = ?
                                       WHERE id = ? AND json_extract(dados, '$.cor') = ?""",
                                     (datetime.now(timezone.utc).isoformat(), perfil_id, dados.get("valor")))
            return linha is not None

    def excluir_conjunto(self, perfil_id, *, memorias):
        with self.transacao(escrita=True) as conexao:
            if not memorias:
                conexao.execute("DELETE FROM historicos WHERE perfil_id = ?", (perfil_id,))
                conexao.execute("UPDATE perfis SET dados = json_set(dados, '$.ciclo_historico', ?), atualizado_em = ? WHERE id = ?",
                                (uuid4().hex, datetime.now(timezone.utc).isoformat(), perfil_id))
                return
            conexao.execute("""UPDATE perfis SET dados = json_remove(dados, '$.cor'), atualizado_em = ?
                               WHERE id = ? AND EXISTS (
                                 SELECT 1 FROM aprendizados WHERE perfil_id = perfis.id
                                 AND json_extract(aprendizados.dados, '$.chave') = 'favorito:cor'
                                 AND json_extract(aprendizados.dados, '$.valor') = json_extract(perfis.dados, '$.cor')
                               )""", (datetime.now(timezone.utc).isoformat(), perfil_id))
            for colecao in ("memorias_individuais", "aprendizados"):
                conexao.execute(f"DELETE FROM {colecao} WHERE perfil_id = ?", (perfil_id,))
            conexao.execute("DELETE FROM eventos WHERE perfil_id = ? AND json_extract(dados, '$.tipo') = 'proposta_memoria'",
                            (perfil_id,))

    def buscar_conta(self, perfil_id, consulta="", categoria="todas", limite=100):
        colecoes = {
            "memorias": ("memorias_individuais", "aprendizados"),
            "eventos": ("eventos",), "historico": ("historicos",), "preferencias": ("preferencias",),
            "todas": ("memorias_individuais", "aprendizados", "eventos", "historicos", "preferencias"),
        }
        if categoria not in colecoes:
            raise ValueError("Categoria de busca inválida.")
        palavras = [p.casefold() for p in consulta.split() if len(p) > 1][:8]
        encontrados = []
        for nome in colecoes[categoria]:
            itens = self.listar(nome, perfil_id, limite=-1)
            for item in itens:
                dados = item["dados"]
                haystack = (" ".join(str(v) for v in dados.values() if isinstance(v, (str, int, float, bool)))
                            + " " + " ".join(dados.get("assuntos", []) if isinstance(dados.get("assuntos"), list) else []))
                if palavras and not all(palavra in haystack.casefold() for palavra in palavras):
                    continue
                encontrados.append({**item, "colecao": nome})
        encontrados.sort(key=lambda item: (item["dados"].get("confirmada") is True, item["atualizado_em"]), reverse=True)
        return encontrados[:max(1, min(limite, 200))]

    def restaurar_perfil(self, arquivo, perfil_id):
        with closing(sqlite3.connect(arquivo.as_uri() + "?mode=ro", uri=True)) as origem:
            origem.row_factory = sqlite3.Row
            origem.execute("BEGIN")
            if (origem.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or origem.execute("PRAGMA user_version").fetchone()[0] != 3):
                raise ValueError("Backup corrompido ou incompatível.")
            perfil = origem.execute("SELECT * FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
            if perfil is None:
                raise ValueError("O backup não contém a conta autenticada.")
            with self.transacao(escrita=True) as conexao:
                if not conexao.execute("SELECT 1 FROM contas WHERE perfil_id = ?", (perfil_id,)).fetchone():
                    raise ValueError("A conta não está mais disponível.")
                atual = self._registro(conexao.execute("SELECT dados FROM perfis WHERE id = ?", (perfil_id,)).fetchone())["dados"]
                restaurado = self._registro(perfil)["dados"]
                for chave in ("historico_autorizado", "aprendizado_autorizado"):
                    restaurado[chave] = atual.get(chave) is True
                restaurado["ciclo_historico"] = uuid4().hex
                self.gravar(conexao, "perfis", restaurado, id_registro=perfil_id)
                for colecao in COLECOES_DA_CONTA:
                    conexao.execute(f"DELETE FROM {colecao} WHERE perfil_id = ?", (perfil_id,))
                    linhas = origem.execute(f"SELECT * FROM {colecao} WHERE perfil_id = ? ORDER BY rowid", (perfil_id,))
                    conexao.executemany(
                        f"INSERT INTO {colecao} (id, perfil_id, dados, criado_em, atualizado_em) VALUES (?, ?, ?, ?, ?)",
                        ((linha["id"], perfil_id, linha["dados"], linha["criado_em"], linha["atualizado_em"]) for linha in linhas)
                    )

    def backup(self, pasta, perfil_id=None):
        pasta = Path(pasta).resolve()
        pasta.mkdir(parents=True, exist_ok=True)
        nome = "bibou-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".sqlite3"
        destino = pasta / nome
        try:
            if perfil_id is None:
                with self.transacao():
                    pass
                with closing(sqlite3.connect(self.caminho, timeout=10)) as origem, closing(sqlite3.connect(destino)) as copia:
                    origem.backup(copia)
            else:
                with self.transacao() as origem, ArmazenamentoBibo(destino).transacao(escrita=True) as copia:
                    perfil = origem.execute("SELECT * FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
                    if perfil is None:
                        raise sqlite3.IntegrityError("Perfil indisponível.")
                    copia.execute("INSERT INTO perfis VALUES (?, ?, ?, ?, ?)", tuple(perfil))
                    for colecao in COLECOES_DA_CONTA:
                        linhas = origem.execute(f"SELECT * FROM {colecao} WHERE perfil_id = ? ORDER BY rowid", (perfil_id,))
                        copia.executemany(f"INSERT INTO {colecao} VALUES (?, ?, ?, ?, ?)", linhas)
            with closing(sqlite3.connect(destino)) as copia:
                if copia.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("A cópia não passou pela verificação de integridade.")
        except Exception:
            destino.unlink(missing_ok=True)
            raise
        try:
            os.chmod(destino, 0o600)
        except OSError:
            pass
        return nome
