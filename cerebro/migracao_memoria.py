"""Cópia autorizada das fontes legadas para o SQLite."""

import json
from collections import Counter
from uuid import NAMESPACE_URL, uuid4, uuid5

from .armazenamento import ArmazenamentoBibo, COLECOES, serializar


FONTES_NAVEGADOR = {
    "bibou_pessoas_v1",
    "bibou_memoria_geral_v1",
    "bibou_os_memoria_v1",
    "bibou_os_chat_premium_v1",
    "bibou_os_configuracoes_v1",
    "bibou_voz_v1",
    "bibou_os_olhos_v1",
}
CATEGORIAS = {
    "perfis", "memorias_individuais", "memorias_gerais", "memorias_legadas",
    "historicos_perfis", "historicos_sem_perfil", "preferencias_perfis",
    "preferencias_navegador", "memoria_python",
}
DEPENDENTES_DE_PERFIL = {"memorias_individuais", "historicos_perfis", "preferencias_perfis"}


def identificador(*partes):
    return str(uuid5(NAMESPACE_URL, "bibou/migracao/1/" + serializar(partes)))


def objeto(valor):
    if not isinstance(valor, dict):
        raise ValueError("Uma fonte contém um objeto inválido.")
    return valor


def itens(valor):
    if not isinstance(valor, list):
        raise ValueError("Uma fonte contém uma lista inválida.")
    return valor


def registros_importados(fontes, memoria_python):
    def registros_lista(colecao, fonte, lista, perfil_id=None):
        repeticoes = Counter()
        for original in itens(lista):
            dados = dict(objeto(original)) if not isinstance(original, str) else {"texto": original}
            if colecao == "historicos":
                dados["role"] = {"user": "user", "bot": "model"}.get(dados.get("autor"))
            chave = dados.get("id") or serializar(dados)
            chave = serializar(chave)
            repeticoes[chave] += 1
            yield colecao, dados, perfil_id, identificador(fonte, perfil_id, chave, repeticoes[chave])

    pessoas = objeto(fontes.get("bibou_pessoas_v1", {}))
    ids = {}
    for perfil in itens(pessoas.get("pessoas", [])):
        perfil = objeto(perfil)
        original = perfil.get("id")
        if not isinstance(original, str) or not original or original in ids:
            raise ValueError("Identificador de perfil legado ausente ou duplicado.")
        perfil_id = identificador("perfil", original)
        ids[original] = perfil_id
        dados = {chave: valor for chave, valor in perfil.items() if chave not in ("historico", "memorias")}
        yield "perfis", dados, None, perfil_id
        yield from registros_lista("memorias_individuais", "perfil-memoria", perfil.get("memorias", []), perfil_id)
        yield from registros_lista("historicos", "perfil-historico", perfil.get("historico", []), perfil_id)
        if "estilo" in dados:
            yield "preferencias", {"chave": "estilo", "valor": dados["estilo"]}, perfil_id, identificador("estilo", perfil_id)

    if "ativa" in pessoas:
        escolha = pessoas["ativa"]
        yield "preferencias", {"chave": "perfil_ativo_importado", "valor": ids.get(escolha, escolha)}, None, identificador("perfil_ativo")
    yield from registros_lista("memorias_gerais", "geral", fontes.get("bibou_memoria_geral_v1", []))
    yield from registros_lista("historicos", "chat-anterior", fontes.get("bibou_os_chat_premium_v1", []))

    anterior = objeto(fontes.get("bibou_os_memoria_v1", {}))
    # A memória sem perfil continua separada da memória geral usada na conversa.
    yield from registros_lista("memorias_legadas", "memoria-anterior", anterior.get("memorias", []))
    for fonte, dados in [("python", memoria_python), ("bibou_os_memoria_v1", anterior), *(
        (fonte, fontes[fonte]) for fonte in ("bibou_os_configuracoes_v1", "bibou_voz_v1", "bibou_os_olhos_v1") if fonte in fontes
    )]:
        for chave, valor in objeto(dados).items():
            if fonte == "bibou_os_memoria_v1" and chave == "memorias":
                continue
            yield "preferencias", {"chave": chave, "valor": valor, "fonte": fonte}, None, identificador(fonte, chave)


