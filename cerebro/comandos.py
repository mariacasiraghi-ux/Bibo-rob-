import re
import unicodedata

from difflib import get_close_matches

if __package__:
    from .identidade import NOME
else:
    from identidade import NOME


ACOES = {
    **{direcao: {"sistema": "motores", "acao": direcao} for direcao in (
        "frente", "tras", "esquerda", "direita", "parar",
        "frente_esquerda", "frente_direita", "tras_esquerda", "tras_direita"
    )},
    **{gesto: {"sistema": "gestos", "acao": gesto} for gesto in (
        "acenar", "dancar", "bracos", "cabeca", "cumprimentar"
    )},
    **{expressao: {"sistema": "rosto", "acao": expressao} for expressao in (
        "feliz", "triste", "bravo", "assustado", "curioso", "sonolento", "neutro",
        "normal", "surpreso", "calmo", "carinho", "animado"
    )},
    "retornar_base": {"sistema": "energia", "acao": "retornar_base"},
    "sair_base": {"sistema": "energia", "acao": "sair_base"},
    "falar": {"sistema": "audio", "acao": "falar", "texto": f"Olá! Eu sou o {NOME}!"}
}
LIMITE_ACOES = 4
MARCADORES_REPETICAO = r"(?:de novo|novamente|outra vez|mais uma vez)"
VERBOS = {
    "dance": "dancar", "danca": "dancar", "dancar": "dancar",
    "acene": "acenar", "acena": "acenar", "acenar": "acenar",
    "pare": "parar", "para": "parar", "parar": "parar",
    "cancele": "parar", "cancela": "parar", "cancele tudo": "parar",
    "cumprimente": "cumprimentar", "cumprimenta": "cumprimentar", "cumprimentar": "cumprimentar",
    "fale": "falar", "fala": "falar", "falar": "falar",
    "recarregue": "retornar_base", "recarregar": "retornar_base", "carregar": "retornar_base",
    "carregue": "retornar_base"
}
PEDIDO = re.compile(
    r"^(?:(?:pode(?:ria)?|consegue) (?:voce )?|voce (?:pode(?:ria)?|consegue) |"
    r"(?:eu )?(?:quero|gostaria|preciso) que voce |(?:vamos|favor) )"
)
NEGACAO = re.compile(r"\b(?:nao|nunca|nem|sem|evite|evitar|proibido)\b")
SEPARADOR = re.compile(r"\s*(?:[;,]\s*(?:e\s+)?(?:depois\s+)?|\s+e\s+(?:entao\s+|depois\s+)?|\s+depois\s+)\s*")
DIRECOES = ("frente", "tras", "esquerda", "direita")
ABREVIACOES_DIRECAO = {"esq": "esquerda", "dir": "direita"}
MOVER_BRACOS = re.compile(
    r"(?:mova|move|mover|movimenta|movimente|movimentar|mexe|mexa|mexer|"
    r"balance|balanca|balancar|agite|agita|agitar|levante|levanta|levantar|"
    r"erga|ergue|erguer) (?:(?:o|os|um|ambos os|seus?) )?(?:braco|bracinho)s?"
)
DIRECAO = r"(?:para |pra |pro |a |o |em )*(\w+(?: \w+)?)"


def normalizar(texto):
    texto = "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                    if not unicodedata.combining(c))
    texto = re.sub(r"\b(?:pfv|pf|pls)\b|\bpor (?:favor|gentileza)\b", "", texto)
    texto = re.sub(r"\b(?:vc|vce)\b", "voce", texto)
    texto = re.sub(r"^(?:oi[, ]+)?(?:bibou|bibo)[,!: ]+", "", texto.strip())
    return " ".join(texto.split()).strip(" ,.!?")


