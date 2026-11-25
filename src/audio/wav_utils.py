"""Leitura/escrita de PCM 16-bit mono a 16 kHz (formato esperado pelo Whisper)."""

from __future__ import annotations

import io
import wave
from pathlib import Path

SAMPLE_RATE = 16000
CANAIS = 1
LARGURA_AMOSTRA = 2  # bytes (int16)


def pcm_para_wav_bytes(pcm: bytes, taxa_amostragem: int = SAMPLE_RATE) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(CANAIS)
        arquivo.setsampwidth(LARGURA_AMOSTRA)
        arquivo.setframerate(taxa_amostragem)
        arquivo.writeframes(pcm)
    return buffer.getvalue()


def escrever_wav(caminho: str | Path, pcm: bytes, taxa_amostragem: int = SAMPLE_RATE) -> Path:
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(pcm_para_wav_bytes(pcm, taxa_amostragem))
    return destino


def ler_pcm_wav(caminho: str | Path) -> bytes:
    return ler_pcm_wav_bytes(Path(caminho).read_bytes())


def ler_pcm_wav_bytes(dados: bytes) -> bytes:
    """Lê PCM de WAV em memória (evita precisar de arquivo descriptografado)."""
    with wave.open(io.BytesIO(dados), "rb") as arquivo:
        if arquivo.getnchannels() != CANAIS or arquivo.getsampwidth() != LARGURA_AMOSTRA:
            raise ValueError("O arquivo WAV deve ser mono e de 16 bits.")
        return arquivo.readframes(arquivo.getnframes())
