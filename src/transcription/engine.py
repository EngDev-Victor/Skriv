"""Wrapper em torno do Faster-Whisper (lazy-load para não atrasar a interface)."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import numpy as np

from ..audio.vad import filtrar_fala, pcm_para_float
from ..audio.wav_utils import ler_pcm_wav
from ..models.lesson import Segmento


class WhisperEngine:
    def __init__(
        self,
        tamanho: str | None = None,
        dispositivo: str | None = None,
        tipo_calculo: str | None = None,
        idioma: str = "pt",
    ) -> None:
        self.tamanho = tamanho or os.getenv("RAKTARKS_WHISPER_MODEL", "small")
        self.dispositivo = dispositivo or os.getenv("RAKTARKS_WHISPER_DEVICE", "cpu")
        self.tipo_calculo = tipo_calculo or os.getenv("RAKTARKS_WHISPER_COMPUTE", "int8")
        self.idioma = idioma
        self._modelo = None
        # RLock único: serializa o modelo e o estado de erro/fala. A janela em
        # tempo real e a finalização rodam em threads diferentes e não podem
        # apagar o erro uma da outra.
        self._modelo_lock = threading.RLock()
        self._erro: str | None = None
        self._houve_fala = False

    @property
    def houve_fala(self) -> bool:
        """Fala detectada na última janela enviada pela transcrição em tempo real."""
        with self._modelo_lock:
            return self._houve_fala

    @property
    def erro(self) -> str | None:
        with self._modelo_lock:
            return self._erro

    def consumir_erro(self) -> str | None:
        """Lê e limpa o último erro sob lock (evita avisos de chamadas antigas)."""
        with self._modelo_lock:
            erro = self._erro
            self._erro = None
            return erro

    def _carregar_modelo(self):
        with self._modelo_lock:
            if self._modelo is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as erro:  # pragma: no cover - dependência externa
                    raise RuntimeError(
                        "faster-whisper não está instalado. Execute: pip install faster-whisper"
                    ) from erro
                self._modelo = WhisperModel(
                    self.tamanho,
                    device=self.dispositivo,
                    compute_type=self.tipo_calculo,
                )
            return self._modelo

    def _transcrever_amostras(
        self,
        amostras: np.ndarray,
        beam_size: int,
        vad_filter: bool,
    ) -> list[Segmento]:
        """Transcreve float32 em memória — nada de áudio é escrito em disco."""
        try:
            with self._modelo_lock:
                modelo = self._carregar_modelo()
                iterador, _ = modelo.transcribe(
                    amostras,
                    language=self.idioma,
                    beam_size=beam_size,
                    vad_filter=vad_filter,
                )
                segmentos = [
                    Segmento(inicio=float(s.start), fim=float(s.end), texto=str(s.text).strip())
                    for s in iterador
                    if str(s.text).strip()
                ]
            # O erro é limpo no início de transcrever_pcm() e por consumir_erro().
            # Limpar aqui poderia apagar a falha da thread que finaliza.
            return segmentos
        except Exception as erro:  # pragma: no cover - dependência externa
            with self._modelo_lock:
                self._erro = str(erro)
            return []

    def transcrever(
        self, caminho: str | Path, beam_size: int = 5, vad_filter: bool = True
    ) -> list[Segmento]:
        """Transcreve um WAV salvo (16 kHz, mono) com timestamps do arquivo."""
        try:
            pcm = ler_pcm_wav(caminho)
        except Exception as erro:
            with self._modelo_lock:
                self._erro = str(erro)
            return []
        return self._transcrever_amostras(
            pcm_para_float(pcm), beam_size=beam_size, vad_filter=vad_filter
        )

    def transcrever_pcm(self, pcm: bytes, beam_size: int = 5) -> list[Segmento]:
        """Filtra silêncio/ruído e transcreve diretamente da memória.

        Antes cada janela era gravada em `%TEMP%` com `mkstemp`; se o processo
        morresse, o PCM do microfone ficava abandonado no disco. O
        Faster-Whisper aceita `np.ndarray` float32, então o arquivo temporário
        deixou de ser necessário — e o caminho fica mais rápido.
        """
        pcm_filtrado, houve_fala = filtrar_fala(pcm)
        with self._modelo_lock:
            self._houve_fala = houve_fala
            self._erro = None
        if not pcm_filtrado:
            return []
        # O pré-filtro local silencia o ruído mais agressivamente; manter o VAD
        # do Whisper remove o silêncio residual e evita alucinações.
        return self._transcrever_amostras(
            pcm_para_float(pcm_filtrado), beam_size=beam_size, vad_filter=True
        )