def _acao(trecho, pedido=False):
    trecho = re.sub(
        rf"(?:\s+(?:agora|se puder|por gentileza|um pouco|pra mim|para mim|{MARCADORES_REPETICAO}))+$",
        "", trecho
    )
    if trecho in ACOES:
        return trecho
    if trecho in VERBOS:
        return VERBOS[trecho]
    parar_bracos = re.fullmatch(r"(?:pare|para|parar) de (.+)", trecho)
    if parar_bracos and MOVER_BRACOS.fullmatch(parar_bracos[1]):
        return "parar"
    if re.fullmatch(r"(?:pare|para|parar) de (?:dancar|acenar|andar|se mover|mover|se mexer)|"
                    r"(?:pare|para|parar) (?:tudo|o movimento)|(?:cancele|cancela) (?:o comando|a sequencia)|"
                    r"(?:fique|fica) parado", trecho):
        return "parar"
    mover = re.fullmatch(r"(?:va|vai|ande|anda|andar|avance|avanca|avancar|siga|segue|seguir|vire|vira|virar|gire|gira|girar|"
                         r"mova-se|mover-se|mova|mover|recue|recua|recuar) " + DIRECAO, trecho)
    if mover:
        direcao = ABREVIACOES_DIRECAO.get(mover[1], mover[1]).replace(" ", "_")
        if direcao in ACOES and ACOES[direcao]["sistema"] == "motores" and direcao != "parar":
            return direcao
        if direcao.isalpha() and len(direcao) >= 4:
            proximas = get_close_matches(direcao, DIRECOES, n=2, cutoff=.85)
            if len(proximas) == 1:
                return proximas[0]
    if trecho in ("avance", "avanca", "avancar", "siga em frente"):
        return "frente"
    if trecho in ("recue", "recua", "recuar", "de marcha a re"):
        return "tras"
    if MOVER_BRACOS.fullmatch(trecho):
        return "bracos"
    if re.fullmatch(r"(?:mova|mover|mexe|mexa|balance) (?:a )?cabeca", trecho):
        return "cabeca"
    if re.fullmatch(r"(?:de|da|mande|manda|mandar) (?:um )?(?:tchau|aceno)", trecho):
        return "acenar"
    if re.fullmatch(r"(?:volte|volta|voltar|retorne|retorna|retornar|va|vai|ir) (?:para |pra )?(?:a )?base", trecho):
        return "retornar_base"
    if re.fullmatch(r"(?:saia|sai|sair|desconecte) da base", trecho):
        return "sair_base"
    expressao = re.fullmatch(r"(?:fique|fica|pareca|mostre (?:uma )?expressao) (\w+)", trecho)
    if expressao and ACOES.get(expressao[1], {}).get("sistema") == "rosto":
        return expressao[1]
    if " " not in trecho and len(trecho) >= 4:
        # Corrige apenas palavras isoladas do vocabulário de ação.
        candidatos = {VERBOS[v] for v in get_close_matches(trecho, VERBOS, n=4, cutoff=.8)}
        if len(candidatos) == 1 and (pedido or trecho[0] in "adpr"):
            return candidatos.pop()
    return None


def identificar_acao_proposta(texto):
    trecho = PEDIDO.sub("", normalizar(texto))
    if NEGACAO.search(trecho):
        return None
    return _acao(trecho)


def referencia_valida(valor):
    return (isinstance(valor, list) and 1 <= len(valor) <= LIMITE_ACOES
            and all(isinstance(acao, str) and acao in ACOES and acao != "parar" for acao in valor))


