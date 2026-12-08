"""Síntese opcional com um modelo Piper instalado pelo responsável local."""

from functools import lru_cache
from importlib.util import find_spec
from io import BytesIO
import json
import os
from pathlib import Path
from threading import Lock
import re
import unicodedata

from .emojis import limpar_expressao_gerada
import wave


_sintese = Lock()
_ESTILOS = {
    "A": {"noise_scale": 0.72, "noise_w_scale": 0.85},
    "B": {"noise_scale": 0.55, "noise_w_scale": 0.70},
    "C": {"noise_scale": 0.65, "noise_w_scale": 0.80},
}


def modelo_configurado():
    definido = os.getenv("BIBOU_PIPER_MODELO", "").strip()
    if not definido:
        return None
    modelo = Path(definido)
    if not modelo.is_absolute() or modelo.suffix.lower() != ".onnx" or not modelo.is_file():
        return None
    return modelo if modelo.with_suffix(".onnx.json").is_file() else None


@lru_cache(maxsize=1)
def _carregar(modelo):
    from piper_tts import PiperVoice, SynthesisConfig

    with modelo.with_suffix(".onnx.json").open(encoding="utf-8") as arquivo:
        configuracao = json.load(arquivo)
    idioma = configuracao.get("language", {}).get("code", "")
    if idioma.lower().replace("-", "_") != "pt_br":
        raise ValueError("Configure um modelo Piper pt-BR.")
    return PiperVoice.load(str(modelo)), SynthesisConfig


def diagnostico_piper():
    if find_spec("piper_tts") is None or find_spec("onnxruntime") is None:
        return "dependencia_ausente"
    modelo = modelo_configurado()
    if modelo is None:
        return "modelo_ausente" if os.getenv("BIBOU_PIPER_MODELO", "").strip() else "sem_configuracao"
    try:
        for arquivo in (modelo, modelo.with_suffix(".onnx.json")):
            with arquivo.open("rb") as entrada:
                if not entrada.read(1):
                    return "modelo_invalido"
    except OSError:
        return "modelo_inacessivel"
    return "arquivos_disponiveis"


def texto_para_piper(texto):
    texto, _ = limpar_expressao_gerada(texto)
    texto = unicodedata.normalize("NFC", texto)
    texto = re.sub(r"\bBIBOU\b", "Bibo", texto, flags=re.IGNORECASE)
    texto = " ".join(texto.split())
    return texto + "." if texto and texto[-1].isalnum() else texto


def sintetizar(modelo, texto, estilo, velocidade, volume):
    """Retorna WAV em memória ou None enquanto outra síntese estiver ativa."""
    if not _sintese.acquire(blocking=False):
        return None
    try:
        voz, configuracao = _carregar(modelo)
        parametros = configuracao(length_scale=1 / velocidade, volume=volume, **_ESTILOS.get(estilo, {}))
        with BytesIO() as saida:
            with wave.open(saida, "wb") as wav:
                voz.synthesize_wav(texto_para_piper(texto), wav, syn_config=parametros)
            return saida.getvalue()
    finally:
        _sintese.release()
