"""Propostas individuais calculadas localmente e confirmadas pela conta."""

from uuid import NAMESPACE_URL, uuid5

from .armazenamento import serializar
from .aprendizado import analisar
from .contexto_memoria import normalizar


def id_registro(*partes):
    return str(uuid5(NAMESPACE_URL, "bibou/conta/" + serializar(partes)))


def registrar_propostas(banco, perfil_id, fatos, token_hash):
    if not fatos:
        return
    with banco.transacao(escrita=True) as conexao:
        perfil = conexao.execute(
            """SELECT p.dados FROM perfis p JOIN sessoes_perfil s ON s.perfil_id = p.id
               WHERE p.id = ? AND s.token_hash = ? AND s.expira_em > unixepoch()""",
            (perfil_id, token_hash)
        ).fetchone()
        if not perfil or banco._registro(perfil)["dados"].get("aprendizado_autorizado") is not True:
            return
        for fato in fatos:
            identificador = id_registro("proposta", perfil_id, fato["chave"], fato["valor"])
            atual = conexao.execute(
                "SELECT dados FROM memorias_individuais WHERE id = ? AND perfil_id = ?",
                (id_registro("aprendida", perfil_id, fato["chave"]), perfil_id)
            ).fetchone()
            if atual and banco._registro(atual)["dados"].get("valor") == fato["valor"]:
                continue
            anterior = conexao.execute("SELECT dados FROM eventos WHERE id = ? AND perfil_id = ?",
                                        (identificador, perfil_id)).fetchone()
            if anterior and banco._registro(anterior)["dados"].get("estado") != "confirmada":
                continue
            banco.gravar(conexao, "eventos", {
                "tipo": "proposta_memoria", "estado": "pendente", "origem": "conversa", "fato": fato
            }, perfil_id, identificador)


def registrar_memoria_manual(banco, perfil_id, dados, id_existente=None):
    if id_existente is not None:
        with banco.transacao(escrita=True) as conexao:
            atual = conexao.execute("SELECT * FROM memorias_individuais WHERE id = ? AND perfil_id = ?",
                                    (id_existente, perfil_id)).fetchone()
            if atual is None:
                return None
            anterior = banco._registro(atual)["dados"]
            if anterior.get("origem") == "aprendizado_confirmado":
                fatos = analisar(dados["texto"])["fatos"]
                if len(fatos) != 1 or fatos[0]["chave"] != anterior["chave"]:
                    raise ValueError("Escreva uma declaração sobre o mesmo assunto da memória.")
                dados.update(fatos[0], origem="aprendizado_confirmado")
            banco.gravar(conexao, "memorias_individuais", dados, perfil_id, id_existente)
            conexao.execute("DELETE FROM aprendizados WHERE id = ? AND perfil_id = ?", (id_existente, perfil_id))
            linha = conexao.execute("SELECT * FROM memorias_individuais WHERE id = ?", (id_existente,)).fetchone()
        return banco._registro(linha)
    identificador = id_registro("manual", perfil_id, dados.get("chave", ""),
                                normalizar(dados["texto"]).strip(), dados.get("estado"), dados.get("valido_ate"))
    with banco.transacao(escrita=True) as conexao:
        banco.gravar(conexao, "memorias_individuais", dados, perfil_id, identificador, somente_novo=True)
    return banco.obter("memorias_individuais", identificador)


def decidir_proposta(banco, perfil_id, proposta_id, aceitar, declaracao=None):
    with banco.transacao(escrita=True) as conexao:
        linha = conexao.execute("SELECT * FROM eventos WHERE perfil_id = ? AND id = ?",
                                (perfil_id, proposta_id)).fetchone()
        if not linha:
            return None
        evento = banco._registro(linha)["dados"]
        if evento.get("tipo") != "proposta_memoria":
            return None
        if evento.get("estado") != "pendente":
            return evento["estado"]
        if aceitar:
            linha = conexao.execute("SELECT dados FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
            if not linha or banco._registro(linha)["dados"].get("aprendizado_autorizado") is not True:
                raise ValueError("Ative o aprendizado para confirmar uma proposta.")
            if declaracao is not None:
                fatos = analisar(declaracao)["fatos"]
                if len(fatos) != 1 or fatos[0]["chave"] != evento["fato"]["chave"]:
                    raise ValueError("Informe uma declaração válida sobre o mesmo assunto da proposta.")
                evento["fato"] = fatos[0]
        evento["estado"] = "confirmada" if aceitar else "recusada"
        banco.gravar(conexao, "eventos", evento, perfil_id, proposta_id)
        if aceitar:
            fato = evento["fato"]
            chave = id_registro("aprendida", perfil_id, fato["chave"])
            memoria = {
                **fato, "origem": "aprendizado_confirmado", "confirmada": True
            }
            conexao.execute("DELETE FROM aprendizados WHERE id = ? AND perfil_id = ?", (chave, perfil_id))
            banco.gravar(conexao, "memorias_individuais", memoria, perfil_id, chave)
            if fato["chave"] == "favorito:cor":
                campos = banco._registro(linha)["dados"]
                campos.pop("cor", None)
                banco.gravar(conexao, "perfis", campos, id_registro=perfil_id)
            # A proposta resolvida não precisa conservar uma cópia do fato.
            evento["fato"] = {"chave": fato["chave"]}
            banco.gravar(conexao, "eventos", evento, perfil_id, proposta_id)
        return evento["estado"]
