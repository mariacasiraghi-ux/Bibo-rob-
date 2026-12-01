import re
from personalidade import PersonalidadeBibo
from inteligencia import InteligenciaBibo


ESTILOS_CONVERSA = {
    "fofo": "Use um tom acolhedor.",
    "animado": "Use um tom animado e espontâneo.",
    "objetivo": "Responda de forma breve e direta.",
    "calmo": "Use um tom calmo e gentil."
}

class MemoriaDaSessao:
    def __init__(self, perfil):
        self.dados = {campo: perfil[campo] for campo in ("nome", "cor") if perfil.get(campo)}

    def lembrar(self, chave):
        return self.dados.get(chave)

    def aprender(self, chave, valor):
        self.dados[chave] = valor

    def esquecer(self, chave):
        return self.dados.pop(chave, None) is not None


class ConversaBibo:
    def __init__(self):
        self.personalidade = PersonalidadeBibo()
        self.inteligencia = InteligenciaBibo()

        # Historico temporario da conversa
        self.historico = []
        self.limite_historico = 12

    def responder(self, mensagem, historico=None, estilo="fofo", perfil=None, memoria_geral=None, fatos=None):
        mensagem = mensagem.strip()

        if not mensagem:
            return {
                "texto": "Pode me dizer alguma coisa?",
                "expressao": "calmo"
            }

        # Consultar personalidade
        personalidade = self.personalidade
        if perfil is not None:
            memoria = MemoriaDaSessao({})
            personalidade = PersonalidadeBibo(memoria)
            for item in historico or []:
                if item.get("role") == "user":
                    personalidade.responder(item["texto"])
            memoria.dados.update(MemoriaDaSessao(perfil).dados)
        texto = personalidade.normalizar(mensagem)
        nome = (perfil.get("apelido") or perfil.get("nome")) if perfil is not None else None
        prefixo_geral = None
        if texto in ("quem criou voce", "quem sao suas criadoras", "quem criou o bibou", "quem criou voce bibou"):
            prefixo_geral = "criadoras:"
        elif texto in ("quem e voce", "qual e a sua identidade", "quem e o bibou"):
            prefixo_geral = "identidade:"
        elif texto in ("como e sua personalidade", "qual e a sua personalidade"):
            prefixo_geral = "personalidade:"
        elif texto in ("o que e o projeto bibou", "me fale sobre o projeto"):
            prefixo_geral = "projeto:"
        lembranca = next((item for item in memoria_geral or [] if
                          prefixo_geral and item.lower().startswith(prefixo_geral)), None)
        nome_declarado = re.fullmatch(r"(?:me chamo|meu nome (?:é|e))\s+(.{1,60})[.!?]?", mensagem, re.IGNORECASE)
        if lembranca:
            resposta = personalidade.resposta_local(lembranca, "feliz")
        elif perfil is not None and re.fullmatch(
            r"(?:qual (?:e )?(?:a )?|voce (?:sabe|lembra) (?:da )?)?minha cor (?:preferida|favorita)", texto
        ):
            cor = perfil.get("cor") or personalidade.memoria.lembrar("cor")
            resposta = personalidade.resposta_local(
                f"Sua cor favorita é {cor}." if cor else "Ainda não há uma cor favorita salva neste perfil."
            )
        elif perfil is not None and nome_declarado:
            declarado = nome_declarado[1].strip(" .!?")
            resposta = personalidade.resposta_local(f"Prazer, {declarado}!", "feliz")
            if not nome and declarado:
                resposta["nome_informado"] = declarado
        elif perfil is not None and texto in ("oi", "ola", "oi bibou", "ola bibou"):
            resposta = personalidade.resposta_local(
                f"Olá, {nome}! Que bom conversar com você!" if nome
                else "Olá! Como você gostaria que eu chamasse você?", "feliz"
            )
        elif perfil and perfil.get("preferencias") and texto in (
            "quais sao minhas preferencias", "do que eu gosto"
        ):
            resposta = personalidade.resposta_local(
                f"Seu perfil tem estas preferências: {perfil['preferencias']}", "feliz"
            )
        else:
            resposta = personalidade.responder(mensagem)
            if perfil is not None and resposta["texto"].startswith(("Vou lembrar", "Prontinho! Esqueci")):
                resposta = personalidade.resposta_local("Entendi.", "feliz")
        resposta.setdefault("origem", "personalidade_local")

        # Quando necessario, consultar o Gemini
        if resposta["texto"].startswith(
            "Ainda estou aprendendo a conversar!"
        ):
            try:
                resposta = self.inteligencia.responder(
                    mensagem,
                    historico=self.historico if historico is None else historico,
                    tom=ESTILOS_CONVERSA[estilo],
                    memoria={"geral": memoria_geral or [], "perfil_ativo": perfil or {}},
                    fatos=fatos
                )
            except Exception as erro:
                print(
                    "[BIBOU] Erro na conversa:",
                    type(erro).__name__
                )

                resposta = {
                    "texto": (
                        "Minha inteligencia esta "
                        "temporariamente indisponivel."
                    ),
                    "expressao": "calmo"
                }

        if historico is not None:
            return resposta

        # Guardar a mensagem do usuario
        self.historico.append({
            "role": "user",
            "texto": mensagem
        })

        # Guardar a resposta do BIBOU
        self.historico.append({
            "role": "model",
            "texto": resposta["texto"]
        })

        # Manter apenas as mensagens mais recentes
        self.historico = self.historico[
            -self.limite_historico:
        ]

        return resposta
