"""Seleção local de contexto recente e de lembranças autorizadas."""

import re
import unicodedata
from datetime import date

from .conversa_natural import EXPLICAR_PIADA, PEDIDO_PIADA, marco_programacao


MUDANCA = re.compile(r"^(?:mudando de assunto|vamos falar de outra coisa|(?:agora )?quero falar de outra coisa|outro assunto|sobre outro assunto)\b")
RETOMADA = re.compile(
    r"^(?:sim|claro|quero|pode ser|isso|e (?:isso|ainda|tambem|depois)|alem disso|depois disso|"
    r"o (?:melhor|pior) (?:foi|e) que|foi ai que|por isso|foi descobrir que|como assim|"
    r"ainda (?:me sinto|estou)|continuo me sentindo|"
    r"(?:pode )?(?:explicar|detalhar) (?:isso|essa ideia|esse ponto))\b"
)
CONSULTA = re.compile(r"^(?:o que (?:voce )?(?:lembra|sabe)|(?:voce )?(?:lembra|consulte|recupere)|qual (?:e )?(?:o |a )?[^?]*\bsalv[oa])\b")
CONSULTA_EXPLICITA = re.compile(r"^(?:o que (?:voce )?lembra|(?:voce )?(?:se )?(?:lembra|consulte|recupere)|"
                               r"qual (?:e )?(?:o |a )?[^?]*\bsalv[oa])\b")
CONSULTA_RECENTE = re.compile(
    r"^(?:o que eu (?:disse|falei|mencionei) (?:agora|por ultimo|ha pouco)|"
    r"qual (?:foi|era) (?:o|nosso) (?:ultimo )?assunto)[?!.]*$"
)
CONSULTA_ULTIMA_PERGUNTA = re.compile(
    r"^(?:(?:(?:voce )?lembra|(?:pode |poderia )?(?:me )?(?:dizer|diga|lembrar|relembre|repita)) )?"
    r"(?:o que (?:eu )?(?:acabei de perguntar|perguntei(?: (?:agora|antes|por ultimo|ha pouco|na ultima mensagem))?)|"
    r"(?:sobre o que (?:eu )?perguntei(?: por ultimo)?|qual foi a ultima coisa que (?:eu )?perguntei)|"
    r"qual (?:foi|era) (?:a minha |minha |a )?(?:ultima pergunta(?: que (?:eu )?fiz)?|pergunta anterior)|"
    r"(?:a minha |minha |a )?(?:ultima pergunta|pergunta anterior))[?!. ]*$"
)
CONSULTA_ULTIMA_MENSAGEM = re.compile(
    r"^(?:o que (?:eu )?acabei de (?:dizer|falar|escrever|mandar|enviar)|"
    r"qual (?:foi|era) (?:a minha |minha |a )?(?:ultima mensagem|mensagem anterior)|o que eu (?:disse|falei))[?!. ]*$"
)
INICIO_INTERROGATIVO = re.compile(
    r"^(?:qual|quais|quanto|quantos|quanta|quantas|onde|quem|por que|o que|"
    r"(?:pode|poderia) me (?:dizer|informar))\b|"
    r"^(?:como|quando) (?:e|esta|vai|voce|posso|podemos|funciona|chega|comeca|termina)\b"
)
PERGUNTA_RECENTE = re.compile(
    r"^(?:qual|quais|como|onde|quando|quanto|quantos|quanta|quantas|o que|quem|"
    r"(?:voce )?lembra|(?:me )?(?:diga|relembre))\b.*"
    r"\b(?:acabei de (?:mencionar|dizer|falar|citar|contar|informar)|"
    r"(?:que |eu )(?:mencionei|disse|falei|citei|contei|informei)|"
    r"(?:que )?eu te (?:disse|falei|contei)|na (?:minha |ultima )?(?:mensagem|frase) anterior)\b"
)
NOME_RECENTE = re.compile(
    r"\b(?:chamad[oa]|batizad[oa]|de nome|(?:se )?chama)\s+"
    r"(?P<nome>[^.!?;,:\n]+?)(?=\s+(?:e (?:ele|ela|vai|vou|pretendo|tem|sera)|"
    r"que (?:vai|vou|tem|sera)|para (?:o|a|os|as))\b|[.!?;,:\n]|$)", re.IGNORECASE
)
ASSUNTO_RECENTE = re.compile(r"^(?:sobre o que (?:estavamos|a gente estava) (?:conversando|falando)|"
                             r"de que (?:estavamos|a gente estava) falando)(?: antes (?:da|de uma) piada)?[?!. ]*$")
