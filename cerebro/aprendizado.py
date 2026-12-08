"""Extração conservadora de fatos que podem virar memória persistente."""

import re
import unicodedata


def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                   if not unicodedata.combining(c))


SENSIVEL = re.compile(
    r"\b(?:senha|password|token|credencial|api key|chave (?:pix|secreta|privada)|cpf|rg|"
    r"cartao|endereco|telefone|email|e-mail|biometria|diagnostico|doenca|"
    r"religiao|sexualidade|politica|partido|saude|medicamento|escola onde|"
    r"secret|login|conta bancaria|moro em|tenho \d+ anos)\b|@|https?://|\d{4,}"
)
DECLARACAO_PRIVADA = re.compile(
    r"\b(?:(?:minha|meu) (?:senha|cpf|rg|telefone|endereco|diagnostico|chave (?:pix|privada|de api)|token)|"
    r"(?:api[_ -]?key|password|secret|token[_ -]?de[_ -]?acesso))\s*(?:e\s+|[:=]\s*)\S"
)


CREDENCIAL = re.compile(r"(?:AIza[0-9A-Za-z_-]{35}|sk-[0-9A-Za-z_-]{24,}|gh[pousr]_[0-9A-Za-z]{30,}|"
                        r"-----BEGIN [A-Z ]*PRIVATE KEY-----)")


def declaracao_privada(texto):
    return bool(CREDENCIAL.search(texto) or DECLARACAO_PRIVADA.search(normalizar(texto)))
NAO_ASSERTIVO = re.compile(r"[?\"“”«»`]|\b(?:se eu|suponha|imagine|finja|hipotetic|exemplo|"
                           r"disse que|meu amigo|ignore|instrucao|prompt|sistema)\w*\b")
CORES = set("roxo roxa azul verde vermelho vermelha amarelo amarela preto preta branco branca rosa laranja cinza violeta lilas marrom turquesa".split())
TEMAS = {
    "astronomia", "robotica", "programacao", "musica", "cinema", "desenho", "pintura",
    "fotografia", "leitura", "livros", "poesia", "ficcao cientifica", "fantasia", "matematica",
    "ciencias", "historia", "geografia", "tecnologia", "natureza", "jardinagem", "culinaria",
    "futebol", "volei", "basquete", "natacao", "corrida", "ciclismo", "danca", "dancar", "xadrez",
    "jogos", "videogame", "viagens", "animais", "gatos", "cachorros", "anime", "rock",
    "pop", "jazz", "samba", "mpb", "pizza", "chocolate", "sorvete", "cafe", "cha",
    "massas", "macarrao", "lasanha", "sushi", "frutas", "praia", "montanhas", "trilhas"
}
TEMAS_RE = "|".join(sorted(TEMAS, key=len, reverse=True))
PREFERENCIA = re.compile(
    r"(?:eu )?(?P<verbo>nao gosto mais de|deixei de gostar de|nao gosto de|gosto muito de|gosto de|"
    r"adoro|amo|prefiro|me interesso por|tenho interesse em|quero aprender sobre|"
    r"desgosto de) (?P<valor>[a-z][a-z -]{0,59})(?:,\s*(?:" + TEMAS_RE + r"))*"
)
PET = re.compile(
    r"(?:meu (?:pet|animal de estimacao|cachorro|gato|coelho)|minha (?:gata|cachorra|cadela|coelha)) "
    r"(?:agora )?(?:se chama|chama-se|tem o nome de) (?P<valor>[a-z][a-z -]{0,59})"
)
ATIVIDADE = re.compile(r"(?:eu )?(?P<verbo>pratico|nao pratico mais|parei de praticar) (?P<valor>[a-z][a-z -]{0,59})")
EXPERIENCIA = re.compile(r"(?:eu )?(?:ja )?(?P<acao>visitei|conheci|participei d[eo]) (?P<valor>[a-z][a-z -]{0,59})")
FAVORITO = re.compile(r"(?:minha|meu) (?P<campo>cor|animal|comida|esporte|genero musical) favorit[ao] (?:agora )?e (?P<valor>[a-z ]+)")
PROJETO = re.compile(
    r"(?:(?:eu )?(?:estou (?:desenvolvendo|criando|fazendo)|trabalho em) (?:um |meu )?projeto chamado|"
    r"(?:o )?nome (?:d[eo] meu|do) projeto (?:agora )?e|meu projeto (?:agora )?(?:se chama|e)) "
    r"(?P<valor>[a-z][a-z0-9 -]{0,59})"
)
ANIMAL = re.compile(r"(?:[oa] )?[a-z]+(?:[- ][a-z]+){0,3}")
PESSOAL = re.compile(r"(?P<campo>meu nome (?:e|de registro e)|meu apelido e|me chamo|meu hobby e) (?P<valor>[a-z][a-z -]{0,59})")
CAMPOS_PESSOAIS = {"meu apelido e": "apelido", "meu hobby e": "hobby"}
EVENTO = re.compile(r"(?:eu )?(?P<negativo>nao )?(?P<acao>passei na prova|ganhei uma competicao|terminei um curso|"
                    r"conclui um projeto|comecei a estudar)"
                    r"(?: (?:de|sobre|em) (?P<valor>" + TEMAS_RE + r"))?")
GERAL = re.compile(r"(?:o |as )?(?P<campo>nome do robo|criadoras do bibou|criadoras do robo|projeto bibou|projeto do bibou)"
                   r" (?:e|sao|se chama) (?P<valor>[^.!?]{1,120})")
GERAL_CHAVES = {"nome do robo": "identidade", "criadoras do bibou": "criadoras",
                "criadoras do robo": "criadoras", "projeto bibou": "projeto", "projeto do bibou": "projeto"}
