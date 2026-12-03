"""Raciocinio sobre premissas explicitas e leituras do simulador."""

import ast
import re
from fractions import Fraction
from operator import add, mul, neg, pos, sub, truediv

from comandos import ACOES, identificar_acao_proposta, normalizar


PLANEJAMENTO = re.compile(
    r"^(?:voce )?(?:(?:pode|poderia) (?:me )?|me )?"
    r"(?:planeje|planejar|organize|organizar|ordene|ordenar|ajude a (?:planejar|organizar|ordenar)|"
    r"(?:quero|preciso de|faca|fazer|monte|montar|crie|criar|elabore|elaborar|"
    r"proponha|propor|sugira|sugerir|sugere|recomende|recomenda|de|da) "
    r"(?:(?:um|uma|uma boa) )?(?:plano|roteiro|estrategia|sequencia|cronograma|sugestao|sugestoes|organizacao)|"
    r"como (?:posso |devo )?(?:organizar|planejar|ordenar)|"
    r"(?:qual (?:e |seria )?(?:a |uma )?)?(?:plano|roteiro|estrategia|sugestao))"
    r"(?=\b|:)"
)
DIVISAO_TAREFAS = re.compile(
    r"\s*(?:[,;]\s*(?:e\s+)?(?:depois\s+)?|\s+e\s+(?:depois\s+|entao\s+)?|\s+depois\s+)\s*",
    re.IGNORECASE
)
COMPLEXIDADE = re.compile(r"\b(?:cronograma|orcamento|dependencias|distribuir responsabilidades|"
                          r"varias equipes|conciliar prazos|gestao de riscos)\b")
PASSOS_VIRTUAIS = {
    "dancar": "dançar", "acenar": "acenar", "parar": "parar",
    "bracos": "mover os braços", "cabeca": "mover a cabeça", "cumprimentar": "cumprimentar",
    "frente": "andar para frente", "tras": "recuar", "esquerda": "virar à esquerda",
    "direita": "virar à direita", "frente_esquerda": "andar na diagonal para frente e à esquerda",
    "frente_direita": "andar na diagonal para frente e à direita",
    "tras_esquerda": "recuar na diagonal à esquerda", "tras_direita": "recuar na diagonal à direita",
    "retornar_base": "retornar à base virtual", "sair_base": "sair da base virtual", "falar": "falar"
}


def pedido_planejamento(mensagem):
    return bool(PLANEJAMENTO.match(normalizar(mensagem)))


def _limites_do_plano(acoes, estado):
    if estado is None:
        return " Antes de pedir um movimento, confira se o simulador está disponível."
    avisos = []
    locomocao = any(ACOES[acao]["sistema"] == "motores" and acao != "parar" for acao in acoes)
    gestos = any(ACOES[acao]["sistema"] == "gestos" for acao in acoes)
    if locomocao or gestos:
        if estado["bateria"] <= estado["limite_critico"]:
            avisos.append("A bateria está crítica. Recarregue antes de pedir os movimentos.")
        if estado["recarga"] != "fora" and "sair_base" not in acoes:
            avisos.append("Antes de pedir movimento, aguarde a recarga e saia da base.")
        if locomocao and not estado["seguro"]:
            avisos.append("Antes de pedir locomoção, confira os alertas dos sensores.")
    if "retornar_base" in acoes and acoes[-1] not in ("retornar_base", "parar"):
        avisos.append("Separe o retorno à base em outra sequência e verifique a recarga antes de continuar.")
    return " " + " ".join(avisos) if avisos else ""


