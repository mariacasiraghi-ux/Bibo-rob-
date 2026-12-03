from seguranca_movimentos import SegurancaMovimentos
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from esp32.esp32_virtual import ESP32Virtual
from comunicacao_esp32 import ComunicacaoESP32


class ControladorBibo:
    def __init__(self):
        self.esp32 = ESP32Virtual()
        self.comunicacao = ComunicacaoESP32()
        self.seguranca = SegurancaMovimentos(self.esp32.sensores)

    @property
    def estado(self):
        # Estado derivado do simulador para refletir também o watchdog.
        return self.esp32.estado

    def enviar_comando(self, comando):
        with self.esp32.estado_lock:
            try:
                return self._executar_comando(comando)
            except Exception as erro:
                print("[ESP32 VIRTUAL] Falha no comando:", type(erro).__name__)
                return {"sucesso": False, "mensagem": "Comando nao confirmado pelo simulador.", "falha": True}

    def _executar_comando(self, comando):
        if not isinstance(comando, dict):
            return {"sucesso": False, "mensagem": "Comando invalido"}

        if self.comunicacao.modo != "virtual":
            return {
                "sucesso": False,
                "mensagem": "O controle esta limitado ao ESP32 virtual"
            }

        verificacao = self.seguranca.verificar(comando)

        if not verificacao["permitido"]:
            print("\n[BIBO] Movimento bloqueado!")
            print("[SEGURANCA]", verificacao["motivo"])

            for alerta in verificacao.get("alertas", []):
                print("[ALERTA]", alerta)

            return {
                "sucesso": False,
                "mensagem": verificacao.get("motivo", "Comando bloqueado")
            }

        confirmacao = self.comunicacao.enviar(comando)
        if not confirmacao["sucesso"]:
            return {"sucesso": False, "mensagem": confirmacao["mensagem"], "falha": True}

        mensagem = confirmacao["dados"]
        resposta = self.esp32.receber(mensagem)
        if resposta.get("status") != "simulado":
            return {
                "sucesso": False,
                "mensagem": resposta.get("mensagem", "Comando recusado pelo simulador")
            }
        estado_atual = self.esp32.consultar_estado()

        if comando.get("acao") == "parar":
            confirmado = (
                estado_atual["gesto"] is None
                and estado_atual["roda_esquerda"] == 0
                and estado_atual["roda_direita"] == 0
            )
            return {
                "sucesso": confirmado,
                "mensagem": (
                    "Parada confirmada pelo ESP32 virtual"
                    if confirmado else "O simulador nao confirmou a parada"
                ),
                "estado": estado_atual["estado"],
                "rodas": {
                    "esquerda": estado_atual["roda_esquerda"],
                    "direita": estado_atual["roda_direita"]
                }
            }

        return {"sucesso": True, "estado": estado_atual["estado"]}
