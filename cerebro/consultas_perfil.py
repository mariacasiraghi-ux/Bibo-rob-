"""Consultas locais a campos já conhecidos do perfil."""

import re

from .aprendizado import analisar
from .contexto_memoria import normalizar_mensagem


INTRODUCAO = re.compile(
    r"^(?:(?:(?:voce )?(?:se )?lembra|(?:voce )?sabe|"
    r"(?:pode |poderia )?(?:me )?(?:dizer|diga|informar|informe|lembrar|relembre)) )+"
)
CONSULTAS = {
    "cor": re.compile(r"minha cor (?:favorita|preferida)|a cor que eu (?:prefiro|mais gosto)|"
                      r"cor que (?:eu )?(?:prefiro|mais gosto)|cor (?:eu )?(?:prefiro|mais gosto)|"
                      r"(?:a )?cor (?:favorita|preferida) que (?:eu )?(?:cadastrei|salvei|registrei)"),
    "animal": re.compile(r"meu animal (?:favorito|preferido)"),
    "comida": re.compile(r"minha comida (?:favorita|preferida)"),
    "projeto": re.compile(r"(?:o )?nome do meu projeto|como (?:se chama|chama) meu projeto|"
                          r"(?:o )?projeto (?:que )?(?:eu )?(?:(?:estou|to) (?:desenvolvendo|criando|fazendo)|desenvolvo)|"
                          r"(?:meu )?projeto atual"),
    "pet": re.compile(r"(?:o )?nome d[oa] meu (?:pet|animal de estimacao|cachorro|gato)|"
                      r"(?:meu )?(?:pet|animal de estimacao)|como (?:se chama|chama) "
                      r"(?:meu (?:pet|animal de estimacao|cachorro|gato)|minha (?:gata|cadela|cachorra))"),
    "hobby": re.compile(r"meu (?:hobby|passatempo)"),
    "nome": re.compile(r"meu nome|como (?:eu )?me chamo|nome (?:do meu perfil|que (?:eu )?(?:cadastrei|salvei|registrei))"),
    "apelido": re.compile(r"meu apelido|apelido do meu perfil|apelido que (?:eu )?(?:cadastrei|salvei|registrei)"),
    "preferencias": re.compile(r"minhas preferencias|do que (?:eu )?gosto|preferencias do meu perfil|"
                              r"(?:o )?que (?:eu )?gosto de fazer|(?:o )?que (?:eu )?prefiro fazer"),
}
RESPOSTAS = {
    "cor": ("Sua cor favorita é {}.", "Ainda não há uma cor favorita salva neste perfil."),
    "animal": ("Seu animal favorito é {}.", "Ainda não há um animal favorito salvo."),
    "comida": ("Sua comida favorita é {}.", "Ainda não há uma comida favorita salva."),
    "projeto": ("Seu projeto se chama {}.", "Ainda não há um projeto salvo."),
    "pet": ("Seu animal de estimação se chama {}.", "Ainda não há um animal de estimação salvo."),
    "hobby": ("Seu passatempo registrado é {}.", "Ainda não há um passatempo salvo."),
    "nome": ("Você se chama {}.", "Ainda não há um nome salvo neste perfil."),
    "apelido": ("Seu apelido é {}.", "Ainda não há um apelido salvo neste perfil."),
    "preferencias": ("Seu perfil tem estas preferências: {}", "Ainda não há preferências salvas neste perfil."),
}


def consulta_campo(mensagem):
    texto = normalizar_mensagem(mensagem).strip(" .!?")
    texto = INTRODUCAO.sub("", texto).removesuffix(" agora")
    texto = re.sub(r"^(?:(?:qual|quais) (?:(?:e|sao|era|foi) )?|d[ao] (?=(?:minha|meu)\b))+", "", texto)
    texto = re.sub(r"^[ao] (?=(?:minha|meu)\b)", "", texto)
    return next((campo for campo, padrao in CONSULTAS.items() if padrao.fullmatch(texto)), None)


def responder_campo(campo, perfil, memoria):
    presente, ausente = RESPOSTAS[campo]
    valor = (perfil or {}).get(campo) or memoria.lembrar(campo)
    return presente.format(valor) if valor else ausente


ROTULOS_MEMORIA = {
    "cor favorita(o)": "cor", "animal favorita(o)": "animal",
    "comida favorita(o)": "comida", "projeto": "projeto", "apelido": "apelido", "hobby": "hobby", "animal de estimacao": "pet",
}


def campos_de_memorias(memorias):
    campos = {}
    for texto in memorias:
        rotulo, separador, valor = texto.partition(":")
        campo = ROTULOS_MEMORIA.get(normalizar_mensagem(rotulo))
        valor = valor.strip().rstrip(".")
        if separador and campo and 0 < len(valor) <= 100:
            campos.setdefault(campo, valor)
        else:
            for fato in analisar(texto)["fatos"]:
                campo = fato["chave"].partition(":")[2]
                if fato["chave"] == "pet:nome":
                    campo = "pet"
                if campo in ROTULOS_MEMORIA.values():
                    campos.setdefault(campo, fato["valor"])
    return campos


def responder_gosto(mensagem, perfil):
    texto = normalizar_mensagem(mensagem).strip(" .!?")
    if "?" not in mensagem and not texto.startswith(("voce lembra ", "voce sabe ")):
        return None
    consulta = re.fullmatch(r"(?:voce (?:sabe|lembra) (?:(?:se|que) )?)?(?:eu )?gosto de (.+)", texto)
    if not consulta:
        return None
    termo = consulta[1]
    interesse = {"danca": "dança", "dancar": "dançar"}.get(termo, termo)
    variantes = ("danca", "dancar") if termo in ("danca", "dancar") else (termo,)
    padrao = r"(?<!\w)(?:" + "|".join(map(re.escape, variantes)) + r")(?!\w)"
    dados = perfil or {}
    for memoria in dados.get("memorias", []):
        fato = normalizar_mensagem(memoria).rstrip(".")
        if any(fato == f"nao gosta de {tema}" for tema in variantes):
            return f"Você registrou que não gosta de {interesse}."
        if any(fato == f"gosta ou se interessa por {tema}" for tema in variantes):
            return f"Sim! Você registrou que gosta de {interesse}."
    preferencias = normalizar_mensagem(dados.get("preferencias", ""))
    for trecho in re.split(r"[,;.!\n]", preferencias):
        if re.search(padrao, trecho):
            if re.search(r"\b(?:nao|odeio|detesto)\b", trecho):
                return f"Você registrou que não gosta de {interesse}."
            return f"Sim! {interesse.capitalize()} aparece nas suas preferências."
    return None