def planejar(mensagem, estado, simplificar=False):
    texto = normalizar(mensagem)
    inicio = PLANEJAMENTO.match(texto)
    if not inicio:
        return None
    objetivo_normalizado = texto[inicio.end():].strip(" :,-")
    objetivo_normalizado = re.sub(r"^(?:(?:voce )?(?:sugere|recomenda) )?(?:para |pra |de |sobre )",
                                 "", objetivo_normalizado)
    if ":" in texto and ":" in mensagem:
        _, _, lista_normalizada = texto.partition(":")
        objetivo_normalizado = lista_normalizada.strip() or objetivo_normalizado
    if not objetivo_normalizado:
        return "Qual objetivo você quer alcançar com o plano?"
    # Usar o catálogo para reconhecer ações sem executá-las.
    partes = DIVISAO_TAREFAS.split(objetivo_normalizado)
    nomes_de_etapa = {"danca": "dancar", "aceno": "acenar", "parada": "parar", "recarga": "retornar_base"}
    acoes = [identificar_acao_proposta(parte) or nomes_de_etapa.get(parte) for parte in partes]
    if len(acoes) <= 12 and all(acoes):
        passos = [PASSOS_VIRTUAIS.get(acao, f"mostrar a expressão {acao}") for acao in acoes]
        roteiro = "\n".join(f"{i}. {passo.capitalize()}." for i, passo in enumerate(passos, 1))
        return (f"Claro! Eu sugiro esta ordem:\n{roteiro}\n"
                "Quando quiser testar, você pode pedir os passos separadamente. "
                "Durante um movimento, diga 'pare' se quiser interrompê-lo." + _limites_do_plano(acoes, estado))
    if refere_ao_robo(mensagem) and any(acoes) and not all(acoes):
        etapas = ", ".join(parte for parte, acao in zip(partes, acoes) if acao is None)
        return ("Posso montar o plano com as ações virtuais que conheço. "
                f"Pode esclarecer estas etapas para eu verificar se o BIBOU consegue realizá-las? {etapas}.")
    if COMPLEXIDADE.search(texto) and not simplificar:
        return None
    lista = re.split(r":\s*", mensagem, maxsplit=1)
    if len(lista) == 2 and len(partes) > 1 and len(partes) <= 12:
        tarefas = DIVISAO_TAREFAS.split(lista[1].strip(" .?!"))
        roteiro = "\n".join(f"{i}. {tarefa}." for i, tarefa in enumerate(tarefas, 1))
        return f"Claro! Sugiro começar com esta ordem:\n{roteiro}\nDepois, confira se cada etapa ficou pronta para a próxima."
    objetivo = re.split(r"\s+(?:para|pra)\s+|:\s*", mensagem.strip(" .?!"), maxsplit=1, flags=re.IGNORECASE)
    meta = objetivo[-1] if len(objetivo) == 2 else objetivo_normalizado
    return (f"Para {meta}, sugiro três passos. Primeiro, defina como reconhecer um bom resultado. "
            "Depois, divida o trabalho em tarefas pequenas e comece pela que desbloqueia as outras. "
            "Por fim, confira o resultado e ajuste o plano.")