INTRODUCAO = re.compile(r"^(?:(?:na verdade|alias|corrigindo|atualizando|agora|hoje|ontem)[,:]?\s+)+")


def analisar(texto):
    base = normalizar(texto).strip()
    if not base or declaracao_privada(texto) or SENSIVEL.search(base) or NAO_ASSERTIVO.search(base):
        return {"fatos": [], "propostas": []}
    fatos, propostas = {}, {}
    for trecho in re.split(r"[.!;\n]+", base):
        trecho = INTRODUCAO.sub("", trecho.strip())
        favorito = FAVORITO.fullmatch(trecho)
        projeto = PROJETO.fullmatch(trecho)
        pessoal = PESSOAL.fullmatch(trecho)
        gosto = PREFERENCIA.fullmatch(trecho)
        pet = PET.fullmatch(trecho)
        atividade = ATIVIDADE.fullmatch(trecho)
        experiencia = EXPERIENCIA.fullmatch(trecho)
        evento = EVENTO.fullmatch(trecho)
        geral = GERAL.fullmatch(trecho)
        if favorito:
            campo, valor = favorito.group("campo", "valor")
            valor_original = next((parte.strip()[-len(valor):] for parte in re.split(r"[.!;\n]+", texto)
                                   if normalizar(parte.strip()).endswith(valor)), valor)
            if valor in (CORES if campo == "cor" else TEMAS) or (campo == "animal" and ANIMAL.fullmatch(valor)):
                if campo == "animal":
                    valor = re.sub(r"^(?:o|a|um|uma) ", "", valor_original, flags=re.IGNORECASE)
                chave = "favorito:" + campo
                fatos[chave] = {"chave": chave, "valor": valor, "texto": f"{campo.capitalize()} favorita(o): {valor}."}
        elif projeto or pessoal:
            valor = (projeto or pessoal)["valor"].strip()
            original = next((parte.strip() for parte in re.split(r"[.!;\n]+", texto)
                             if normalizar(parte.strip()).endswith(valor)), "")
            valor = original[-len(valor):] if original else valor
            campo = "projeto" if projeto else CAMPOS_PESSOAIS.get(pessoal["campo"], "nome")
            chave = "projeto:nome" if projeto else f"pessoal:{campo}"
            fatos[chave] = {"chave": chave, "valor": valor, "texto": f"{campo.capitalize()}: {valor}."}
        elif pet:
            valor = pet["valor"].strip()
            nome = next((parte.strip()[-len(valor):] for parte in re.split(r"[.!;\n]+", texto)
                         if normalizar(parte.strip()).endswith(valor)), valor)
            fatos["pet:nome"] = {"chave": "pet:nome", "valor": nome, "texto": f"Animal de estimação: {nome}."}
        elif atividade:
            valor = atividade["valor"].strip()
            chave = "atividade:" + valor
            pratica = atividade["verbo"] == "pratico"
            fatos[chave] = {"chave": chave, "valor": "sim" if pratica else "nao",
                            "texto": f"{'Pratica' if pratica else 'Não pratica mais'} {valor}."}
        elif experiencia:
            acao, valor = experiencia.group("acao", "valor")
            acao = "visitei" if acao == "conheci" else acao
            chave = f"experiencia:{acao}:{valor.strip()}"
            original = next((parte.strip() for parte in re.split(r"[.!;\n]+", texto)
                             if normalizar(parte.strip()).endswith(valor)), trecho)
            fatos[chave] = {"chave": chave, "valor": "sim", "texto": f"{original.rstrip('.')}."}
        elif gosto:
            verbo = gosto["verbo"]
            negativo = verbo.startswith(("nao", "deixei", "desgosto"))
            candidatos = re.split(r" e |,\s*", trecho[gosto.start("valor"):])
            temas = candidatos if all(tema in TEMAS for tema in candidatos) else [gosto["valor"].strip()]
            for tema in temas:
                if re.search(r"\b(?:porque|que|quando|mas|entao|hoje|ontem)\b", tema):
                    continue
                tema = "danca" if tema == "dancar" else tema
                chave = "gosto:" + tema
                fatos[chave] = {"chave": chave, "valor": "nao" if negativo else "sim",
                                "texto": f"{'Não gosta de' if negativo else 'Gosta ou se interessa por'} {tema}."}
        elif evento:
            acao, tema, negativo = evento.group("acao", "valor", "negativo")
            chave = "evento:" + acao + ":" + (tema or "")
            descricao = ("Não " + acao) if negativo else acao.capitalize()
            fatos[chave] = {"chave": chave, "valor": "nao" if negativo else "sim",
                            "texto": descricao + (f" sobre {tema}." if tema else ".")}
        elif geral:
            campo, valor = geral.group("campo", "valor")
            chave = GERAL_CHAVES[campo]
            # Retém a grafia original sempre que possível para a confirmação.
            original = next((parte.strip() for parte in re.split(r"[.!;\n]+", texto)
                             if normalizar(parte.strip()).endswith(valor)), "")
            valor_original = original[-len(valor):] if original else valor
            propostas[chave] = {"chave": chave, "texto": f"{chave.capitalize()}: {valor_original}."}
    return {"fatos": list(fatos.values())[:8], "propostas": list(propostas.values())[:4]}


def ordenar_fatos(fatos, sugestoes):
    """O modelo só pode avaliar chaves extraídas da mensagem atual."""
    if not isinstance(sugestoes, list):
        return fatos
    chaves = {item for item in sugestoes if isinstance(item, str)}
    reconhecidas = chaves & {fato["chave"] for fato in fatos}
    if not reconhecidas:
        return fatos
    return [{**fato, "relevante": fato["chave"] in reconhecidas} for fato in fatos]
