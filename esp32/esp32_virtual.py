import math
import threading
import time

from esp32.movimentos import MovimentosBibo
from esp32.estacao_virtual import EstacaoVirtual
from esp32.sensores_virtuais import SensoresVirtuais


class ESP32Virtual:
    WATCHDOG_TIMEOUT_SECONDS = 1.5
    TEMPO_ATE_BASE = 3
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
        self._condition = threading.Condition()
        self._estado = "DISPONIVEL"
        self.expressao = "normal"
        self.sensores = SensoresVirtuais()
        self.estacao = EstacaoVirtual()
        self.recarga = "fora"
        self._prazo_recarga = None
        self.movimentos = MovimentosBibo()
        self._prazo_movimento = None
        self.gesto = None
        self._passos_gesto = []
        self._prazo_gesto = None

        # Uma única thread por instância; ela permanece adormecida sem movimento.
        self._watchdog = threading.Thread(
            target=self._executar_watchdog,
            name="ESP32VirtualWatchdog",
            daemon=True
        )
        self._watchdog.start()

    @property
    def estado(self):
        with self._condition:
            return self._estado

    def consultar_estado(self):
        with self._condition:
            return {
                "estado": self._estado,
                "expressao": self.expressao,
                "gesto": self.gesto,
                "recarga": self.recarga,
                "leituras": self.sensores.ler_todos(),
                "articulacoes": {
                    nome: getattr(self.movimentos, nome) for nome in (
                        "cabeca_horizontal", "cabeca_vertical", "braco_esquerdo", "braco_direito"
                    )
                },
                "roda_esquerda": self.movimentos.roda_esquerda,
                "roda_direita": self.movimentos.roda_direita
            }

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

    def _avancar_recarga(self, agora):
        chegando = self.recarga == "procurando"
        if chegando:
            self.estacao.distancia_cm = 0
            if not self.estacao.conectar()["sucesso"]:
                self.recarga = "fora"
                self._estado = "BASE_INDISPONIVEL"
                self._prazo_recarga = None
                return
        else:
            self.sensores.bateria = min(100, self.sensores.bateria + 1)

        self.sensores.carregando = self.sensores.bateria < 100
        self.recarga = "carregando" if self.sensores.carregando else "completa"
        self._estado = "CARREGANDO" if self.sensores.carregando else "CARGA_COMPLETA"
        if chegando or not self.sensores.carregando:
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

    def _executar_watchdog(self):
        with self._condition:
            while True:
                prazos = [
                    p for p in (self._prazo_movimento, self._prazo_gesto, self._prazo_recarga)
                    if p is not None
                ]
                if not prazos:
                    self._condition.wait()
                    continue

                agora = time.monotonic()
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
                    self._avancar_recarga(agora)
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
            print("\n[ESP32] Comando recebido!")
            erro = {"dispositivo": "BIBO", "status": "erro", "estado": self._estado}
            if self.recarga != "fora" and (
                (sistema == "motores" and acao != "parar")
                or sistema in ("gestos", "bracos", "corpo")
            ):
                return {**erro, "mensagem": "Saia da base antes de movimentar o BIBOU."}

            if sistema == "motores":
                if acao == "parar":
                    self._interromper_gesto()
                    self._parar_rodas()
                    if self.recarga == "fora":
                        self._estado = "DISPONIVEL"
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

            elif sistema == "rosto" and acao in self.EXPRESSOES:
                self.expressao = acao
                print(f"[ROSTO] Expressão: {acao}")

            elif sistema == "audio":
                print("[ÁUDIO] BIBO:", comando.get("texto", ""))

            elif sistema == "energia" and acao == "retornar_base":
                if self.recarga != "fora":
                    return {**erro, "mensagem": "Já existe uma recarga em andamento ou concluída."}
                if not self.estacao.localizar()["encontrada"]:
                    return {**erro, "mensagem": "Base virtual indisponível."}
                self._interromper_gesto()
                self._parar_rodas()
                self._estado = "PROCURANDO_BASE"
                self.expressao = "curioso"
                self.recarga = "procurando"
                self._prazo_recarga = time.monotonic() + self.TEMPO_ATE_BASE
                self._condition.notify_all()

            elif sistema == "energia" and acao == "sair_base":
                if self.recarga == "fora":
                    return {**erro, "mensagem": "O BIBOU já está fora da base."}
                self.estacao.desconectar()
                self.estacao.distancia_cm = 150
                self.sensores.carregando = False
                self.recarga = "fora"
                self._prazo_recarga = None
                self._estado = "DISPONIVEL"
                self.expressao = "neutro"
                self._condition.notify_all()

            else:
                print("[ERRO] Comando desconhecido")
                return erro

            return {
                "dispositivo": "BIBO",
                "status": "simulado",
                "estado": self._estado
            }