ENQUADRAMENTO = re.compile(
    r"^(?:e se\b|se\b|suponha\b|imagine\b|hipoteticamente\b|num cenario\b|"
    r"(?:(?:pode|poderia) (?:me )?)?(?:compare\b|comparar\b|sugira\b|sugerir\b|"
    r"planeje\b|planejar\b|proponha\b|monte um plano\b|elabore um plano\b|"
    r"explique\b|explicar\b|analise\b|analisar\b)|"
    r"(?:quero|preciso de|pode sugerir|faca|fazer|crie|criar) um plano\b|(?:voce )?(?:sugere|recomenda)\b|devo\b|e melhor\b|por que\b|"
    r"(?:pode|poderia) (?:me )?(?:fazer|montar|criar|elaborar) um plano\b|"
    r"(?:me )?ajude a (?:decidir|planejar|comparar)\b|sugestao\b|hipotese\b|cen[a-z]rio hipotetico\b|"
    r"(?:qual|o que|como) .*\b(?:sugere|recomenda|melhor|vantagens|plano)\b)"
)
SITUACAO = re.compile(r"\b(?:bateria|carga|recarga|recarregar|obstaculo|locomocao|movimento|mover|andar|base|bloqueou|parou)\b")
ROBO = re.compile(r"\b(?:bibou|esp32|simulador|sua bateria|seus sensores|sua recarga|seu estado|sua base|voce parou|voce bloqueou)\b")
HIPOTESE = re.compile(r"^(?:e se|se|suponha|imagine|hipoteticamente|num cenario)\b")
QUANTIFICADOR = re.compile(
    r"^(?:(?:se|suponha que|considere que|imagine que) )?"
    r"(?P<quant>todos?|todas?|qualquer|nenhum|nenhuma|nenhuns|nenhumas)\s+"
)
VERBOS_PREDICADO = {
    "e": "ser", "sao": "ser", "precisa": "precisar", "precisam": "precisar",
    "necessita": "precisar", "necessitam": "precisar", "requer": "precisar", "requerem": "precisar",
    "tem": "ter", "possui": "ter", "possuem": "ter", "usa": "usar", "usam": "usar",
    "depende": "depender", "dependem": "depender", "pode": "poder", "podem": "poder",
    "vive": "viver", "vivem": "viver", "participa": "participar", "participam": "participar"
}
ARTIGO = re.compile(r"^(?:o|a|os|as|um|uma|uns|umas) ")
CLAUSULA = re.compile(
    rf"^(?P<sujeito>[a-z][a-z0-9 ]*?) (?P<negacao>nao )?"
    rf"(?P<verbo>{'|'.join(VERBOS_PREDICADO)}) (?P<objeto>[a-z][a-z0-9 -]*)$"
)
PREFIXO_LOGICO = re.compile(
    r"^(?:(?:logo|entao|portanto|assim|concluindo|pela(?:s)? premissa(?:s)?)\b[, ]*|"
    r"(?:podemos concluir|e correto dizer|isso significa) que |"
    r"(?:premissa(?:s)?|conclusao|cenario hipotetico|hipotese)\s*(?::|-) *|"
    r"(?:sabemos|considere|suponha|imagine) que )"
)
OPINIAO_DECLARADA = re.compile(
    r"(?:^|(?<=[.!?;]))\s*(?:na minha opiniao|para mim|acredito que|acho que|eu acho que)\b[^.!?;]*"
)
FRASES_LOGICAS = re.compile(
    r"[.!?;,]|"
    r"\s+e\s+(?=(?:[oa]s? )?[a-z][a-z0-9]*(?: nao)? e (?:(?:um|uma) )?[a-z]+(?:[,.;?!]|$))"
)
PERGUNTA_HIPOTETICA = re.compile(
    r"^(?:o que (?:aconteceria|acontece|ocorreria|ocorre|mudaria)|"
    r"como (?:seria|ficaria|voce reagiria)|qual seria o efeito) se\b"
)
SEM_OBSTACULO = re.compile(r"\b(?:sem|nao (?:houvesse|tivesse|encontrasse|detectasse)|nenhum)"
                           r"(?: (?:um|nenhum))? obstaculo")
BASE_INDISPONIVEL = re.compile(r"\b(?:indisponivel|desconectad[ao]|inacessivel|fora do ar|"
                               r"nao (?:estivesse disponivel|funcionasse|respondesse))\b")


def _hipotese_operacional(texto):
    if not (HIPOTESE.match(texto) or PERGUNTA_HIPOTETICA.match(texto)):
        return None
    condicao = re.split(r"[,;]", texto, maxsplit=1)[0]
    bateria_implicita = re.search(r"\ba bateria (?:caisse|cair|chegasse|chegar|ficasse|ficar)\b", condicao)
    if not (ROBO.search(condicao) or re.search(r"\bvoce\b", condicao) or bateria_implicita):
        return None
    if re.search(r"\bbase\b", condicao) and BASE_INDISPONIVEL.search(condicao):
        return "base", condicao
    if re.search(r"\bobstaculos?\b", condicao):
        return "obstaculo", condicao
    if re.search(r"\b(?:bateria|carga)\b", condicao) and (
        "%" in condicao or "por cento" in condicao or re.search(r"\b(?:caisse|cair|chegasse|chegar|ficasse|ficar|acabasse)\b", condicao)
    ):
        return "bateria", condicao
    return None


OPERADORES = {ast.Add: add, ast.Sub: sub, ast.Mult: mul, ast.Div: truediv, ast.UAdd: pos, ast.USub: neg}
NUMERO = r"\d{1,8}(?:[.,]\d{1,6})?"