CONSULTAS_ESTADO = {tipo: re.compile(padrao) for tipo, padrao in {
    "bateria": (
        r"(?:qual (?:e )?(?:a )?|a )?sua (?:bateria|carga)(?: virtual)?|"
        r"qual (?:e )?a (?:bateria|carga)(?: virtual)?(?: (?:do bibou|do robo))?|"
        r"(?:em )?quantos por cento (?:esta|ta|ficou) (?:a |sua |a sua )?(?:bateria|carga)|"
        r"(?:com )?(?:quanto|quanta|quantos por cento)(?: de)? (?:bateria|carga) "
        r"(?:voce|o bibou) (?:ainda )?(?:tem|esta|ta|ficou)|"
        r"(?:voce |o bibou )?(?:esta|ta|ficou) com (?:quanto|quanta|quantos por cento)(?: de)? (?:bateria|carga)|"
        r"(?:qual (?:e )?)?(?:o |a )?(?:nivel|percentual|porcentagem|estado) d[ae] (?:(?:sua|seu) )?(?:bateria|carga)(?: virtual)?|"
        r"(?:quanto|quanta|quantos por cento|qual a porcentagem)(?: de)? (?:bateria|carga)"
        r"(?: (?:voce )?(?:tem|resta|sobrou|ainda tem))?|"
        r"como (?:esta|vai) (?:(?:a|sua|a sua) )?bateria|"
        r"(?:voce )?ta com quanto de (?:bateria|carga)|(?:a |sua )?bateria|"
        r"(?:voce |ce )?tem (?:quanto|quanta)(?: de)? (?:bateria|carga)|"
        r"(?:quanto|quanta) (?:bateria|carga) (?:o )?(?:bibou|bibo|robo) tem"
    ),
    "recarga": (
        r"(?:voce |o bibou )?(?:ja |ainda )?(?:esta|ta) (?:se )?(?:carregando|recarregando|na base|fora da base)|"
        r"(?:voce )?precisa (?:se )?(?:recarregar|carregar|voltar (?:a|pra) base)|"
        r"(?:a |sua )?(?:bateria|carga) (?:ja )?(?:acabou de carregar|esta cheia|esta carregando|esta baixa|esta completa)|"
        r"(?:a |sua )?recarga|(?:como esta|qual (?:e )?o estado d[ae]) (?:a |sua )?recarga"
    ),
    "sensores": (
        r"(?:(?:quais (?:sao )?as |mostre as |as )?leituras d(?:os|e seus) |"
        r"(?:como estao|quais sao) (?:os |seus |os seus )?|(?:meus|seus|os) )?sensores(?: virtuais)?|"
        r"qual (?:e )?(?:a )?(?:sua )?(?:distancia|inclinacao|velocidade)(?: virtual| atual| ate o obstaculo| a frente)?|"
        r"(?:ha|tem|existe|voce detecta) (?:um |algum )?obstaculo(?: (?:na|a) frente| por perto)?"
    ),
    "conexao": (
        r"(?:voce |o esp32 )?(?:esta|ta|continua) (?:conectad[oa]|desconectad[oa]|online|offline)"
        r"(?: (?:ao |com o |com a )?(?:esp32|simulador|esp32 virtual|api|cerebro))?|"
        r"(?:como (?:esta|vai)|qual (?:e )?o estado d[ae]) (?:a |sua )?conexao(?: (?:do|com o) (?:esp32|simulador))?|"
        r"(?:a |sua )?conexao"
    ),
    "movimentos": r"(?:movimentos? (?:atuais|atual)|(?:como|para onde) (?:voce )?(?:esta|ta) (?:andando|se movendo)|qual (?:e )?(?:o )?movimento atual)",
    "internet": r"(?:voce )?(?:esta|ta) (?:conectado|conectada) (?:a |na )?internet",
    "estado": (
        r"(?:qual (?:e )?)?(?:o )?(?:(?:seu )?(?:estado|status) (?:virtual|operacional)(?: (?:do bibou|do robo|do simulador))?|"
        r"seu (?:estado|status)|(?:estado|status) (?:do bibou|do robo|do simulador))|"
        r"em que estado (?:voce )?(?:esta|ta)|"
        r"como (?:voce )?(?:esta|ta) (?:funcionando|operando)|"
        r"(?:voce )?(?:esta|ta) (?:em movimento|parado|parada|movimentando|gesticulando|disponivel|operando)"
    )
}.items()}


TEMPO_ATUAL = re.compile(
    r"\b(?:agora(?: mesmo)?|atualmente|n(?:esse|este) momento|neste instante|no momento|atual)\b"
)
INTRODUCAO_CONSULTA = re.compile(
    r"^(?:me |nos )?(?:dizer|falar|informar|mostrar|diga|informe|mostre|fala|fale) "
)
INTRODUCAO_ESTADO = re.compile(r"^(?:(?:eu )?(?:quero|gostaria de|preciso) saber|(?:voce )?sabe) ")


def interpretar_consulta_operacional(mensagem):
    texto = normalizar(mensagem)
    texto = " ".join(TEMPO_ATUAL.sub(" ", texto).split()).strip(" ,")
    texto = re.sub(r"^e\s*,\s*|^e\s+(?=(?:qual|quanto|como|voce|esta)\b)", "", texto)
    trecho = PEDIDO.sub("", texto)
    consulta = INTRODUCAO_ESTADO.sub("", INTRODUCAO_CONSULTA.sub("", trecho))
    consulta = re.sub(r"\b(?:batera|bateriaa|batreia|baterai|battria)\b", "bateria", consulta)
    consulta = re.sub(r"\b(?:conecao|conexaoo)\b", "conexao", consulta)
    consulta = re.sub(r"\b(?:se ta|ce ta|c ta|voce tem ai)\b", "voce ta", consulta)
    return next((tipo for tipo, padrao in CONSULTAS_ESTADO.items() if padrao.fullmatch(consulta)), None)


