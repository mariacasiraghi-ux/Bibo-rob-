import re
from conversa_natural import continuidade_local
from personalidade import PersonalidadeBibo
from inteligencia import InteligenciaBibo
from emocoes import expressao_da_resposta, perceber_sinal, reagir
from identidade import PERSONALIDADE_PADRAO, SAUDACOES, consulta_identidade
from raciocinio import pedido_planejamento, pedido_reflexivo, planejar, raciocinar, refere_ao_robo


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

    def responder(self, mensagem, historico=None, estilo="fofo", perfil=None, memoria_geral=None, fatos=None, estado=None,
                  tom_personalidade=PERSONALIDADE_PADRAO, origem_entrada="texto"):
        mensagem = mensagem.strip()

        if not mensagem:
            return {
                "texto": "Pode me dizer alguma coisa?",
                "expressao": "calmo", "origem": "personalidade_local"
            }

        contexto = self.historico if historico is None else historico

        # Consultar personalidade
        personalidade = self.personalidade
        if perfil is not None or historico is not None:
            memoria = MemoriaDaSessao({})
            personalidade = PersonalidadeBibo(memoria)
            for item in historico or []:
                if item.get("role") == "user":
                    personalidade.responder(item["texto"], somente_utilidades=True)
            memoria.dados.update(MemoriaDaSessao(perfil or {}).dados)
        texto = personalidade.normalizar(mensagem)
        nome = (perfil.get("apelido") or perfil.get("nome")) if perfil is not None else None
        identidade = consulta_identidade(mensagem)
        nome_declarado = re.fullmatch(r"(?:me chamo|meu nome (?:é|e))\s+(.{1,60})[.!?]?", mensagem, re.IGNORECASE)
        if identidade:
            resposta = personalidade.responder_identidade(
                identidade, tom_personalidade, memoria_geral or [], origem_entrada
            )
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
        elif texto in SAUDACOES:
            resposta = personalidade.saudar(tom_personalidade, nome, perguntar_nome=perfil is not None and not nome,
                                               historico=contexto)
        elif perfil and perfil.get("preferencias") and texto in (
            "quais sao minhas preferencias", "do que eu gosto"
        ):
            resposta = personalidade.resposta_local(
                f"Seu perfil tem estas preferências: {perfil['preferencias']}", "feliz"
            )
        else:
            resposta = personalidade.responder(mensagem, somente_utilidades=True)
            if perfil is not None and resposta and resposta["texto"].startswith(("Vou lembrar", "Prontinho! Esqueci")):
                resposta = personalidade.resposta_local("Entendi.", "feliz")
        if resposta is not None:
            resposta.setdefault("origem", "personalidade_local")
        else:
            raciocinio = raciocinar(mensagem, contexto, estado)
            if raciocinio is not None:
                resposta = {**personalidade.resposta_local(raciocinio, "calmo"), "origem": "raciocinio_local"}

        if resposta is None:
            continuidade = continuidade_local(mensagem, contexto, tom_personalidade)
            if continuidade:
                resposta = {**personalidade.resposta_local(continuidade, "calmo"), "origem": "personalidade_local"}

        sinal = perceber_sinal(mensagem, contexto)
        if resposta is None and sinal and (
            sinal == "risco" or ("?" not in mensagem and not pedido_reflexivo(mensagem))
        ):
            texto_reacao = reagir(sinal, tom_personalidade, contexto)
            resposta = {
                "texto": texto_reacao, "expressao": expressao_da_resposta(sinal, texto_reacao),
                "origem": "personalidade_local"
            }

        if resposta is None:
            try:
                resposta = self.inteligencia.responder(
                    mensagem,
                    historico=contexto,
                    tom=ESTILOS_CONVERSA[estilo],
                    memoria={"geral": memoria_geral or [], "perfil_ativo": perfil or {}},
                    fatos=fatos,
                    estado=estado if refere_ao_robo(mensagem) else None,
                    personalidade=tom_personalidade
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
                    "expressao": "calmo", "origem": "contingencia"
                }

        if resposta.get("origem") == "contingencia" and pedido_planejamento(mensagem):
            proposta = planejar(mensagem, estado, simplificar=True)
            if proposta:
                resposta = {**personalidade.resposta_local(proposta, "calmo"), "origem": "raciocinio_local"}

        if resposta.get("origem") == "contingencia" and pedido_reflexivo(mensagem):
            resposta["texto"] = (
                "Ainda não consegui concluir essa análise. Pode informar os dados, as opções "
                "ou o resultado que quer alcançar?"
            )

        if resposta.get("origem") == "contingencia" and texto in personalidade.respostas:
            local = personalidade.responder(mensagem)
            resposta["texto"] = local["texto"]
            resposta["expressao"] = local["expressao"]

        if resposta.get("origem") == "gemini":
            resposta["expressao"] = expressao_da_resposta(sinal, resposta["texto"])
        if sinal:
            resposta["sinal_emocional"] = sinal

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
            "texto": resposta["texto"],
            "origem": resposta.get("origem")
        })

        # Manter apenas as mensagens mais recentes
        self.historico = self.historico[
            -self.limite_historico:
        ]

        return resposta
