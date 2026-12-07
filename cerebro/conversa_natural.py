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


ANUNCIO = re.compile(
    r"(?:(?:que coisa boa|que legal|oi|opa|olha|adivinha) )?"
    r"(?:(?:eu )?(?:tenho|trouxe) (?:uma |boas? |mas? )?(?:noticia|novidade)s?(?: (?:boa|ruim|para (?:te )?contar))?|"
    r"(?:quero|posso|preciso) te contar (?:algo|uma coisa|uma novidade|uma noticia)|adivinha(?: so| o que aconteceu)?)"
)
BEM_E_VOCE = re.compile(
    r"(?:(?:eu )?(?:estou|to|tou|vou) )?(?:bem|otim[oa]|legal|tudo (?:bem|certo|otimo))"
    r"(?: (?:obrigad[oa]|valeu|sim))? e (?:voce|vc|tu)(?: como (?:vai|esta|ta))?"
)
CORRECAO = re.compile(r"(?:na verdade|corrigindo|me enganei|quis dizer|eu quis dizer)")
RESPOSTAS_SOCIAIS = {
    "noticia": {
        "carinhoso": ("Uma notícia? Me conta!", "Pode contar. O que aconteceu?"),
        "divertido": ("Opa, novidade no radar! Me conta.", "Olha só! Qual é a novidade?"),
        "curioso": ("Qual é a novidade? Quero entender o que aconteceu.", "Pode contar. Por onde começa a história?"),
        "tranquilo": ("Pode contar no seu ritmo. O que aconteceu?", "Qual é a notícia?"),
    },
    "bem": {
        "carinhoso": ("Que bom! Por aqui tudo certo, pronto pra conversar.", "Por aqui tudo tranquilo. Que bom que você está bem!"),
        "divertido": ("Tudo em ordem por aqui. Papo liberado!", "Por aqui, modo conversa ligado!"),
        "curioso": ("Por aqui está tudo em ordem. O que vamos explorar hoje?", "Pronto pra conversar. Tem algum assunto em mente?"),
        "tranquilo": ("Por aqui tudo em ordem. Que bom que você está bem.", "Tudo certo por aqui."),
    }
}
PIADAS = {
    "Por que o BIBOU colocou uma vírgula na roda? Para fazer uma pausa no caminho.": "A vírgula faz uma pausa na frase. A brincadeira é imaginar que ela também faria uma roda parar.",
    "O sensor disse que o caminho estava livre. A roda respondeu: finalmente um bom sinal!": "Sinal é tanto uma leitura do sensor quanto uma boa indicação de que dá para seguir.",
    "Por que o BIBOU levou um lápis até a base? Para desenhar o caminho de volta.": "Ele desenharia o caminho no papel. A graça é levar ao pé da letra a ideia de traçar uma rota.",
}
PEDIDO_PIADA = re.compile(r"(?:(?:pode|poderia) )?(?:me )?(?:conta|conte|contar|diga) (?:uma |outra )?piada(?: por favor)?")
EXPLICAR_PIADA = re.compile(r"(?:(?:nao (?:entendi|peguei) (?:a |essa )?piada)(?: (?:pode|poderia) explicar)?|(?:pode |poderia )?(?:me )?explica[r]? (?:a|essa) piada)")
MARCO_PROGRAMACAO = re.compile(r"(?:(?:finalmente|enfim) )?(?:terminamos|concluimos|acabamos) (?:de fazer )?(?:a )?(?:sua programacao|de programar voce|de te programar)")
TRABALHO_RECENTE = re.compile(r"(?:(?:foram|levou|levamos|passamos) )?(?:varias|muitas|algumas|semanas|meses|dias|\d+)\b.*\b(?:nisso|nesse projeto|programando)")

def marco_programacao(texto):
    return bool(MARCO_PROGRAMACAO.fullmatch(normalizar_identidade(texto)))


def continuidade_local(mensagem, historico, tom, perceber_sinal, *, contexto=()):
    texto = normalizar_identidade(mensagem)
    if ANUNCIO.fullmatch(texto):
        return variar(RESPOSTAS_SOCIAIS["noticia"][tom], historico)
    if BEM_E_VOCE.fullmatch(texto):
        return variar(RESPOSTAS_SOCIAIS["bem"][tom], historico)
    if PEDIDO_PIADA.fullmatch(texto):
        return variar(tuple(PIADAS), contexto)
    if EXPLICAR_PIADA.fullmatch(texto):
        explicacao = next((PIADAS[item["texto"]] for item in reversed(contexto)
                           if item["role"] == "model" and item["texto"] in PIADAS), None)
        return explicacao or "Não encontrei a piada no contexto atual. Se você repetir o trecho, posso explicar."
    if marco_programacao(mensagem):
        return variar(("Que marco! O código do BIBOU chegou a uma nova etapa. [[bibou:feliz]]",
                       "Programação concluída por vocês. Isso merece um aceno virtual!"), contexto)
    if TRABALHO_RECENTE.fullmatch(texto) and any(
        item["role"] == "user" and marco_programacao(item["texto"]) for item in contexto
    ):
        return "Deu trabalho chegar até aqui. Vocês acabaram de mencionar que concluíram a programação do BIBOU."
    if re.fullmatch(r"(?:(?:muito )?obrigad[oa]|valeu|brigad[oa])(?: (?:bibou|bibo|pela ajuda|por (?:isso|me ajudar)))?", texto):
        return variar(CORTESIAS["obrigado"][tom], historico)
    if re.fullmatch(r"(?:tchau|ate logo|ate mais|ate a proxima|tenho que ir)(?: (?:bibou|bibo|por agora))?", texto):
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
    if CORRECAO.fullmatch(texto):
        return "Qual parte você quer corrigir?"
    if texto in ("nao entendi", "fiquei com uma duvida", "tenho uma duvida"):
        return "Qual parte ficou confusa? Posso explicar de outro jeito."
    # Uma resposta curta só retoma o último convite conhecido do BIBOU.
    if (texto in ("sim", "quero", "quero sim", "claro", "pode ser") and historico
        and historico[-1]["role"] == "model" and historico[-1].get("origem") != "contingencia"):
        anterior = normalizar_identidade(historico[-1]["texto"])
        if anterior.endswith(("quer me contar como foi", "quer contar como foi")):
            return "Pode contar do seu jeito. Comece pela parte que mais marcou voc\u00ea."
        if anterior.endswith(("em que ponto ficou travado", "qual parte voce mais quer entender")):
            return "Me diga onde travou ou o que voc\u00ea j\u00e1 tentou. Da\u00ed seguimos um passo de cada vez."
    return None


def expressao_social(mensagem):
    texto = normalizar_identidade(mensagem)
    if ANUNCIO.fullmatch(texto):
        return "curioso"
    if BEM_E_VOCE.fullmatch(texto) or PEDIDO_PIADA.fullmatch(texto) or marco_programacao(mensagem):
        return "feliz"
    return "calmo"


def texto_contingencia(mensagem, motivo):
    texto = normalizar_identidade(mensagem)
    if motivo == "ocupado":
        return "Estou terminando outra resposta. Pode tentar de novo em instantes?"
    if motivo in ("falha_conexao", "navegador_offline", "tempo_esgotado"):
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
