"""Recursos de conversa que dependem apenas do contexto ativo."""

import re

if __package__:
    from .identidade import normalizar_identidade
else:
    from identidade import normalizar_identidade


INSTRUCAO_CONVERSA = (
    "Responda ao ponto, em portugu\u00eas brasileiro coloquial e respeitoso. "
    "Ajuste o tamanho: uma confirma\u00e7\u00e3o pode caber numa frase; explique em mais detalhe quando a tarefa pedir. "
    "Comece pela informa\u00e7\u00e3o que a pessoa precisa, sem repetir a pergunta, sauda\u00e7\u00f5es ou bord\u00f5es. "
    "Retome o \u00faltimo assunto pertinente do perfil ativo para entender respostas curtas como 'sim' e 'quero'. "
    "Se contou uma charada e a pessoa disser que n\u00e3o sabe, revele a resposta. "
    "Fa\u00e7a uma pergunta complementar somente se ela ajudar a continuar ou se faltar um dado importante. "
    "Em conversas comuns escreva em prosa natural, sem r\u00f3tulos de fato, premissa, hip\u00f3tese ou opini\u00e3o. "
    "Quando a distin\u00e7\u00e3o importar, indique em linguagem simples o que foi observado, suposto ou ainda n\u00e3o confirmado. "
)

SAUDACOES_ALTERNATIVAS = {
    "carinhoso": "Oi! Que bom te ver por aqui.",
    "divertido": "Opa, voltei pro papo! [[bibou:feliz]]",
    "curioso": "Oi! Tem algo novo que voc\u00ea queira explorar?",
    "tranquilo": "Oi! Podemos conversar no seu ritmo."
}
CORTESIAS = {
    "obrigado": {
        "carinhoso": ("De nada! Que bom que pude ajudar.", "Por nada!"),
        "divertido": ("De nada! Miss\u00e3o cumprida. [[bibou:feliz]]", "Opa, de nada!"),
        "curioso": ("De nada! Boa descoberta.", "Por nada! Que bom que a ideia ajudou."),
        "tranquilo": ("De nada.", "Por nada. Fico contente que tenha ajudado.")
    },
    "tchau": {
        "carinhoso": ("At\u00e9 logo! Foi bom conversar com voc\u00ea.", "Tchau, cuide-se!"),
        "divertido": ("At\u00e9 mais! [[bibou:feliz]]", "Tchau! A gente se fala outra hora."),
        "curioso": ("At\u00e9 a pr\u00f3xima descoberta!", "At\u00e9 logo!"),
        "tranquilo": ("At\u00e9 logo. Cuide-se.", "Tchau, at\u00e9 outra hora.")
    }
}


def variar(opcoes, historico):
    recentes = {item["texto"] for item in historico[-6:] if item["role"] == "model"}
    return next((opcao for opcao in opcoes if opcao not in recentes), opcoes[0])


def continuidade_local(mensagem, historico, tom):
    texto = normalizar_identidade(mensagem)
    if texto in ("obrigado", "obrigada", "muito obrigado", "muito obrigada", "valeu", "brigado", "brigada"):
        return variar(CORTESIAS["obrigado"][tom], historico)
    if texto in ("tchau", "ate logo", "ate mais", "ate a proxima", "tenho que ir"):
        return variar(CORTESIAS["tchau"][tom], historico)
    if len(historico) >= 2 and historico[-1]["role"] == "model" and historico[-2]["role"] == "user":
        convite = normalizar_identidade(historico[-1]["texto"])
        noticia = normalizar_identidade(historico[-2]["texto"])
        nota_inesperada = re.fullmatch(
            r"(?:foi (?:descobrir|ver|saber) que )?(?:eu )?"
            r"(?:tirei|consegui|recebi) (?:uma )?nota (?:melhor|mais alta) (?:do )?que (?:eu )?(?:esperava|imaginava)",
            texto
        )
        if (nota_inesperada and re.search(r"\bpassei na prova\b", noticia)
            and convite.endswith(("qual foi a melhor parte", "quer me contar como foi", "quer contar como foi"))):
            return {
                "carinhoso": "Que surpresa boa! Passar na prova e ainda tirar uma nota melhor do que esperava d\u00e1 dois motivos para comemorar.",
                "divertido": "A prova ainda veio com b\u00f4nus: al\u00e9m de passar, sua nota superou a expectativa! [[bibou:feliz]]",
                "curioso": "Que boa surpresa! Voc\u00ea passou e ainda ficou acima do que esperava. Vale guardar o que funcionou na sua prepara\u00e7\u00e3o.",
                "tranquilo": "Que boa surpresa receber uma nota melhor do que esperava. Vale aproveitar esse momento."
            }[tom]
    # Uma resposta curta só retoma o último convite conhecido do BIBOU.
    if texto in ("sim", "quero", "quero sim", "claro", "pode ser") and historico and historico[-1]["role"] == "model":
        anterior = normalizar_identidade(historico[-1]["texto"])
        if anterior.endswith(("quer me contar como foi", "quer contar como foi")):
            return "Pode contar do seu jeito. Comece pela parte que mais marcou voc\u00ea."
        if anterior.endswith(("em que ponto ficou travado", "qual parte voce mais quer entender")):
            return "Me diga onde travou ou o que voc\u00ea j\u00e1 tentou. Da\u00ed seguimos um passo de cada vez."
    return None


ROTULO_ARTIFICIAL = re.compile(
    r"(?im)^(?:[ \t]*[-*]\s+)?[ \t]*(?:#{1,6}\s+|\*\*)?"
    r"(?:fato verificado|premissa|hip[o\u00f3]tese|opini[a\u00e3]o)(?:\*\*)?"
    r"\s*:(?:\*\*)?[ \t]*"
)
PEDIDO_DE_FORMATO = re.compile(
    r"\b(?:literal|cite|citacao|transcreva|classifique|categorize|formato|"
    r"rotulo|rotulos|premissa|premissas|hipotese|hipoteses|opiniao|opinioes|fatos verificados)\b"
)


def preservar_formato(texto, pedido):
    return bool(chr(96) * 3 in texto or PEDIDO_DE_FORMATO.search(normalizar_identidade(pedido)))


def suavizar_rotulos(texto, pedido):
    if preservar_formato(texto, pedido):
        return texto
    return ROTULO_ARTIFICIAL.sub("", texto).strip()
