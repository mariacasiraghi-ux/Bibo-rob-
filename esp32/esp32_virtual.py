import logging
import math
import threading
import time

from cerebro.analise_sensores import AnaliseSensores
from cerebro.monitor_bateria import MonitorBateria
from esp32.movimentos import MovimentosBibo
from esp32.estacao_virtual import EstacaoVirtual
from esp32.sensores_virtuais import SensoresVirtuais


class ESP32Virtual:
    WATCHDOG_TIMEOUT_SECONDS = 1.5
    TEMPO_ATE_BASE = 3
    TEMPO_ENCAIXE = 0.35
    INTERVALO_EXPRESSAO_CONVERSA = 1.0
    INTERVALO_MONITOR = 0.25
    TEMPO_PASSO_CARGA = 0.7
    DURACAO_POSE = 0.3
    MOVIMENTOS_VALIDOS = frozenset(MovimentosBibo.DIRECOES)
    GESTOS = {
        "acenar": [(90, 90, 90, 45), (90, 90, 90, 120), (90, 90, 90, 45)],
        "dancar": [(60, 90, 45, 135), (120, 90, 135, 45)] * 3,
        "bracos": [(90, 90, 45, 135), (90, 90, 135, 45)],
        "cabeca": [(60, 90, 90, 90), (120, 90, 90, 90)],
        "cumprimentar": [(90, 115, 90, 45), (90, 90, 90, 120)]
    }
    EXPRESSOES = frozenset({
        "normal", "neutro", "feliz", "triste", "bravo", "assustado",
        "curioso", "sono", "sonolento", "surpreso", "calmo", "carinho", "animado"
    })

    def __init__(self, timeout_watchdog=WATCHDOG_TIMEOUT_SECONDS):
        if not isinstance(timeout_watchdog, (int, float)) or not math.isfinite(timeout_watchdog) or timeout_watchdog <= 0:
            raise ValueError("O timeout do watchdog deve ser um numero positivo")

        self.timeout_watchdog = float(timeout_watchdog)
        self.estado_lock = threading.RLock()
        self._condition = threading.Condition(self.estado_lock)
        self._estado = "DISPONIVEL"
        self.expressao = "normal"
        self._prazo_expressao = None
        self._expressao_pendente = None
        self._ultima_expressao_conversa = float("-inf")
        self.direcao = "centro"
        self.piscada_id = 0
        self.sensores = SensoresVirtuais()
        self.estacao = EstacaoVirtual()
        self.recarga = "fora"
        self.monitor_bateria = MonitorBateria()
        self.analisador = AnaliseSensores()
        self.falha_recarga = None
        self._retorno_solicitado = False
        self.ciclo_movimento = 0
        self._encerrado = False
        self._prazo_recarga = None
        self.movimentos = MovimentosBibo()
        self._prazo_movimento = None
        self.gesto = None
        self._passos_gesto = []
        self._prazo_gesto = None

        # Uma thread arbitra seguranca, gestos e recarga no mesmo estado virtual.
        self._watchdog = threading.Thread(
            target=self._executar_watchdog,
            name="ESP32VirtualWatchdog",
            daemon=True
        )
        self._watchdog.start()

    @property
    def watchdog_ativo(self):
        return self._watchdog.is_alive()

    def fechar(self):
        with self._condition:
            self._encerrado = True
            self._condition.notify_all()
        self._watchdog.join()

    @property
    def estado(self):
        with self._condition:
            return self._estado

    def consultar_estado(self):
        with self._condition:
            return {
                "estado": self._estado,
                "expressao": self.expressao,
                "direcao": self.direcao,
                "piscada_id": self.piscada_id,
                "gesto": self.gesto,
                "recarga": self.recarga,
                "falha_recarga": self.falha_recarga,
                "energia": (
                    {"estado": "CARGA_COMPLETA", "acao": "sair_base"} if self.recarga == "completa"
                    else self.monitor_bateria.verificar(**self.sensores.ler_bateria())
                ),
                "leituras": self.sensores.ler_todos(),
                "articulacoes": {
                    nome: getattr(self.movimentos, nome) for nome in (
                        "cabeca_horizontal", "cabeca_vertical", "braco_esquerdo", "braco_direito"
                    )
                },
                "roda_esquerda": self.movimentos.roda_esquerda,
                "roda_direita": self.movimentos.roda_direita
            }

    def aguardar_acao(self, comando, cancelada):
        sistema = comando["sistema"]
        if sistema not in ("motores", "gestos"):
            return not cancelada()
        with self._condition:
            prazo = self._prazo_gesto if sistema == "gestos" else self._prazo_movimento
            if prazo is None:
                return not cancelada()
            if sistema == "gestos":
                prazo += len(self._passos_gesto) * self.DURACAO_POSE
            terminou = self._condition.wait_for(
                lambda: cancelada() or (
                    self.gesto is None if sistema == "gestos" else self._prazo_movimento is None
                ),
                timeout=max(0, prazo - time.monotonic()) + 0.5
            )
            return terminou and not cancelada()

    def _aplicar_pose(self, horizontal, vertical, esquerdo, direito):
        self.movimentos.mover_cabeca(horizontal, vertical)
        self.movimentos.mover_braco("esquerdo", esquerdo)
        self.movimentos.mover_braco("direito", direito)

    def _avancar_gesto(self, agora):
        if self._passos_gesto:
            self._aplicar_pose(*self._passos_gesto.pop(0))
            self._prazo_gesto = agora + self.DURACAO_POSE
        else:
            self._interromper_gesto()

    def _interromper_gesto(self):
        if self.gesto is not None:
            self._aplicar_pose(90, 90, 90, 90)
            self.gesto = None
            self._passos_gesto.clear()
            self._prazo_gesto = None
            if self._estado == "GESTICULANDO":
                self._estado = "DISPONIVEL"

    def _parar_rodas(self):
        self.movimentos.mover_rodas("parar")
        self.sensores.velocidade = 0
        self._prazo_movimento = None

    def _limpar_expressao_pendente(self):
        self._prazo_expressao = None
        self._expressao_pendente = None

    def _atualizar_expressao_conversa(self, expressao, agora):
        if self.recarga != "fora" or self._estado == "BATERIA_CRITICA":
            self._limpar_expressao_pendente()
            return
        if expressao == self.expressao:
            self._limpar_expressao_pendente()
            return
        prazo = self._ultima_expressao_conversa + self.INTERVALO_EXPRESSAO_CONVERSA
        if agora >= prazo:
            self.expressao = expressao
            self._ultima_expressao_conversa = agora
            self._limpar_expressao_pendente()
        else:
            self._expressao_pendente = expressao
            self._prazo_expressao = prazo
        self._condition.notify_all()

    def _encerrar_recarga(self, falha=None):
        self._limpar_expressao_pendente()
        self.estacao.desconectar()
        self.estacao.distancia_cm = 150
        self.sensores.carregando = False
        self.recarga = "fora"
        self._prazo_recarga = None
        self.falha_recarga = falha
        self._estado = "FALHA_RECARGA" if falha else "DISPONIVEL"
        self.expressao = "triste" if falha else "neutro"

    def _caminho_seguro(self):
        return self.analisador.analisar(self.sensores.ler_todos())["seguro_para_mover"]

    def _iniciar_recarga(self, agora):
        self._limpar_expressao_pendente()
        self._retorno_solicitado = True
        self.ciclo_movimento += 1
        self._interromper_gesto()
        self._parar_rodas()
        if not self.estacao.disponivel or not self._caminho_seguro():
            motivo = "Base virtual indisponivel." if not self.estacao.disponivel else "Caminho para a base bloqueado."
            self._encerrar_recarga(motivo)
            return motivo
        self.falha_recarga = None
        self._estado = "PROCURANDO_BASE"
        self.expressao = "curioso"
        self.recarga = "procurando"
        self._prazo_recarga = agora + self.TEMPO_ATE_BASE
        self._condition.notify_all()
        return None

    def _monitorar_energia(self, agora):
        if self.recarga in ("procurando", "encaixando") and not self._caminho_seguro():
            self._encerrar_recarga("Caminho para a base bloqueado.")
        elif self.recarga != "fora" and not self.estacao.disponivel:
            self._encerrar_recarga("Base virtual indisponivel.")
        if self.recarga != "fora":
            return
        energia = self.monitor_bateria.verificar(**self.sensores.ler_bateria())["estado"]
        if energia == "CRITICO":
            if self._estado != "BATERIA_CRITICA" and not self.falha_recarga:
                self.ciclo_movimento += 1
            self._interromper_gesto()
            if self._prazo_movimento is not None:
                self._parar_rodas()
            if not self.falha_recarga:
                self._estado = "BATERIA_CRITICA"
        elif energia == "BAIXO" and not self._retorno_solicitado:
            self._iniciar_recarga(agora)
        elif energia == "NORMAL":
            self._retorno_solicitado = False
            if self._estado == "BATERIA_CRITICA":
                self._estado = "DISPONIVEL"

    def _avancar_recarga(self, agora):
        if self.recarga == "procurando":
            self.estacao.distancia_cm = 0
            self.recarga = "encaixando"
            self._estado = "ENCAIXANDO_BASE"
            self._prazo_recarga = agora + self.TEMPO_ENCAIXE
            return
        encaixando = self.recarga == "encaixando"
        if encaixando:
            if not self.estacao.conectar()["sucesso"]:
                self._encerrar_recarga("Nao foi possivel encaixar na base virtual.")
                return
        else:
            self.sensores.bateria = min(100, self.sensores.bateria + 1)

        self.sensores.carregando = self.sensores.bateria < 100
        self.recarga = "carregando" if self.sensores.carregando else "completa"
        self._estado = "CARREGANDO" if self.sensores.carregando else "CARGA_COMPLETA"
        if encaixando or not self.sensores.carregando:
            self.expressao = "sonolento" if self.sensores.carregando else "feliz"
        self._prazo_recarga = agora + self.TEMPO_PASSO_CARGA if self.sensores.carregando else None

    def ajustar_sensores(self, dados):
        with self._condition:
            if "bateria" in dados and self.recarga == "fora":
                self.sensores.bateria = dados["bateria"]
            if "inclinacao" in dados:
                self.sensores.inclinacao = dados["inclinacao"]
            if "distancias" in dados:
                self.sensores.distancias = dados["distancias"].copy()
            self._monitorar_energia(time.monotonic())
            self._condition.notify_all()

    def _executar_watchdog(self):
        with self._condition:
            while not self._encerrado:
                agora = time.monotonic()
                self._monitorar_energia(agora)
                prazos = [agora + self.INTERVALO_MONITOR]
                prazos.extend(p for p in (
                    self._prazo_movimento, self._prazo_gesto, self._prazo_recarga, self._prazo_expressao
                ) if p is not None)
                restante = min(prazos) - agora
                if restante > 0:
                    self._condition.wait(timeout=restante)
                    continue

                # O prazo expirou: parar e limpar o prazo impede reinício automático.
                if self._prazo_movimento is not None and self._prazo_movimento <= agora:
                    self._parar_rodas()
                    self._estado = "DISPONIVEL"
                    print("[ESP32 VIRTUAL] Watchdog expirou; rodas paradas.")
                if self._prazo_gesto is not None and self._prazo_gesto <= agora:
                    self._avancar_gesto(agora)
                if self._prazo_recarga is not None and self._prazo_recarga <= agora:
                    try:
                        self._avancar_recarga(agora)
                    except Exception:
                        self._encerrar_recarga("Falha no ciclo da base virtual.")
                if self._prazo_expressao is not None and self._prazo_expressao <= agora:
                    self._atualizar_expressao_conversa(self._expressao_pendente, agora)
                self._condition.notify_all()

    def receber(self, mensagem):
        if not isinstance(mensagem, dict):
            return {"dispositivo": "BIBO", "status": "erro", "estado": self.estado}

        comando = mensagem.get("comando", {})
        if not isinstance(comando, dict):
            return {"dispositivo": "BIBO", "status": "erro", "estado": self.estado}

        sistema = comando.get("sistema")
        acao = comando.get("acao")

        with self._condition:
            logging.getLogger(__name__).debug("Comando recebido pelo ESP32 virtual.")
            erro = {"dispositivo": "BIBO", "status": "erro", "estado": self._estado}
            if (self.recarga != "fora" or self.sensores.bateria <= self.monitor_bateria.limite_critico) and (
                (sistema == "motores" and acao != "parar")
                or sistema in ("gestos", "bracos", "corpo")
            ):
                return {**erro, "mensagem": (
                    "Saia da base antes de movimentar o BIBOU." if self.recarga != "fora"
                    else "Bateria critica. Recarregue o BIBOU antes de movimentar."
                )}

            if sistema == "motores":
                if acao == "parar":
                    self._interromper_gesto()
                    self._parar_rodas()
                    if self.recarga in ("procurando", "encaixando"):
                        self._encerrar_recarga()
                    if self.recarga == "fora" and self._estado != "BATERIA_CRITICA":
                        self._estado = "FALHA_RECARGA" if self.falha_recarga else "DISPONIVEL"
                    self._monitorar_energia(time.monotonic())
                    self._condition.notify_all()
                elif acao in self.MOVIMENTOS_VALIDOS:
                    self._interromper_gesto()
                    parametros = comando.get("parametros") or {}
                    self.movimentos.mover_rodas(acao, parametros.get("velocidade"))
                    self.sensores.velocidade = max(
                        abs(self.movimentos.roda_esquerda), abs(self.movimentos.roda_direita)
                    )
                    self._estado = "MOVIMENTANDO"
                    # Cada comando válido renova o prazo de segurança.
                    self._prazo_movimento = time.monotonic() + self.timeout_watchdog
                    self._condition.notify_all()
                else:
                    return erro

            elif sistema in ("gestos", "bracos", "corpo") and acao in self.GESTOS:
                self._parar_rodas()
                self.gesto = acao
                self._estado = "GESTICULANDO"
                self._passos_gesto = list(self.GESTOS[acao])
                self._avancar_gesto(time.monotonic())
                self._condition.notify_all()

            elif sistema == "rosto" and (acao in self.EXPRESSOES or acao == "atualizar"):
                parametros = comando.get("parametros") or {}
                if acao != "atualizar":
                    if parametros.get("origem") == "conversa":
                        self._atualizar_expressao_conversa(acao, time.monotonic())
                    else:
                        self._limpar_expressao_pendente()
                        self._ultima_expressao_conversa = float("-inf")
                        self.expressao = acao
                if "direcao" in parametros:
                    self.direcao = parametros["direcao"]
                if parametros.get("piscar"):
                    self.piscada_id += 1

            elif sistema == "audio":
                print("[ÁUDIO] BIBO:", comando.get("texto", ""))

            elif sistema == "energia" and acao == "retornar_base":
                if self.recarga != "fora":
                    return {**erro, "mensagem": "Já existe uma recarga em andamento ou concluída."}
                falha = self._iniciar_recarga(time.monotonic())
                if falha:
                    return {**erro, "estado": self._estado, "mensagem": falha}

            elif sistema == "energia" and acao == "sair_base":
                if self.recarga == "fora":
                    return {**erro, "mensagem": "O BIBOU ja esta fora da base."}
                self._encerrar_recarga()
                self._monitorar_energia(time.monotonic())
                self._condition.notify_all()

            else:
                print("[ERRO] Comando desconhecido")
                return erro

            return {
                "dispositivo": "BIBO",
                "status": "simulado",
                "estado": self._estado
            }