PROJETO_RECENTE = re.compile(
    r"(?:(?:voce )?(?:sabe|lembra) )?(?:sobre qual projeto (?:eu )?estou falando|"
    r"qual (?:era|e) (?:o |aquele )?projeto(?: (?:de que falamos|que (?:eu )?mencionei))?)[?!. ]*$"
)
REFERENCIA_GENERICA = re.compile(r"(?:o que (?:e|significa) isso|(?:pode )?explicar isso|e aquele projeto)[?!. ]*$")
NUMEROS_ESCRITOS = (
    "zero um uma dois duas tres quatro cinco seis sete oito nove dez onze doze treze catorze quatorze "
    "quinze dezesseis dezessete dezoito dezenove vinte trinta quarenta cinquenta sessenta setenta oitenta noventa cem"
).split()
CONSULTA_APRENDIZADO = re.compile(r"^o que (?:voce )?aprendeu sobre mim[?!. ]*$")
COMUNS = set("""
a ao aos as ate com como da das de dela dele do dos e em entre era essa esse esta este eu foi
isso ja la mais me meu minha minhas muito na nas nao no nos nossa nosso o os onde ou para pela
pelo pode porque por qual quais quando que quero quem sabe se sem ser seu sua sobre tem tendo uma
uns voce voces agora ainda tambem projeto falar assunto bibou lembro lembra lembre memoria
memorize salvo salva guardado guardada sobre diga registro registros informacao informacoes
""".split())


def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c))


def normalizar_mensagem(texto):
    return re.sub(r"^(?:bibou|bibo)[, !:]+", "", normalizar(texto).strip())


TERMOS_EQUIVALENTES = {
    "projetos": "projeto", "desenvolvendo": "projeto", "desenvolvo": "projeto",
    "pet": "estimacao", "pets": "estimacao", "passatempo": "hobby",
    "dancar": "danca", "interesses": "interesse", "interessa": "interesse",
    "praticar": "pratico", "pratico": "pratico", "pratica": "pratico", "atividade": "pratico", "atividades": "pratico",
    "visita": "visitei", "visitou": "visitei", "conheci": "visitei",
}
PERGUNTA_PESSOAL = re.compile(
    r"\b(?:meu|minha|meus|minhas|eu|sobre mim|(?:ja )?(?:visitei|pratico|aprendi|fiz|conheci))\b"
)
AMBIENTE = re.compile(r"\b(?:sala|quarto|cozinha|corredor|ambiente|laboratorio|lugar)\b")
CONDICAO_AMBIENTE = re.compile(
    r"\b(?:temperatura|gelad[oa]|fri[oa]|quente|abafad[oa]|como (?:esta|estava|ficou))\b"
)


def termos(texto):
    return {TERMOS_EQUIVALENTES.get(palavra, palavra)
            for palavra in re.findall(r"\b[a-z0-9]{3,}\b", normalizar(texto))
            if palavra not in COMUNS or palavra == "projeto"}


def referencia_ambiente(mensagem, historico):
    texto = normalizar_mensagem(mensagem)
    lugar = AMBIENTE.search(texto)
    if lugar and re.fullmatch(
        rf"(?:[oa] )?{lugar[0]} (?:esta|ta|estava|ficou) (?:muito )?(?:gelad[oa]|fri[oa]|quente|abafad[oa])[.! ]*",
        texto,
    ):
        return "Entendi como você descreveu o ambiente. Posso retomar isso nesta conversa."
    estado = lugar and re.search(rf"\b(?:como|adivinha como) (?:[ao] )?{lugar[0]} (?:esta|estava|ficou)\b", texto)
    if not (lugar and (estado or CONDICAO_AMBIENTE.search(texto))
            and ("?" in mensagem or estado or re.search(r"\b(?:adivinha|como esta|qual a temperatura)\b", texto))):
        return None
    for item in reversed(historico_desde_mudanca(historico)):
        anterior = normalizar_mensagem(item["texto"])
        if (item["role"] == "user" and "?" not in item["texto"]
            and lugar[0] in termos(anterior)
            and re.search(r"\b(?:gelad[oa]|fri[oa]|quente|abafad[oa])\b", anterior)
            and not re.search(r"\b(?:se|imagine|suponha)\b", anterior)):
            return (f"Antes você contou: “{item['texto'][:240]}” "
                    "Para saber como está agora, preciso que você me conte.")
    return "Posso tentar adivinhar! A condição atual desse ambiente eu só sei se você me contar."



def historico_desde_mudanca(historico):
    recentes = (historico or [])[-12:]
    for indice in range(len(recentes) - 1, -1, -1):
        item = recentes[indice]
        if item["role"] == "user" and MUDANCA.match(normalizar_mensagem(item["texto"])):
            return recentes[indice:]
    return recentes


