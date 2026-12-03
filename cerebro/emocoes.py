"""Sinais explícitos da conversa e reações simuladas do rosto."""

import re

from identidade import normalizar_identidade


SINAIS = {nome: re.compile(padrao) for nome, padrao in {
    "alegria": r"(?:estou|to|fiquei|me sinto) (?:muito )?(?:feliz|contente|alegre)\b|"
               r"(?:passei na prova|consegui terminar|ganhei (?:uma |um )?(?:competicao|premio|medalha)|tenho uma boa noticia)\b",
    "tristeza": r"(?:estou|to|fiquei|me sinto) (?:muito )?(?:triste|desanimad[oa]|abatid[oa])\b",
    "surpresa": r"(?:estou|to|fiquei|me sinto) (?:muito )?surpres[oa]\b|nao esperava (?:por )?isso\b|que surpresa\b",
    "preocupacao": r"(?:estou|to|fiquei|me sinto) (?:muito )?(?:preocupad[oa]|apreensiv[oa]|com medo)\b",
    "curiosidade": (
        r"(?:estou|to|fiquei|me sinto) (?:(?:bem|muito|super|bastante) )?curios[oa]\b|"
        r"(?:estou|to|fiquei) com (?:(?:muita|bastante) )?curiosidade\b|"
        r"isso (?:despertou minha curiosidade|me deixou curios[oa])\b|"
        r"(?:que descoberta|fiz uma descoberta|"
        r"(?:descobri|encontrei|achei|aprendi|notei|acabei de (?:descobrir|encontrar|aprender|notar)) "
        r"(?:algo|uma coisa|um detalhe|uma ideia|um fato|uma informacao|um jeito)) "
        r"(?:(?:bem|muito|super|bastante|realmente) )?(?:interessante|intrigante|fascinante|incrivel|curios[oa])\b"
    ),
    "frustracao": r"(?:estou|to|fiquei|me sinto) (?:muito )?(?:frustrad[oa]|irritad[oa])\b|isso (?:me )?frustrou\b",
    "empolgacao": r"(?:estou|to|fiquei|me sinto) (?:muito )?(?:empolgad[oa]|animad[oa]|entusiasmad[oa])\b|mal posso esperar\b",
    "neutro": r"(?:estou|to|me sinto) (?:normal|neutr[oa])\b"
}.items()}
RETOMADA = re.compile(r"(?:eu )?(?:ainda (?:me sinto|estou|to) assim|continuo me sentindo assim)$")
CONTEXTO_INDIRETO = re.compile(
    r"^(?:se |e se |imagine|suponha|hipoteticamente|talvez|sera que|acho que|nao (?:estou|to|me sinto|fiquei))"
)
COLISAO = re.compile(
    r"\b(?:e|mas|ou) (?:(?:tambem|um pouco|muito|estou|to|fiquei|me sinto) )*(?:feliz|triste|surpres[oa]|preocupad[oa]|"
    r"curios[oa]|frustrad[oa]|empolgad[oa]|desanimad[oa])\b"
)
RESSALVA_CURIOSIDADE = re.compile(
    r"\b(?:mas|porem|so que) (?:nao|talvez|nem)\b|"
    r"\b(?:so estou brincando|era (?:so )?brincadeira|nao achei (?:nada )?interessante)\b"
)
EXPRESSAO = {
    "alegria": "feliz", "tristeza": "calmo", "surpresa": "surpreso",
    "preocupacao": "calmo", "curiosidade": "curioso", "frustracao": "calmo",
    "empolgacao": "animado", "neutro": "neutro", "risco": "calmo"
}
REACOES = {
    "alegria": ("Que notícia boa! Parabéns. Qual foi a melhor parte?", "Essa conquista merece ser comemorada. Parabéns!"),
    "tristeza": ("Poxa, sinto muito que esteja difícil. Se quiser, me conte o que aconteceu e podemos pensar num próximo passo.",
                 "Pode falar no seu ritmo. O que ajudaria mais agora: conversar sobre isso ou pensar no que fazer?"),
    "surpresa": ("Essa pegou de surpresa! O que você esperava que acontecesse?",
                 "Nossa, que reviravolta! Foi uma surpresa boa ou ainda está entendendo o que aconteceu?"),
    "preocupacao": ("Podemos olhar para isso com calma. O que mais está te preocupando agora?",
                    "Para começar, vale separar o que você já sabe do que ainda precisa descobrir."),
    "curiosidade": ("Que interessante! O que chamou sua atenção nessa descoberta?",
                    "Vamos explorar essa ideia. Qual parte você mais quer entender?"),
    "frustracao": ("Poxa, é difícil quando algo não sai como esperado. Em que ponto ficou travado?",
                  "Que tal dividir o problema em partes? Me conte o que já tentou, e podemos escolher o próximo passo."),
    "empolgacao": ("Que empolgação! O que você está com mais vontade de fazer primeiro?",
                  "Boa! Vale aproveitar essa empolgação e escolher um primeiro passo pequeno."),
    "risco": ("Sinto muito que você esteja passando por isso. Conte agora a um adulto de confiança "
              "que possa ficar com você. Se houver perigo imediato, peça ajuda ao serviço de emergência local.",),
    "neutro": ("Tudo bem. Sobre o que você gostaria de conversar?",
               "Entendi. Podemos seguir para algum assunto que você queira explorar.")
}
TONS = {
    "carinhoso": {"alegria": "Que bom poder comemorar essa notícia com você! Quer me contar como foi?",
                  "curiosidade": "Que bom que você trouxe essa descoberta! Quer me contar o que chamou sua atenção?"},
    "divertido": {"alegria": "Eba, notícia boa merece um confete virtual! Qual foi a melhor parte?",
                  "empolgacao": "Eba! Já dá para imaginar um confete virtual por aqui. Qual é o primeiro passo?",
                  "curiosidade": "Hora de pegar a lupa imaginária! Qual foi a parte mais interessante?"},
    "curioso": {"alegria": "Parabéns! O que mais ajudou você a conseguir isso?",
                "curiosidade": "Boa descoberta! Se você pudesse investigar um detalhe primeiro, qual escolheria?"},
    "tranquilo": {"alegria": "Que boa notícia. Aproveite esse momento, você merece comemorar.",
                  "preocupacao": "Vamos com calma. Se quiser, começamos por uma coisa que dá para resolver agora.",
                  "curiosidade": "Vamos explorar essa descoberta com calma. O que você percebeu primeiro?"}
}


