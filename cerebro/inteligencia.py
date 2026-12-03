
import os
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

        self.respostas_simuladas = {
            "por que o ceu e azul": (
                "O céu parece azul porque a luz do Sol "
                "se espalha na atmosfera!"
            ),
            "o que e inteligencia artificial": (
                "Inteligência artificial é uma tecnologia "
                "que permite aos computadores reconhecer "
                "padrões e responder perguntas!"
            ),
            "o que e um robo": (
                "Um robô é uma máquina programada para "
                "realizar tarefas!"
            ),
            "por que a lua brilha": (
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

    def responder_simulacao(self, pergunta):
        pergunta_normalizada = self.normalizar(pergunta)

        if pergunta_normalizada in self.respostas_simuladas:
            return {
                "texto": self.respostas_simuladas[
                    pergunta_normalizada
                ],
                "expressao": "feliz", "origem": "local"
            }

        return {
            "texto": (
                "Ainda estou no modo de simulação! "
                "Quando minha IA online estiver conectada, "
                "poderei responder perguntas novas."
            ),
            "expressao": "normal", "origem": "local"
        }
