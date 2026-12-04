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


def continuidade_local(mensagem, historico, tom, perceber_sinal):
    texto = normalizar_identidade(mensagem)
    if texto in ("obrigado", "obrigada", "muito obrigado", "muito obrigada", "valeu", "brigado", "brigada"):
        return variar(CORTESIAS["obrigado"][tom], historico)
    if texto in ("tchau", "ate logo", "ate mais", "ate a proxima", "tenho que ir"):
        return variar(CORTESIAS["tchau"][tom], historico)
    if (len(historico) >= 2 and historico[-1]["role"] == "model"
        and historico[-1].get("origem") != "contingencia" and historico[-2]["role"] == "user"):
        noticia = normalizar_identidade(historico[-2]["texto"])
        nota_inesperada = re.fullmatch(
            r"(?:foi (?:descobrir|ver|saber) que )?(?:eu )?"
            r"(?:tirei|consegui|recebi) (?:uma )?nota (?:melhor|mais alta) (?:do )?que (?:eu )?(?:esperava|imaginava)",
            texto
        )
        if nota_inesperada and re.search(r"\bpassei na (?:prova|avaliacao|exame)\b", noticia):
            return {
                "carinhoso": "Que surpresa boa! Passar na prova e ainda tirar uma nota melhor do que esperava d\u00e1 dois motivos para comemorar.",
                "divertido": "A prova ainda veio com b\u00f4nus: al\u00e9m de passar, sua nota superou a expectativa! [[bibou:feliz]]",
                "curioso": "Que boa surpresa! Voc\u00ea passou e ainda ficou acima do que esperava. Vale guardar o que funcionou na sua prepara\u00e7\u00e3o.",
                "tranquilo": "Que boa surpresa receber uma nota melhor do que esperava. Vale aproveitar esse momento."
            }[tom]
        # Retomadas explícitas podem continuar uma reação que terminou em ponto final.
        if re.match(r"^(?:e (?:ainda|tambem|depois)|alem disso|depois disso|o melhor (?:foi|e) que|"
                    r"o pior (?:foi|e) que|foi ai que|por isso)\b", texto):
            sinal = perceber_sinal(historico[-2]["texto"], [])
            return {
                "alegria": "E esse detalhe faz parte da boa notícia que você contou. O que mais marcou você?",
                "curiosidade": "Esse detalhe ajuda a entender sua descoberta. Podemos explorar o que ele muda.",
                "preocupacao": "Entendi como isso se liga à sua preocupação. Podemos ir por partes.",
                "tristeza": "Entendi, isso faz parte do que você estava contando. Pode continuar no seu ritmo.",
                "frustracao": "Esse detalhe ajuda a entender onde ficou difícil. Podemos pensar no próximo passo.",
                "empolgacao": "Entendi, é mais uma parte do que te deixou com vontade de começar.",
                "surpresa": "Esse detalhe ajuda a entender por que a situação te surpreendeu."
            }.get(sinal)
    # Uma resposta curta só retoma o último convite conhecido do BIBOU.
    if (texto in ("sim", "quero", "quero sim", "claro", "pode ser") and historico
        and historico[-1]["role"] == "model" and historico[-1].get("origem") != "contingencia"):
        anterior = normalizar_identidade(historico[-1]["texto"])
        if anterior.endswith(("quer me contar como foi", "quer contar como foi")):
            return "Pode contar do seu jeito. Comece pela parte que mais marcou voc\u00ea."
        if anterior.endswith(("em que ponto ficou travado", "qual parte voce mais quer entender")):
            return "Me diga onde travou ou o que voc\u00ea j\u00e1 tentou. Da\u00ed seguimos um passo de cada vez."
    return None


def texto_contingencia(mensagem, motivo):
    texto = normalizar_identidade(mensagem)
    if motivo == "ocupado":
        return "Estou terminando outra resposta. Pode tentar de novo em instantes?"
    if motivo in ("falha_conexao", "navegador_offline"):
        aviso = "Estou sem acesso à minha inteligência online agora."
    elif motivo == "sem_configuracao":
        aviso = "Minha inteligência online ainda precisa ser configurada."
    else:
        aviso = "Não consegui usar minha inteligência online para responder agora."

    if re.fullmatch(r"(?:sim|quero(?: sim)?|claro|pode ser|isso|e isso|como assim)", texto):
        return "Pode me dizer o que você quer retomar?"
    if mensagem.rstrip().endswith("?") or re.match(r"^(?:por que|o que|como|qual|quais|quando|onde|quem|quanto)\b", texto):
        return f"{aviso} Posso tentar responder a essa pergunta quando o acesso voltar."
    return f"{aviso} Posso continuar com conversas simples e consultas ao meu estado virtual."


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