def pedido_reflexivo(mensagem):
    texto = normalizar(mensagem)
    return bool(pedido_planejamento(mensagem) or _hipotese_operacional(texto) or ENQUADRAMENTO.match(texto) or any(
        QUANTIFICADOR.match(_limpar_clausula(trecho))
        for trecho in FRASES_LOGICAS.split(texto)
    ))


def refere_ao_robo(mensagem):
    texto = normalizar(mensagem)
    return bool(ROBO.search(texto) or _hipotese_operacional(texto))


def _calcular(expressao):
    expressao = re.sub(r"(?<=\d),(?=\d)", ".", expressao)
    expressao = re.sub(r"\b(?:mais|menos|vezes|dividido por)\b|[x×÷]", lambda m: {
        "mais": "+", "menos": "-", "vezes": "*", "dividido por": "/", "x": "*", "×": "*", "÷": "/"
    }[m[0]], expressao).strip()
    if len(expressao) > 96 or not re.fullmatch(r"[\d.()+*/ -]+", expressao):
        return None
    try:
        arvore = ast.parse(expressao, mode="eval")
        if sum(1 for _ in ast.walk(arvore)) > 32:
            return None

        def numero(no):
            if isinstance(no, ast.Constant) and type(no.value) in (int, float):
                literal = ast.get_source_segment(expressao, no)
                if literal is None or re.fullmatch(NUMERO, literal) is None:
                    raise ValueError
                return Fraction(literal)
            if isinstance(no, ast.UnaryOp) and type(no.op) in (ast.UAdd, ast.USub):
                return OPERADORES[type(no.op)](numero(no.operand))
            if isinstance(no, ast.BinOp) and type(no.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
                valor = OPERADORES[type(no.op)](numero(no.left), numero(no.right))
                if abs(valor) > 10**12:
                    raise ValueError
                return valor
            raise ValueError

        return expressao, numero(arvore.body)
    except ZeroDivisionError:
        return expressao, None
    except (SyntaxError, ValueError, OverflowError, RecursionError):
        return None


def _matematica(texto, anteriores):
    pergunta = re.fullmatch(r"(?:quanto (?:e|da)|calcule|resolva)\s+(.+)", texto)
    expressao = pergunta[1] if pergunta else texto
    percentual = re.fullmatch(rf"({NUMERO})\s*% de ({NUMERO})", expressao)
    if percentual:
        taxa, base = (Fraction(valor.replace(",", ".")) for valor in percentual.groups())
        return f"{percentual[1]}% de {percentual[2]} \u00e9 {taxa * base / 100}, pois o percentual divide a taxa por 100 antes de multiplicar."
    calculo = _calcular(expressao) if pergunta or re.search(r"\d\s*[-+*/x×÷]\s*[\d(]", texto) else None
    if calculo:
        conta, valor = calculo
        return (f"{conta} = {valor}." if valor is not None
                else "A divis\u00e3o por zero n\u00e3o tem resultado definido.")

    problema = re.fullmatch(
        r"(?:eu )?tenho (\d{1,8}) ([a-z]+)[,.]?\s+(?:e )?(ganhei|recebi|perdi|retirei) "
        r"(\d{1,8})(?: ([a-z]+))?[,.]?\s+quant[oa]s? (?:[a-z]+ )?(?:tenho|restam|sobraram)(?: agora)?", texto
    )
    if problema:
        inicial, item, operacao, quantidade, unidade = problema.groups()
        if unidade and unidade.rstrip("s") != item.rstrip("s"):
            return "Os itens mencionados s\u00e3o diferentes. Qual quantidade devo calcular?"
        sinal = "+" if operacao in ("ganhei", "recebi") else "-"
        total = int(inicial) + (1 if sinal == "+" else -1) * int(quantidade)
        if total < 0:
            return "A retirada \u00e9 maior que a quantidade inicial. Como devo tratar a falta?"
        return f"Pelos dados do problema, o total \u00e9 {total} ({inicial} {sinal} {quantidade})."

    contexto = re.fullmatch(
        r"(?:e )?se eu (ganhar|adicionar|somar|perder|retirar) (?:mais )?(\d{1,8})(?: ([a-z]+))?", texto
    )
    if contexto:
        for anterior in reversed(anteriores):
            base = re.fullmatch(r"(?:eu )?tenho (\d{1,8}) ([a-z]+)", anterior)
            if base:
                if contexto[3] and contexto[3].rstrip("s") != base[2].rstrip("s"):
                    return f"A quantidade anterior era de {base[2]}. Qual era a quantidade inicial de {contexto[3]}?"
                sinal = "-" if re.search(r"\b(?:perder|retirar)\b", texto) else "+"
                inicial, variacao = int(base[1]), int(contexto[2])
                total = inicial - variacao if sinal == "-" else inicial + variacao
                if total < 0:
                    return f"Voc\u00ea mencionou {inicial} {base[2]}. Isso \u00e9 menos que {variacao}, ent\u00e3o preciso saber como tratar a falta."
                return f"Nessa hip\u00f3tese, a partir de {inicial} {base[2]} que voc\u00ea mencionou, seriam {total} ({inicial} {sinal} {variacao})."
        return "Qual era a quantidade inicial neste contexto?"


def _limpar_clausula(texto):
    anterior = texto.strip(" ,")
    while True:
        atual = PREFIXO_LOGICO.sub("", anterior).strip(" ,")
        if atual == anterior:
            return atual
        anterior = atual


def _categoria(texto):
    def singular(palavra):
        for plural, singular_ in (("oes", "ao"), ("aes", "ao"), ("ais", "al"), ("eis", "el"), ("is", "il")):
            if len(palavra) > len(plural) + 1 and palavra.endswith(plural):
                return palavra[:-len(plural)] + singular_
        if len(palavra) > 3 and palavra.endswith("s") and palavra not in ("lapis", "onibus", "pais", "virus", "mes"):
            return palavra[:-1]
        return palavra

    return " ".join(singular(palavra) for palavra in ARTIGO.sub("", texto).split())


def _ler_clausula(texto, geral=False):
    partes = CLAUSULA.fullmatch(texto)
    if not partes:
        return None
    sujeito = _categoria(partes["sujeito"]) if geral else ARTIGO.sub("", partes["sujeito"])
    verbo = VERBOS_PREDICADO[partes["verbo"]]
    objeto = partes["objeto"]
    if verbo == "ser":
        objeto = _categoria(objeto)
    elif verbo == "precisar":
        objeto = objeto.removeprefix("de ")
    return sujeito, (verbo, objeto, partes["negacao"] is None)


def _deduzir(texto, anteriores):
    partes = [_limpar_clausula(trecho) for item in [*anteriores, texto]
              for trecho in FRASES_LOGICAS.split(OPINIAO_DECLARADA.sub("", item)) if trecho.strip()]
    if not partes or not any(QUANTIFICADOR.match(parte) for parte in partes[:-1]):
        return None

    # Cita\u00e7\u00f5es do usu\u00e1rio s\u00e3o premissas, sem valor de telemetria ou evid\u00eancia independente.
    pergunta = _ler_clausula(partes[-1])
    if pergunta is None:
        return "Qual conclus\u00e3o voc\u00ea quer testar com essas premissas?"
    sujeito, alvo = pergunta
    regras, premissas = {}, set()
    for parte in partes[:-1]:
        quantificador = QUANTIFICADOR.match(parte)
        if quantificador:
            regra = _ler_clausula(parte[quantificador.end():], geral=True)
            if regra:
                classe, (verbo, objeto, afirmativo) = regra
                if quantificador["quant"].startswith("nenh"):
                    afirmativo = False
                regras.setdefault(classe, set()).add((verbo, objeto, afirmativo))
        else:
            caso = _ler_clausula(parte)
            if caso and caso[0] == sujeito:
                premissas.add(caso[1])

    fila = sorted(premissas)
    derivadas = set(premissas)
    for verbo, classe, afirmativo in fila:
        if verbo == "ser" and afirmativo:
            novas = regras.get(classe, set()) - derivadas
            derivadas.update(novas)
            fila.extend(sorted(novas))
    if any((verbo, objeto, not sinal) in derivadas for verbo, objeto, sinal in derivadas):
        return ("As premissas entram em conflito para o caso citado. Elas sustentam uma afirma\u00e7\u00e3o "
                "e a sua nega\u00e7\u00e3o, ent\u00e3o preciso que voc\u00ea confirme qual premissa vale.")
    if alvo in derivadas:
        if alvo in premissas:
            return "Sim. Uma das premissas j\u00e1 afirma isso sobre o caso citado."
        return "Sim, pelas premissas. O caso citado pertence \u00e0 categoria inicial, e a regra geral se aplica a ele."
    if (alvo[0], alvo[1], not alvo[2]) in derivadas:
        return "N\u00e3o, pelas premissas. A regra ou o caso informado sustenta a conclus\u00e3o oposta."
    return ("As premissas dadas n\u00e3o bastam para concluir isso. "
            "Qual regra ou fato liga o caso citado \u00e0 conclus\u00e3o?")

def _comparar(texto):
    valores = re.search(
        rf"\b(\w+) custa ({NUMERO}) (real|reais) e (\w+) custa ({NUMERO}) (real|reais)\b", texto
    )
    if valores and re.search(r"\b(?:barat[oa]|car[oa]|preco|compare|diferenca)\b", texto):
        a, b = (Fraction(valores[i].replace(",", ".")) for i in (2, 5))
        nome_a, nome_b = valores[1].upper(), valores[4].upper()
        if a == b:
            return f"Pelos pre\u00e7os informados, {nome_a} e {nome_b} custam o mesmo."
        menor, maior = (nome_a, nome_b) if a < b else (nome_b, nome_a)
        diferenca = f"{float(abs(a - b)):.2f}".replace(".", ",")
        return f"Pelo pre\u00e7o informado, {menor} \u00e9 a op\u00e7\u00e3o mais barata e {maior} a mais cara. A diferen\u00e7a \u00e9 R$ {diferenca}."
    if re.search(r"\bqual (?:e )?(?:a )?melhor\b", texto):
        return "Qual crit\u00e9rio importa mais para voc\u00ea, como custo, tempo ou facilidade? Preciso dele para recomendar uma op\u00e7\u00e3o."


def _analisar_hipotese(cenario, estado):
    tipo, condicao = cenario
    if tipo == "base":
        return ("Se a base virtual estivesse indispon\u00edvel, o retorno para recarga falharia. "
                "Se a busca ou a recarga j\u00e1 estivesse em andamento, ela seria interrompida.")
    if tipo == "obstaculo":
        if SEM_OBSTACULO.search(condicao):
            return ("Sem obst\u00e1culo, essa barreira seria removida. A bateria, a inclina\u00e7\u00e3o "
                    "e a etapa da recarga ainda determinariam se a locomo\u00e7\u00e3o estaria dispon\u00edvel.")
        return ("Se meus sensores detectassem um obst\u00e1culo pr\u00f3ximo, eu pararia se estivesse andando "
                "e bloquearia novos movimentos das rodas enquanto o caminho estivesse obstru\u00eddo.")
    percentual = re.search(r"(?<![\d.,])(-?\d{1,3})\s*(?:%|por cento\b)", condicao)
    if percentual is None or not 0 <= int(percentual[1]) <= 100:
        return "Qual percentual inteiro de bateria entre 0% e 100% devo considerar?"
    if estado is None:
        return "N\u00e3o consegui confirmar os limites de bateria do ESP32 virtual agora."
    nivel = int(percentual[1])
    if nivel <= estado["limite_critico"]:
        return (f"Se minha bateria ca\u00edsse para {nivel}%, ela estaria cr\u00edtica. Fora da base, eu pararia "
                "as rodas e os gestos, e a locomo\u00e7\u00e3o seria bloqueada at\u00e9 a recarga.")
    if nivel <= estado["limite_baixo"]:
        return (f"Com {nivel}% nesse cen\u00e1rio, minha bateria estaria baixa. Se eu estivesse fora da base, "
                "o monitor iniciaria o retorno autom\u00e1tico para recarga se a base e o caminho estivessem dispon\u00edveis.")
    return (f"Com {nivel}% nesse cen\u00e1rio, minha bateria estaria acima do limite baixo. "
            "Esse n\u00edvel, por si s\u00f3, n\u00e3o acionaria o retorno para recarga.")


def _analisar_robo(texto, estado):
    if estado is None:
        return "N\u00e3o consegui confirmar o estado do ESP32 virtual. Posso analisar um cen\u00e1rio se voc\u00ea me der os valores."
    nivel = estado["bateria"]
    inicio = f"Com os {nivel}% de bateria medidos"
    if estado["recarga"] != "fora":
        return inicio + ", estou no ciclo da base. A locomo\u00e7\u00e3o fica indispon\u00edvel at\u00e9 eu sair da base."
    if estado["obstaculo"]:
        return ("Os sensores indicam um obst\u00e1culo pr\u00f3ximo, ent\u00e3o a locomo\u00e7\u00e3o est\u00e1 bloqueada. "
                "Minha sugest\u00e3o \u00e9 liberar o caminho e conferir os sensores antes de pedir movimento.")
    if nivel <= estado["limite_critico"]:
        return inicio + ", a locomo\u00e7\u00e3o est\u00e1 bloqueada por bateria cr\u00edtica. A prioridade \u00e9 recarregar."
    if nivel <= estado["limite_baixo"]:
        return inicio + ", a carga \u00e9 baixa. A prioridade \u00e9 a recarga, com retorno autom\u00e1tico se o caminho e a base estiverem dispon\u00edveis."
    if re.match(r"^por que ", texto) and re.search(r"\b(?:parou|bloqueou)\b", texto):
        return inicio + ", n\u00e3o h\u00e1 carga baixa. O estado atual n\u00e3o permite identificar a causa de uma parada anterior."
    if not estado["seguro"]:
        return inicio + ", a bateria est\u00e1 normal. A locomo\u00e7\u00e3o est\u00e1 bloqueada pelos sensores, ent\u00e3o sugiro conferir as leituras."
    return inicio + ", a carga est\u00e1 acima do limite baixo. Antes de pedir movimento, confira se o caminho est\u00e1 livre."


def raciocinar(mensagem, historico, estado=None):
    texto = normalizar(mensagem)
    cenario = _hipotese_operacional(texto)
    if cenario:
        return _analisar_hipotese(cenario, estado)
    if pedido_planejamento(mensagem):
        return planejar(mensagem, estado)
    anteriores = [normalizar(item["texto"]) for item in historico[-12:] if item["role"] == "user"]
    resposta = _matematica(texto, anteriores) or _comparar(texto)
    if resposta:
        return resposta
    if mensagem.rstrip().endswith("?"):
        resposta = _deduzir(texto, anteriores)
        if resposta:
            return resposta
    if refere_ao_robo(mensagem) and SITUACAO.search(texto) and pedido_reflexivo(mensagem) and not HIPOTESE.match(texto):
        return _analisar_robo(texto, estado)
    if re.search(r"\b(?:fatos?|hipoteses?|opinioes?)\b", texto) and re.search(r"\b(?:diferenca|diferencie|distinguir)\b", texto):
        return ("Fato \u00e9 algo verific\u00e1vel por evid\u00eancia; hip\u00f3tese \u00e9 uma explica\u00e7\u00e3o a testar; "
                "opini\u00e3o \u00e9 uma avalia\u00e7\u00e3o pessoal. Posso classificar um exemplo se voc\u00ea me contar qual \u00e9.")
    condicional = re.fullmatch(
        r"(?:se|suponha que) (.+?)[, ]+entao (.+?)(?:[.!?]\s+.*)?", texto
    )
    if condicional and "?" in mensagem:
        condicao, efeito = condicional.groups()
        return (f"Pela regra que voc\u00ea prop\u00f4s, se {condicao}, ent\u00e3o {efeito}. "
                "A conclus\u00e3o depende de a condi\u00e7\u00e3o acontecer.")
    return None
