"""Reprodução simples de WAV/PCM para o botão Rever.

Não há seek nem controle de velocidade nesta versão: o objetivo é permitir
ouvir a aula salva sem travar a interface. A reprodução usa sounddevice, a
mesma biblioteca da captura.
"""

from __future__ import annotations

import threading
from typing import Any

import numpy as np

from ..audio.wav_utils import SAMPLE_RATE


class AudioPlayer:
    def __init__(self) -> None:
        self._pcm = b""
        self._posicao = 0
        self._stream: Any = None
        self._pausado = False
        self._fim = False
        self._lock = threading.RLock()

    def carregar(self, pcm: bytes) -> None:
        self.parar()
        with self._lock:
            self._pcm = bytes(pcm)
            self._posicao = 0

    def reproduzir(self, pcm: bytes | None = None) -> None:
        if pcm is not None:
            self.carregar(pcm)
        with self._lock:
            if not self._pcm or self._stream is not None:
                return
            if self._posicao >= len(self._pcm):
                self._posicao = 0
            self._pausado = False
            self._fim = False
        try:
            import sounddevice as sd
        except ImportError as erro:  # pragma: no cover - dependência externa
            raise RuntimeError("sounddevice não está instalado.") from erro
        try:
            stream = sd.OutputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=1024,
                callback=self._callback,
            )
            stream.start()
        except Exception as erro:
            raise RuntimeError(f"Não foi possível reproduzir o áudio: {erro}") from erro
        with self._lock:
            self._stream = stream

    def pausar(self) -> None:
        with self._lock:
            self._pausado = True

    def retomar(self) -> None:
        with self._lock:
            self._pausado = False

    def alternar(self) -> None:
        if not self.em_reproducao:
            self.reproduzir()
        elif self._pausado:
            self.retomar()
        else:
            self.pausar()

    def parar(self) -> None:
        with self._lock:
            stream = self._stream
            self._stream = None
            self._posicao = 0
            self._pausado = False
            self._fim = True
        if stream is not None:
            try:
                stream.stop()
            finally:
                try:
                    stream.close()
                except Exception:
                    pass

    @property
    def em_reproducao(self) -> bool:
        with self._lock:
            return self._stream is not None and not self._fim

    @property
    def pausado(self) -> bool:
        with self._lock:
            return self._pausado

    @property
    def posicao_segundos(self) -> float:
        with self._lock:
            return self._posicao / (SAMPLE_RATE * 2)

    @property
    def duracao_segundos(self) -> float:
        with self._lock:
            return len(self._pcm) / (SAMPLE_RATE * 2)

    def _callback(self, saida: np.ndarray, frames: int, _tempo: Any, _status: Any) -> None:
        with self._lock:
            if self._pausado or self._fim or not self._pcm:
                saida[:] = 0
                return
            inicio = self._posicao
            bloco = self._pcm[inicio : inicio + frames * 2]
            if not bloco:
                saida[:] = 0
                self._fim = True
                return
            amostras = np.frombuffer(bloco, dtype=np.int16)
            if amostras.size < frames:
                saida[:] = 0
                saida[: amostras.size, 0] = amostras
            else:
                saida[:, 0] = amostras
            self._posicao = inicio + len(bloco)
