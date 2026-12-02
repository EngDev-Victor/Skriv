"""Thread de transcrição incremental durante a gravação."""

from __future__ import annotations

import threading
from typing import Callable

from ..audio.recorder import AudioRecorder
from .engine import WhisperEngine


class TranscriptionWorker(threading.Thread):
    """Transcreve janelas sobrepostas do áudio e emite apenas segmentos novos.

    A transcrição em tempo real é aproximada; ao finalizar, o serviço faz uma
    transcrição completa com `beam_size` maior e substitui o texto.
    """

    def __init__(
        self,
        recorder: AudioRecorder,
        engine: WhisperEngine,
        ao_segmento: Callable[[str, float], None],
        ao_erro: Callable[[str], None] | None = None,
        ao_fala: Callable[[bool], None] | None = None,
        intervalo: float = 2.5,
        janela: float = 8.0,
        sobreposicao: float = 2.0,
        tempo_inicial: float = 0.0,
    ) -> None:
        super().__init__(daemon=True, name="raktarks-transcription")
        self.recorder = recorder
        self.engine = engine
        self.ao_segmento = ao_segmento
        self.ao_erro = ao_erro
        self.ao_fala = ao_fala
        self.intervalo = intervalo
        self.janela = janela
        self.sobreposicao = sobreposicao
        self._parar = threading.Event()
        # Em continuações, o PCM da aula anterior já veio na base: não deve ser
        # transcrito de novo como fala nova.
        self._ultimo_fim = max(0.0, tempo_inicial)

    def parar(self) -> None:
        self._parar.set()

    def run(self) -> None:
        while not self._parar.is_set():
            try:
                if self.recorder.esta_gravando and not self.recorder.esta_pausado:
                    pcm, inicio = self.recorder.janela(self.janela, self.sobreposicao)
                    if len(pcm) >= self.recorder.taxa_amostragem:  # pelo menos 1 segundo
                        segmentos = self.engine.transcrever_pcm(pcm, beam_size=1, perfil="ao_vivo")
                        if self.ao_fala:
                            self.ao_fala(self.engine.houve_fala)
                        for segmento in segmentos:
                            inicio_absoluto = inicio + segmento.inicio
                            fim_absoluto = inicio + segmento.fim
                            if fim_absoluto <= self._ultimo_fim + 0.15:
                                continue
                            self.ao_segmento(segmento.texto, inicio_absoluto)
                            self._ultimo_fim = max(self._ultimo_fim, fim_absoluto)
                        # Consome o erro desta janela: a finalização também lê
                        # o mesmo engine e não deve repetir um aviso antigo.
                        erro = self.engine.consumir_erro()
                        if erro and self.ao_erro:
                            self.ao_erro(erro)
            except Exception as erro:  # pragma: no cover - robustez do worker
                if self.ao_erro:
                    self.ao_erro(str(erro))
            self._parar.wait(self.intervalo)