def interpretar_intencao(mensagem, referencia=None):
    texto = normalizar(mensagem)
    pergunta = mensagem.rstrip().endswith("?") or bool(re.match(
        r"^(?:qual|quanto|quantos|quanta|como|o que|que |quais|por que|tem |voce sabe|voce esta|esta |"
        r"voce faz|da para|e possivel)\b", texto
    ))
    pedido = bool(PEDIDO.match(texto))
    opcoes = re.split(r"\s+ou\s+", PEDIDO.sub("", texto))
    if len(opcoes) > 1 and any(_acao(opcao) for opcao in opcoes):
        return ("negado" if NEGACAO.search(texto) else "ambiguo"), []
    if _acao(texto) == "parar":
        return "executar", ["parar"]
    trecho = PEDIDO.sub("", texto)
    consulta = INTRODUCAO_CONSULTA.sub("", trecho)
    consulta_educada = consulta != trecho and _acao(trecho, pedido) is None
    tipo_operacional = interpretar_consulta_operacional(mensagem)
    if tipo_operacional:
        return tipo_operacional, []
    if (pergunta and not pedido) or consulta_educada:
        capacidade_bracos = re.fullmatch(r"(?:(?:voce )?sabe|e possivel) (.+)", consulta)
        if capacidade_bracos and MOVER_BRACOS.fullmatch(capacidade_bracos[1]):
            return "capacidades", []
        if re.fullmatch(
            r"(?:o que (?:voce|o bibou) (?:pode|consegue|sabe) fazer|"
            r"quais (?:sao )?(?:as |suas |os )?(?:capacidades|habilidades|funcoes|comandos)(?: virtuais)?|"
            r"(?:voce )?sabe (?:dancar|acenar|andar)|(?:suas )?capacidades)", consulta
        ):
            return "capacidades", []
        return "conversa", []

    trechos = SEPARADOR.split(texto)
    pedidos = [bool(PEDIDO.match(trecho)) for trecho in trechos]
    trechos = [PEDIDO.sub("", trecho, count=1) for trecho in trechos]
    negados = [bool(NEGACAO.search(trecho)) for trecho in trechos]
    trechos = [re.sub(r"^(?:eu )?(?:nao|nunca|nem) (?:quero que voce )?", "", trecho) for trecho in trechos]
    acoes = [_acao(trecho, explicito) for trecho, explicito in zip(trechos, pedidos)]
    if any(acao == "parar" and not negado for acao, negado in zip(acoes, negados)):
        return "executar", ["parar"]
    repetir = re.fullmatch(r"(?:repita|repete|repetir)(?: (?:isso|a ultima acao|o ultimo comando))?|"
                           rf"(?:faca|faz|fazer)(?: isso)? {MARCADORES_REPETICAO}|{MARCADORES_REPETICAO}", trechos[0])
    if len(trechos) == 1 and repetir and not any(negados):
        return ("executar", referencia) if referencia_valida(referencia) else ("referencia", [])
    forma_acao = re.compile(r"^(?:(?:nao|nunca|nem|evite) )?(?:pare|dance|acene|dancar|acenar|"
                            r"va|vai|ande|anda|vire|gire|mova|mova-se|mexa|faca|faz|fique|mostre|"
                            r"recarregue|carregue|saia|volte|retorne|repita|avance|recue|cancele)\b")
    acao_complexa = pedido and bool(re.match(
        r"^(?:fazer|faca|mostrar|mostre|dar|de|executar|realizar|inventar) +(?:uma? +)?"
        r"(?:coreografia|dancinha|movimento|gesto|aceno|sequencia|saudacao)\b", trechos[0]
    ))
    intencao = repetir or acao_complexa or any(acoes) or any(forma_acao.match(trecho) for trecho in trechos)
    if any(negados):
        return ("negado", []) if intencao else ("conversa", [])
    if len(acoes) <= LIMITE_ACOES and all(acoes):
        return "executar", acoes
    if not intencao:
        return "conversa", []
    if len(trechos) != 1 or re.search(r"\b(?:ou|talvez|qualquer)\b", texto):
        return "ambiguo", []
    return ("complexo", []) if acao_complexa else ("ambiguo", [])


def interpretar_comando(texto):
    tipo, acoes = interpretar_intencao(texto)
    return ACOES[acoes[0]].copy() if tipo == "executar" and len(acoes) == 1 else None
