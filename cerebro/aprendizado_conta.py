"""Propostas individuais calculadas localmente e confirmadas pela conta."""

from uuid import NAMESPACE_URL, uuid5

from .armazenamento import serializar
from .contexto_memoria import normalizar


def id_registro(*partes):
    return str(uuid5(NAMESPACE_URL, "bibou/conta/" + serializar(partes)))


def registrar_propostas(banco, perfil_id, fatos):
    if not fatos:
        return
    with banco.transacao(escrita=True) as conexao:
        for fato in fatos:
            identificador = id_registro("proposta", perfil_id, fato["chave"], fato["valor"])
            banco.gravar(conexao, "eventos", {
                "tipo": "proposta_memoria", "estado": "pendente", "origem": "conversa", "fato": fato
            }, perfil_id, identificador, somente_novo=True)


def registrar_memoria_manual(banco, perfil_id, dados, id_existente=None):
    if id_existente is not None:
        return banco.salvar("memorias_individuais", dados, perfil_id, id_existente)
    identificador = id_registro("manual", perfil_id, dados.get("chave", ""),
                                normalizar(dados["texto"]).strip(), dados.get("estado"), dados.get("valido_ate"))
    with banco.transacao(escrita=True) as conexao:
        banco.gravar(conexao, "memorias_individuais", dados, perfil_id, identificador, somente_novo=True)
    return banco.obter("memorias_individuais", identificador)


def decidir_proposta(banco, perfil_id, proposta_id, aceitar):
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
        evento["estado"] = "confirmada" if aceitar else "recusada"
        banco.gravar(conexao, "eventos", evento, perfil_id, proposta_id)
        if aceitar:
            fato = evento["fato"]
            chave = id_registro("aprendida", perfil_id, fato["chave"])
            memoria = {
                **fato, "origem": "aprendizado_confirmado", "confirmada": True
            }
            banco.gravar(conexao, "aprendizados", memoria, perfil_id, chave)
            banco.gravar(conexao, "memorias_individuais", memoria, perfil_id, chave)
            if fato["chave"] == "favorito:cor":
                linha = conexao.execute("SELECT * FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
                campos = banco._registro(linha)["dados"]
                campos["cor"] = fato["valor"]
                banco.gravar(conexao, "perfis", campos, id_registro=perfil_id)
        return evento["estado"]