def _sinal_direto(texto):
    if any(marca in texto for marca in ('"', '“', '”', chr(96))):
        return None
    encontrados = set()
    partes = re.findall(r"([^.!?;]+)([.!?;]|$)", texto)
    for frase, pontuacao in partes:
        if pontuacao == "?":
            continue
        parte = normalizar_identidade(frase)
        if CONTEXTO_INDIRETO.match(parte) or COLISAO.search(parte):
            return None
        trecho = re.sub(r"^(?:(?:hoje|ontem|agora|eu) )+", "", parte)
        sinais = {nome for nome, padrao in SINAIS.items() if padrao.match(trecho)}
        if "curiosidade" in sinais and RESSALVA_CURIOSIDADE.search(trecho):
            return None
        encontrados.update(sinais)
    return next(iter(encontrados)) if len(encontrados) == 1 else None


def perceber_sinal(mensagem, historico):
    if re.search(r"\b(?:vou|quero|pretendo|penso em|planejo) (?:me matar|me machucar|tirar minha vida)\b",
                 normalizar_identidade(mensagem)):
        return "risco"
    if RETOMADA.fullmatch(normalizar_identidade(mensagem)):
        anterior = next((item["texto"] for item in reversed(historico[-4:])
                         if item["role"] == "user"), "")
        return _sinal_direto(anterior)
    return _sinal_direto(mensagem)


def reagir(sinal, tom, historico):
    recentes = {item["texto"] for item in historico[-6:] if item["role"] == "model"}
    opcoes = REACOES[sinal]
    preferida = TONS[tom].get(sinal)
    if preferida:
        opcoes = (preferida, *opcoes)
    return next((opcao for opcao in opcoes if opcao not in recentes), opcoes[0])


def expressao_da_resposta(sinal, resposta):
    if sinal:
        return EXPRESSAO[sinal]
    texto = normalizar_identidade(resposta)
    if re.match(r"^(?:parabens|que boa noticia|que noticia boa)\b", texto):
        return "feliz"
    if re.match(r"^(?:sinto muito|vamos com calma|poxa sinto muito)\b", texto):
        return "calmo"
    if re.match(r"^(?:que interessante|boa descoberta)\b", texto):
        return "curioso"
    return "neutro"