def historico_do_assunto(mensagem, historico):
    texto = normalizar_mensagem(mensagem)
    if MUDANCA.match(texto):
        return []
    recentes = historico_desde_mudanca(historico)
    if (RETOMADA.match(texto) or PERGUNTA_RECENTE.match(texto)
        or CONSULTA_ULTIMA_PERGUNTA.fullmatch(texto) or CONSULTA_ULTIMA_MENSAGEM.fullmatch(texto)):
        return recentes[-2:]
    comuns = termos(mensagem)
    selecionados = []
    resposta = None
    for item in reversed(recentes):
        if item["role"] == "model":
            resposta = item
        elif comuns & termos(item["texto"] + (" " + resposta["texto"] if resposta else "")):
            if resposta:
                selecionados.append(resposta)
            selecionados.append(item)
            resposta = None
        else:
            resposta = None
    return list(reversed(selecionados))[-6:]


def lembrancas_relevantes(mensagem, registros, hoje=None):
    hoje = hoje or date.today()
    consulta = termos(mensagem)
    resumo = CONSULTA_APRENDIZADO.fullmatch(normalizar_mensagem(mensagem))
    vistos = set()
    pontuados = []
    for registro in sorted(registros, key=lambda item: (item["atualizado_em"], item.get("ordem", 0)), reverse=True):
        dados = registro["dados"]
        texto = dados["texto"]
        chave = dados.get("chave")
        chave = normalizar(chave).strip() if isinstance(chave, str) and chave.strip() else normalizar(texto).strip()
        if chave in vistos:
            continue
        vistos.add(chave)
        if dados.get("estado", "ativo") != "ativo":
            continue
        if "valido_ate" in dados:
            try:
                if date.fromisoformat(dados["valido_ate"]) < hoje:
                    continue
            except (TypeError, ValueError):
                continue
        assuntos = dados.get("assuntos")
        tags = termos(" ".join(tag for tag in assuntos if isinstance(tag, str))) if isinstance(assuntos, list) else set()
        pontos = len(consulta & (termos(texto) | termos(chave))) + 2 * len(consulta & tags)
        if pontos or (resumo and dados.get("origem") == "aprendizado_confirmado"):
            pontuados.append((pontos, texto[:500]))
    return [texto for _, texto in sorted(pontuados, key=lambda item: item[0], reverse=True)[:4]]


def consulta_memoria(mensagem):
    texto = normalizar_mensagem(mensagem)
    return bool(CONSULTA.match(texto) or CONSULTA_APRENDIZADO.fullmatch(texto)
                or (PERGUNTA_PESSOAL.search(texto) and ("?" in mensagem or INICIO_INTERROGATIVO.match(texto))))


def consulta_memoria_explicita(mensagem):
    return bool(CONSULTA_EXPLICITA.match(normalizar_mensagem(mensagem)) or CONSULTA_APRENDIZADO.fullmatch(normalizar_mensagem(mensagem)))


