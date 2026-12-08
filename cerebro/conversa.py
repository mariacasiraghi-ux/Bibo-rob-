import re
from conversa_natural import continuidade_local, expressao_social, texto_contingencia
from personalidade import PersonalidadeBibo
from inteligencia import InteligenciaBibo
from emocoes import expressao_da_resposta, perceber_sinal, reagir
from identidade import PERSONALIDADE_PADRAO, consulta_identidade, saudacao_simples
from raciocinio import pedido_planejamento, pedido_reflexivo, planejar, raciocinar, refere_ao_robo
from cerebro.emojis import limpar_expressao_gerada
from cerebro.contexto_memoria import consulta_memoria_explicita, consulta_recente, referencia_ambiente, termos
from cerebro.ia_offline import responder_local_generativo
from cerebro.consultas_perfil import consulta_campo, responder_campo, responder_gosto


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
                  tom_personalidade=PERSONALIDADE_PADRAO, origem_entrada="texto", navegador_offline=False,
                  contexto_local=False, contexto_assunto=None, lembrancas=None, consulta_lembrancas=False, preferencias_online=None):
        mensagem = mensagem.strip()

        if not mensagem:
            return {
                "texto": "Pode me dizer alguma coisa?",
                "expressao": "calmo", "origem": "personalidade_local"
            }

        conversa_legada = historico is None and perfil is None
        contexto = self.historico if conversa_legada else (historico or [])
        assunto = contexto if contexto_assunto is None else contexto_assunto

        # Consultar personalidade
        personalidade = self.personalidade
        if perfil is not None or historico is not None:
            memoria = MemoriaDaSessao({})
            personalidade = PersonalidadeBibo(memoria)
            for item in assunto:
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
        elif ambiente := referencia_ambiente(mensagem, contexto):
            resposta = {**personalidade.resposta_local(ambiente, "curioso"), "origem": "memoria_local"}
        elif campo := consulta_campo(mensagem):
            resposta = personalidade.resposta_local(responder_campo(campo, perfil, personalidade.memoria))
        elif gosto := responder_gosto(mensagem, perfil):
            resposta = personalidade.resposta_local(gosto, "feliz")
        elif perfil is not None and nome_declarado:
            declarado = nome_declarado[1].strip(" .!?")
            resposta = personalidade.resposta_local(f"Prazer, {declarado}!", "feliz")
            if not nome and declarado:
                resposta["nome_informado"] = declarado
        elif saudacao_simples(mensagem):
            resposta = personalidade.saudar(tom_personalidade, nome, perguntar_nome=perfil is not None and not nome,
                                               historico=contexto, informal=bool(re.match(r"oi{2,}\b", texto)))
        else:
            resposta = personalidade.responder(mensagem, somente_utilidades=True)
            if perfil is not None and resposta and resposta["texto"].startswith(("Vou lembrar", "Prontinho! Esqueci")):
                resposta = personalidade.resposta_local("Entendi.", "feliz")
        if resposta is not None:
            resposta.setdefault("origem", "personalidade_local")
        else:
            raciocinio = raciocinar(mensagem, assunto, estado)
            if raciocinio is not None:
                resposta = {**personalidade.resposta_local(raciocinio, "calmo"), "origem": "raciocinio_local"}

        if resposta is None:
            continuidade = continuidade_local(mensagem, assunto, tom_personalidade, perceber_sinal, contexto=contexto)
            if continuidade:
                resposta = {**personalidade.resposta_local(continuidade, expressao_social(mensagem)),
                            "origem": "personalidade_local"}

        sinal = perceber_sinal(mensagem, assunto)
        if resposta is None and sinal and (
            sinal == "risco" or ("?" not in mensagem and not pedido_reflexivo(mensagem))
        ):
            texto_reacao = reagir(sinal, tom_personalidade, contexto)
            resposta = {
                "texto": texto_reacao, "expressao": expressao_da_resposta(sinal, texto_reacao),
                "origem": "personalidade_local"
            }

        if resposta is None and (recente := consulta_recente(mensagem, contexto, referencias=contexto_local)):
            resposta = {**personalidade.resposta_local(recente, "calmo"), "origem": "memoria_local"}

        if resposta is None and lembrancas and consulta_lembrancas:
            resposta = self._resposta_memoria(lembrancas)

        if resposta is None and contexto_local and consulta_memoria_explicita(mensagem):
            assunto_consultado = termos(mensagem)
            citado = next((item["texto"] for item in reversed(assunto)
                           if item["role"] == "user" and "?" not in item["texto"]
                           and assunto_consultado & termos(item["texto"])), None)
            if citado:
                resposta = {**personalidade.resposta_local(f"Você mencionou nesta conversa: “{citado[:300]}”", "calmo"),
                            "origem": "memoria_local"}

        if resposta is None and contexto_local and consulta_memoria_explicita(mensagem):
            resposta = {"texto": "Não encontrei uma informação salva sobre esse assunto.",
                        "expressao": "calmo", "origem": "memoria_ausente"}

        if resposta is None and (conhecimento := self.inteligencia.responder_conhecimento_local(mensagem)):
            resposta = conhecimento

        if resposta is None:
            if navegador_offline:
                resposta = {"origem": "contingencia", "expressao": "calmo", "motivo_ia": "navegador_offline"}
            else:
                resposta = self._responder_online(
                    mensagem, [] if contexto_local else assunto, estilo,
                    preferencias_online if contexto_local else perfil, [] if contexto_local else memoria_geral,
                    fatos, estado, tom_personalidade
                )

        if resposta.get("origem") == "contingencia":
            resposta["texto"] = texto_contingencia(mensagem, resposta.get("motivo_ia"))
            if lembrancas and not pedido_reflexivo(mensagem):
                resposta = self._resposta_memoria(lembrancas)

        if resposta.get("origem") == "contingencia" and pedido_planejamento(mensagem):
            proposta = planejar(mensagem, estado, simplificar=True)
            if proposta:
                resposta = {**personalidade.resposta_local(proposta, "calmo"), "origem": "raciocinio_local"}

        if resposta.get("origem") == "contingencia" and not refere_ao_robo(mensagem):
            local = responder_local_generativo(mensagem, contexto, tom_personalidade)
            if local:
                if resposta.get("motivo_ia"):
                    local["motivo_ia"] = resposta["motivo_ia"]
                resposta = local

        if (resposta.get("origem") == "contingencia" and pedido_reflexivo(mensagem)
            and not texto.startswith("por que ")):
            resposta["texto"] = (
                "Ainda não consegui concluir essa análise. Pode informar os dados, as opções "
                "ou o resultado que quer alcançar?"
            )

        if resposta.get("origem") == "contingencia" and texto in personalidade.respostas:
            local = personalidade.responder(mensagem)
            resposta["texto"] = local["texto"]
            resposta["expressao"] = local["expressao"]

        if resposta.get("origem") == "ia_offline":
            texto_gerado, expressao = limpar_expressao_gerada(resposta["texto"])
            resposta["texto"] = texto_gerado or texto_contingencia(mensagem, "sem_resposta")
            resposta["expressao"] = expressao or expressao_da_resposta(sinal, resposta["texto"])
        if resposta.get("origem") == "gemini" and not resposta.pop("expressao_marcada", False):
            resposta["expressao"] = expressao_da_resposta(sinal, resposta["texto"])
        if sinal:
            resposta["sinal_emocional"] = sinal

        if conversa_legada:
            self.historico.extend([
                {"role": "user", "texto": mensagem},
                {"role": "model", "texto": resposta["texto"], "origem": resposta.get("origem")}
            ])
            self.historico = self.historico[-self.limite_historico:]
        return resposta

    @staticmethod
    def _resposta_memoria(lembrancas):
        return {"texto": "Encontrei na memória local:\n" + "\n".join(f"• {item}" for item in lembrancas),
                "expressao": "calmo", "origem": "memoria_local"}

    def _responder_online(self, mensagem, contexto, estilo, perfil, memoria_geral, fatos, estado, tom_personalidade):
        try:
            return self.inteligencia.responder(
                mensagem,
                historico=contexto,
                tom=ESTILOS_CONVERSA[estilo],
                memoria={"geral": memoria_geral or [], "perfil_ativo": perfil or {}},
                fatos=fatos,
                estado=estado if refere_ao_robo(mensagem) else None,
                personalidade=tom_personalidade
            )
        except Exception as erro:
            print("[BIBOU] Erro na conversa:", type(erro).__name__)
            return {"expressao": "calmo", "origem": "contingencia"}
