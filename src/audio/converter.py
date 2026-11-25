"""Conversão de áudio via FFmpeg (preparação para importação de arquivos)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .wav_utils import SAMPLE_RATE


def ffmpeg_disponivel() -> bool:
    return shutil.which("ffmpeg") is not None


def converter_para_wav(entrada: str | Path, saida: str | Path) -> Path:
    """Converte qualquer áudio para WAV mono/16 kHz compatível com o Whisper."""
    if not ffmpeg_disponivel():
        raise RuntimeError("FFmpeg não encontrado no PATH. Veja o README para instalação.")
    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    comando = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(entrada),
        "-ac", "1",
        "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le",
        str(destino),
    ]
    resultado = subprocess.run(comando, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(f"Falha ao converter áudio: {resultado.stderr.strip()}")
    return destino