def ler_memoria_python(arquivo):
    try:
        return objeto(json.loads(arquivo.read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        return {}


def categoria_registro(colecao, dados, perfil_id):
    if colecao == "historicos":
        return "historicos_perfis" if perfil_id else "historicos_sem_perfil"
    if colecao == "preferencias":
        if dados.get("fonte") == "python":
            return "memoria_python"
        return "preferencias_perfis" if perfil_id or dados["chave"] == "perfil_ativo_importado" else "preferencias_navegador"
    return colecao


def validar_categorias(categorias):
    if (not isinstance(categorias, list) or not categorias
        or any(not isinstance(item, str) or item not in CATEGORIAS for item in categorias)):
        raise ValueError("Selecione categorias válidas.")
    selecao = set(categorias)
    if selecao & DEPENDENTES_DE_PERFIL and "perfis" not in selecao:
        raise ValueError("Selecione Perfis para copiar as categorias vinculadas.")
    return selecao


def migrar(banco, fontes, *, autorizado, arquivo_python=None, categorias=None):
    if autorizado is not True:
        raise PermissionError("Confirme a cópia antes de migrar os dados.")
    if not isinstance(fontes, dict) or not fontes.keys() <= FONTES_NAVEGADOR:
        raise ValueError("Fontes do navegador inválidas.")
    selecao = validar_categorias(categorias) if categorias is not None else CATEGORIAS
    memoria_python = ler_memoria_python(arquivo_python) if arquivo_python is not None else {}
    inseridos = dict.fromkeys(COLECOES, 0)
    existentes = 0
    with banco.transacao(escrita=True) as conexao:
        for colecao, dados, perfil_id, id_registro in registros_importados(fontes, memoria_python):
            if categoria_registro(colecao, dados, perfil_id) not in selecao:
                continue
            if colecao == "perfis" and categorias is not None:
                dados = {chave: valor for chave, valor in dados.items() if chave != "estilo"}
            _, novo = banco.gravar(conexao, colecao, dados, perfil_id, id_registro, somente_novo=True)
            inseridos[colecao] += int(novo)
            existentes += int(not novo)
        if any(inseridos.values()):
            banco.gravar(conexao, "eventos", {"tipo": "migracao_legada", "inseridos": inseridos.copy()})
            inseridos["eventos"] += 1
    return {"inseridos": inseridos, "ja_existentes": existentes}


def simular_migracao(pasta):
    caminho = pasta / f"bibou.sqlite3-teste-{uuid4()}"
    json_ficticio = caminho.with_suffix(caminho.suffix + ".json")
    fontes = {
        "bibou_pessoas_v1": {"pessoas": [
            {"id": "perfil-ficticio", "nome": "Perfil fictício",
             "memorias": [{"id": "m1", "texto": "Prefere mapas imaginários."}],
             "historico": [{"autor": "user", "texto": "Olá, teste!"}]},
        ]},
        "bibou_memoria_geral_v1": [{"id": "m2", "texto": "Memória geral fictícia"}],
        "bibou_os_configuracoes_v1": {"sons": False},
    }
    try:
        json_ficticio.write_text('{"cor":"verde de teste"}', encoding="utf-8")
        primeira = migrar(ArmazenamentoBibo(caminho), fontes, autorizado=True, arquivo_python=json_ficticio)
        reaberto = ArmazenamentoBibo(caminho)
        segunda = migrar(reaberto, fontes, autorizado=True, arquivo_python=json_ficticio)
        perfis = reaberto.listar("perfis")
        perfil_id = perfis[0]["id"] if len(perfis) == 1 else None
        persistiu = perfil_id is not None and all((
            reaberto.listar("memorias_individuais", perfil_id),
            reaberto.listar("historicos", perfil_id),
            reaberto.listar("memorias_gerais"),
            any(item["dados"].get("fonte") == "python" for item in reaberto.listar("preferencias")),
            reaberto.listar("eventos"),
        ))
        return {**primeira, "persistiu": persistiu,
                "sem_duplicacao": not any(segunda["inseridos"].values())}
    finally:
        try:
            json_ficticio.unlink(missing_ok=True)
        finally:
            caminho.unlink(missing_ok=True)
