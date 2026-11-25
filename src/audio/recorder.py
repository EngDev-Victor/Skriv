"""Gravação de microfone com pausa/retomada e acesso a janelas de áudio."""

from __future__ import annotations

import bisect
import threading
from typing import Any

import numpy as np

from .wav_utils import SAMPLE_RATE, escrever_wav, ler_pcm_wav


class AudioRecorder:
    """Captura PCM int16 mono a 16 kHz usando sounddevice (PortAudio).

    Os frames ficam em memória para a transcrição em tempo real e também podem
    ser gravados em disco a qualquer momento (AutoSave/parcial).
    """

    def __init__(
        self,
        dispositivo: int | None = None,
        taxa_amostragem: int = SAMPLE_RATE,
        bloco: int = 1024,
    ) -> None:
        self.taxa_amostragem = taxa_amostragem
        self.bloco = bloco
        self.dispositivo = dispositivo
        self._stream: Any = None
        self._frames: list[bytes] = []
        self._offsets: list[float] = []
        self._duracao = 0.0
        self._nivel = 0.0
        self._gravando = False
        self._pausado = False
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ ciclo
    def iniciar(self, pcm_inicial: bytes = b"") -> None:
        try:
            import sounddevice as sd
        except ImportError as erro:  # pragma: no cover - dependência externa
            raise RuntimeError(
                "sounddevice não está instalado. Execute: pip install sounddevice"
            ) from erro

        with self._lock:
            self._frames = []
            self._offsets = []
            self._duracao = 0.0
            self._nivel = 0.0
            self._pausado = False
            if pcm_inicial:
                self._frames.append(pcm_inicial)
                self._offsets.append(0.0)
                self._duracao = len(pcm_inicial) / (self.taxa_amostragem * 2)
            stream = None
            try:
                stream = sd.InputStream(
                    samplerate=self.taxa_amostragem,
                    channels=1,
                    dtype="int16",
                    blocksize=self.bloco,
                    device=self.dispositivo,
                    callback=self._callback,
                )
                stream.start()
            except Exception as erro:
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                # PortAudioError e erros de permissão do Windows viram mensagem amigável.
                raise RuntimeError(
                    f"Não foi possível acessar o microfone. Verifique o dispositivo e a "
                    f"permissão de microfone do Windows. Detalhe: {erro}"
                ) from erro
            self._stream = stream
            self._gravando = True

    def pausar(self) -> None:
        with self._lock:
            if self._gravando:
                self._pausado = True

    def retomar(self) -> None:
        with self._lock:
            if self._gravando:
                self._pausado = False

    def parar(self) -> bytes:
        with self._lock:
            self._gravando = False
            self._pausado = False
            stream = self._stream
            self._stream = None
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
        return self.obter_pcm()

    # --------------------------------------------------------------- callback
    def _callback(self, indata: np.ndarray, frames: int, tempo: Any, status: Any) -> None:
        try:
            with self._lock:
                if not self._gravando or self._pausado:
                    return
                pcm = bytes(np.ascontiguousarray(indata, dtype=np.int16))
                self._frames.append(pcm)
                self._offsets.append(self._duracao)
                self._duracao += frames / float(self.taxa_amostragem)
                amostras = np.frombuffer(pcm, dtype=np.int16)
                if amostras.size:
                    rms = float(np.sqrt(np.mean(amostras.astype(np.float32) ** 2)))
                    self._nivel = min(1.0, rms / 8000.0)
        except Exception:
            # Nunca deixar uma exceção derrubar o thread de áudio.
            pass

    # ----------------------------------------------------------------- leitura
    @property
    def duracao_segundos(self) -> float:
        with self._lock:
            return self._duracao

    @property
    def nivel(self) -> float:
        with self._lock:
            return self._nivel

    @property
    def esta_gravando(self) -> bool:
        with self._lock:
            return self._gravando

    @property
    def esta_pausado(self) -> bool:
        with self._lock:
            return self._pausado

    def obter_pcm(self) -> bytes:
        with self._lock:
            return b"".join(self._frames)

    def janela(self, segundos: float = 8.0, sobreposicao: float = 2.0) -> tuple[bytes, float]:
        """Retorna os últimos `segundos + sobreposicao` de áudio e seu início absoluto."""
        with self._lock:
            if not self._frames:
                return b"", 0.0
            alvo = max(0.0, self._duracao - (segundos + sobreposicao))
            indice = max(0, bisect.bisect_left(self._offsets, alvo) - 1)
            return b"".join(self._frames[indice:]), self._offsets[indice]

    def salvar_parcial(self, caminho: str) -> None:
        escrever_wav(caminho, self.obter_pcm(), self.taxa_amostragem)

    def carregar_parcial(self, caminho: str) -> bytes:
        return ler_pcm_wav(caminho)
