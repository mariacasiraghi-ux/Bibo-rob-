import re


EMOJIS_BIBOU = (
    "feliz", "triste", "bravo", "surpreso", "curioso", "sonolento",
    "carinhoso", "confuso", "assustado", "rindo", "neutro"
)
MARCADOR_INTERNO = re.compile(r"\[\[\s*(?:bibou:)?([\w-]+)\s*\]\]", re.IGNORECASE)
EXPRESSAO_SIMULADOR = {"carinhoso": "carinho", "rindo": "feliz", "confuso": "curioso", "assustado": "surpreso"}


def limpar_expressao_gerada(texto):
    """Retira as instruções de rosto e seleciona a primeira expressão reconhecida."""
    expressao = None

    def retirar(marca):
        nonlocal expressao
        codigo = marca[1].lower()
        if expressao is None and codigo in (*EMOJIS_BIBOU, "calmo", "carinho", "animado"):
            expressao = EXPRESSAO_SIMULADOR.get(codigo, codigo)
        if not marca.start() or marca.end() == len(texto):
            return ""
        return " " if texto[marca.start() - 1].isalnum() and texto[marca.end()].isalnum() else ""

    limpo = MARCADOR_INTERNO.sub(retirar, texto)
    if limpo != texto:
        limpo = re.sub(r"(?<=\S) {2,}(?=\S)", " ", limpo)
        limpo = re.sub(r" +(?=[,.!?;:])", "", limpo)
    return limpo.strip(), expressao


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