def consulta_recente(mensagem, historico, *, referencias=True):
    texto = normalizar_mensagem(mensagem)
    pergunta_especifica = referencias and PERGUNTA_RECENTE.match(texto)
    ultima_pergunta = referencias and CONSULTA_ULTIMA_PERGUNTA.fullmatch(texto)
    ultima_mensagem = referencias and CONSULTA_ULTIMA_MENSAGEM.fullmatch(texto)
    assunto = referencias and ASSUNTO_RECENTE.fullmatch(texto)
    projeto = referencias and PROJETO_RECENTE.fullmatch(texto)
    referencia = referencias and REFERENCIA_GENERICA.fullmatch(texto)
    if not (projeto or referencia or assunto or pergunta_especifica or ultima_pergunta or ultima_mensagem or CONSULTA_RECENTE.fullmatch(texto)):
        return None
    mensagens = (item["texto"] for item in reversed(historico_desde_mudanca(historico)) if item["role"] == "user")
    if ultima_pergunta:
        anterior = next((item for item in mensagens
                         if item.rstrip().endswith("?") or (
                             not item.rstrip().endswith((".", "!")) and INICIO_INTERROGATIVO.match(normalizar_mensagem(item))
                         )), None)
        if anterior is None:
            return "Ainda não encontrei uma pergunta anterior nesta conversa."
        return f"Sua última pergunta foi: “{anterior[:500]}”"
    if projeto or (referencia and "projeto" in texto):
        for anterior in mensagens:
            if marco_programacao(anterior):
                return "Você falou da programação do BIBOU. É o projeto que aparece nessa conversa."
            normalizado = normalizar_mensagem(anterior)
            if re.search(r"\bprojeto\b", normalizado) and not anterior.rstrip().endswith("?"):
                nomes = list(NOME_RECENTE.finditer(anterior))
                if len(nomes) == 1:
                    return f"Você mencionou o projeto {nomes[0]['nome'].strip()[:100]}."
                if not INICIO_INTERROGATIVO.match(normalizado):
                    return f"Você mencionou este projeto na conversa: “{anterior[:500]}”"
        return "Não encontrei um projeto identificado nesta conversa. Qual projeto você tem em mente?"
    if assunto:
        if "antes da piada" in texto or "antes de uma piada" in texto:
            mensagens = list(mensagens)
            indice = next((i for i, item in enumerate(mensagens)
                           if PEDIDO_PIADA.fullmatch(normalizar_mensagem(item).strip(" .!?"))), None)
            mensagens = mensagens[indice + 1:] if indice is not None else []
            marco = next((item for item in mensagens if marco_programacao(item)), None)
            if marco:
                return f"Antes da piada, estávamos falando da programação do BIBOU. Você disse: “{marco[:500]}”"
        anterior = next((item for item in mensagens if termos(item)
                         and not CONSULTA_ULTIMA_PERGUNTA.fullmatch(normalizar_mensagem(item))
                         and not CONSULTA_ULTIMA_MENSAGEM.fullmatch(normalizar_mensagem(item))
                         and not EXPLICAR_PIADA.fullmatch(normalizar_mensagem(item).strip(" .!?"))), None)
        return (f"O assunto mais recente veio desta mensagem: “{anterior[:500]}”"
                if anterior else "Ainda não encontrei um assunto anterior nesta conversa.")
    mensagens = list(mensagens)
    anterior = mensagens[0] if mensagens else None
    if anterior is None:
        return "Ainda não tenho mensagens anteriores nesta conversa."
    if referencia:
        return f"Se você está se referindo à mensagem anterior, você disse: “{anterior[:500]}”"
    if ultima_mensagem:
        return f"Sua última mensagem foi: “{anterior[:500]}”"
    quantidade = re.match(r"^(?:quanto|quantos|quanta|quantas) (\w+)", texto) if pergunta_especifica else None
    if quantidade:
        objeto = quantidade[1]
        numeros = "|".join(NUMEROS_ESCRITOS)
        padrao = re.compile(rf"\b((?:\d+|(?:{numeros})(?: e (?:{numeros}))?)\s+{re.escape(objeto)})\b")
        for mensagem_anterior in mensagens:
            if mensagem_anterior.rstrip().endswith("?") or not re.search(rf"\b{re.escape(objeto)}\b", normalizar(mensagem_anterior)):
                continue
            achados = list(padrao.finditer(normalizar(mensagem_anterior)))
            if len(achados) == 1:
                inicio, fim = achados[0].span(1)
                return f"Você mencionou {mensagem_anterior[inicio:fim]}."
            break
        return "Não consegui confirmar essa quantidade. Pode dizer a qual informação você se refere?"
    if pergunta_especifica and re.search(r"\bnome\b|\bcomo (?:se )?chama\b", texto):
        objeto = re.search(r"\bnome (?:do|da|dos|das) (\w+)", texto)
        if objeto:
            anterior = next((item for item in mensagens if not item.rstrip().endswith("?")
                             and objeto[1] in re.findall(r"\b\w+\b", normalizar(item))), None)
        nomes = list(NOME_RECENTE.finditer(anterior)) if anterior else []
        if len(nomes) == 1:
            nome = nomes[0]["nome"].strip(' "“”\'‘’')
            if nome and len(nome) <= 100 and not re.search(r"\b(?:chamad[oa]|batizad[oa])\b", nome, re.IGNORECASE):
                return f"Você mencionou o nome {nome}."
        if anterior is None:
            return "Não consegui confirmar esse nome. Pode dizer a qual informação você se refere?"
    return f"Nesta conversa, você disse: “{anterior[:500]}”"


def metadados_validos(dados):
    chave = dados.get("chave")
    if "chave" in dados and (not isinstance(chave, str) or not chave.strip() or len(chave) > 100):
        return False
    assuntos = dados.get("assuntos", [])
    if (not isinstance(assuntos, list) or len(assuntos) > 10
        or any(not isinstance(item, str) or len(item) > 80 for item in assuntos)):
        return False
    if dados.get("estado", "ativo") not in ("ativo", "arquivado"):
        return False
    if "valido_ate" in dados:
        try:
            data = date.fromisoformat(dados["valido_ate"])
        except (TypeError, ValueError):
            return False
        return data.isoformat() == dados["valido_ate"]
    return True
