
import os
import re
import sys
import unicodedata

# Localizar a pasta principal
PASTA_PRINCIPAL = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PASTA_PRINCIPAL not in sys.path:
    sys.path.insert(0, PASTA_PRINCIPAL)

from config import MODO_IA, MAX_CARACTERES_PERGUNTA
from identidade import NOME, PERSONALIDADE_PADRAO

if __package__:
    from .ia_gemini import IAGeminiBibo
else:
    from ia_gemini import IAGeminiBibo


class InteligenciaBibo:
    def __init__(self):
        self.nome = NOME
        self.modo = MODO_IA
        self.ia_gemini = None

        if self.modo == "gemini":
            self.ia_gemini = IAGeminiBibo()

        self.conhecimento_local = {
            r"(?:por que|porque|como|o que faz) (?:o )?ceu (?:e|ser|parecer|parece|fica|ficar|tem (?:a )?cor) azul": (
                "A atmosfera espalha a luz azul do Sol mais do que a luz vermelha. "
                "Por isso, durante o dia, vemos luz azul vindo de várias direções do céu."
            ),
            r"(?:o que e|o que significa|como funciona|defina) (?:a )?inteligencia artificial": (
                "Inteligência artificial é uma tecnologia "
                "que permite aos computadores reconhecer "
                "padrões e responder perguntas!"
            ),
            r"(?:o que e|o que significa|defina) (?:um )?robo": (
                "Um robô é uma máquina programada para "
                "realizar tarefas!"
            ),
            r"(?:por que|porque|como) (?:a )?lua (?:brilha|fica iluminada|parece brilhar)": (
                "A Lua não produz luz própria! "
                "Ela reflete a luz do Sol."
            )
        }

    def normalizar(self, texto):
        texto = texto.lower().strip("!?., ")
        texto = unicodedata.normalize("NFD", texto)

        texto = "".join(
            letra for letra in texto
            if unicodedata.category(letra) != "Mn"
        )

        return " ".join(texto.split())

    def responder(self, pergunta, historico=None, tom="", memoria=None, fatos=None, estado=None, personalidade=PERSONALIDADE_PADRAO):
        pergunta = pergunta.strip()

        if not pergunta:
            return {
                "texto": "Pode me fazer uma pergunta?",
                "expressao": "normal", "origem": "local"
            }

        if len(pergunta) > MAX_CARACTERES_PERGUNTA:
            return {
                "texto": "Sua pergunta ficou muito longa!",
                "expressao": "normal", "origem": "local"
            }

        if self.modo == "simulacao":
            return self.responder_simulacao(pergunta)

        if self.modo == "gemini":
            return self.ia_gemini.responder(
                pergunta,
                historico=historico,
                tom=tom,
                memoria=memoria,
                fatos=fatos,
                estado=estado,
                personalidade=personalidade
            )

        return {
            "texto": "Meu modo de inteligência não foi reconhecido.",
            "expressao": "normal", "origem": "local"
        }

    def responder_conhecimento_local(self, pergunta):
        texto = self.normalizar(pergunta)
        texto = re.sub(r"^(?:oi[, ]+)?(?:bibou|bibo)[,!: ]+", "", texto)
        texto = re.sub(r"^(?:(?:voce )?(?:pode|poderia|consegue) )?(?:me )?(?:explicar|dizer|explique|diga) ", "", texto)
        texto = re.sub(r",? por favor$", "", texto)
        for padrao, resposta in self.conhecimento_local.items():
            if re.fullmatch(padrao, texto):
                return {"texto": resposta, "expressao": "feliz", "origem": "local"}
        return None

    def responder_simulacao(self, pergunta):
        if resposta := self.responder_conhecimento_local(pergunta):
            return resposta

        return {
            "texto": (
                "Ainda estou no modo de simulação! "
                "Quando minha IA online estiver conectada, "
                "poderei responder perguntas novas."
            ),
            "expressao": "normal", "origem": "local"
        }
