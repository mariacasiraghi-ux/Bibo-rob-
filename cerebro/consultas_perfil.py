"""Consultas locais a campos já conhecidos do perfil."""

import re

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
    "projeto": re.compile(r"(?:o )?nome do meu projeto|como (?:se chama|chama) meu projeto"),
    "nome": re.compile(r"meu nome|como (?:eu )?me chamo|nome (?:do meu perfil|que (?:eu )?(?:cadastrei|salvei|registrei))"),
    "apelido": re.compile(r"meu apelido|apelido do meu perfil|apelido que (?:eu )?(?:cadastrei|salvei|registrei)"),
    "preferencias": re.compile(r"minhas preferencias|do que (?:eu )?gosto|preferencias do meu perfil"),
}
RESPOSTAS = {
    "cor": ("Sua cor favorita é {}.", "Ainda não há uma cor favorita salva neste perfil."),
    "animal": ("Seu animal favorito é {}.", "Ainda não há um animal favorito salvo."),
    "comida": ("Sua comida favorita é {}.", "Ainda não há uma comida favorita salva."),
    "projeto": ("Seu projeto se chama {}.", "Ainda não há um projeto salvo."),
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
