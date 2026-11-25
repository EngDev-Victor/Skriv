"""Detecção de fala local com o Silero VAD embutido no faster-whisper.

Usa o mesmo modelo já baixado pelo ``vad_filter`` do Whisper, então não
adiciona dependência nem envia áudio para a nuvem. Trechos sem voz são
descartados antes da transcrição, evitando texto fantasma vindo de ruído.
"""

from __future__ import annotations

import numpy as np

from .wav_utils import SAMPLE_RATE

_FALHA_VAD: str | None = None


def vad_disponivel() -> bool:
    """Indica se o Silero VAD local conseguiu carregar/rodar até agora."""
    return _FALHA_VAD is None


def pcm_para_float(pcm: bytes) -> np.ndarray:
    """Converte PCM int16 mono para float32 no intervalo [-1, 1]."""
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def trechos_de_fala(pcm: bytes, taxa_amostragem: int = SAMPLE_RATE) -> list[tuple[int, int]]:
    """Devolve pares (início, fim) em amostras que contêm fala.

    Se o modelo não puder ser carregado, devolve o áudio inteiro para não
    perder a gravação — o Whisper ainda faz a transcrição normalmente.
    """
    if not pcm:
        return []
    amostras = pcm_para_float(pcm)
    if amostras.size < taxa_amostragem // 4:  # menos de 0,25 s
        return [(0, amostras.size)]

    opcoes_kwargs = {
        "threshold": 0.55,
        "min_speech_duration_ms": 250,
        "min_silence_duration_ms": 700,
        "speech_pad_ms": 300,
    }
    try:
        from faster_whisper.vad import get_speech_timestamps

        marcadores = get_speech_timestamps(
            amostras, sampling_rate=taxa_amostragem, **opcoes_kwargs
        )
    except Exception as erro:
        global _FALHA_VAD
        _FALHA_VAD = str(erro)
        return [(0, amostras.size)]

    trechos = [
        (max(0, int(item["start"])), min(amostras.size, int(item["end"])))
        for item in marcadores
        if int(item["end"]) > int(item["start"])
    ]
    return trechos or [(0, amostras.size)]


def filtrar_fala(pcm: bytes, taxa_amostragem: int = SAMPLE_RATE) -> tuple[bytes, bool]:
    """Silencia o que não é fala e mantém os timestamps originais.

    Não concatenamos os trechos: isso deslocaria os segundos relatados pelo
    Whisper. Zerar as amostras sem voz preserva a linha do tempo da janela.
    """
    if not pcm:
        return b"", False
    trechos = trechos_de_fala(pcm, taxa_amostragem)
    if not trechos:
        return b"", False
    original = np.frombuffer(pcm, dtype=np.int16)
    filtrado = np.zeros_like(original)
    for inicio, fim in trechos:
        filtrado[inicio:fim] = original[inicio:fim]
    return filtrado.tobytes(), True
