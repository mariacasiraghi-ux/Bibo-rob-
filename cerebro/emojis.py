import re


EMOJIS_BIBOU = (
    "feliz", "triste", "bravo", "surpreso", "curioso", "sonolento",
    "carinhoso", "confuso", "assustado", "rindo", "neutro"
)
CODIGO_EMOJI = re.compile(r"\[\[bibou:([\w-]*)\]\]")


def sem_emojis_bibou(texto):
    return CODIGO_EMOJI.sub(lambda trecho: "" if trecho[1] in EMOJIS_BIBOU else trecho[0], texto)


def validar_emojis_bibou(texto):
    return CODIGO_EMOJI.sub(lambda trecho: trecho[0] if trecho[1] in EMOJIS_BIBOU else "", texto)


def limitar_emojis_bibou(texto):
    usados = set()

    def manter(trecho):
        codigo = trecho[1]
        if codigo in usados or len(usados) >= 2:
            return ""
        usados.add(codigo)
        return trecho[0]

    return CODIGO_EMOJI.sub(manter, texto)
