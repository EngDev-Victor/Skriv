"""Wrapper em torno do Faster-Whisper (lazy-load para não atrasar a interface)."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import numpy as np

from ..audio.vad import filtrar_fala, pcm_para_float
from ..audio.wav_utils import ler_pcm_wav
from ..models.lesson import Segmento

# Perfis de decodificação. "ao_vivo" prioriza latência; "final" prioriza
# qualidade na transcrição completa feita ao parar a gravação.
PERFIS = {
    "ao_vivo": {
        "beam_size": 1,
        "best_of": 1,
        "condition_on_previous_text": False,
        "vad_filter": True,
        "without_timestamps": False,
    },
    "final": {
        "beam_size": 5,
        "best_of": 5,
        "condition_on_previous_text": False,
        "vad_filter": True,
        "without_timestamps": False,
    },
}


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
        self._prompt: str | None = None
        self._hotwords: str | None = None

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

    def configurar_contexto(self, prompt: str | None = None, hotwords: str | None = None) -> None:
        """Define contexto opcional para melhorar termos próprios da aula."""
        with self._modelo_lock:
            self._prompt = prompt.strip() if prompt and prompt.strip() else None
            self._hotwords = hotwords.strip() if hotwords and hotwords.strip() else None

    def configurar_modelo(
        self,
        *,
        tamanho: str | None = None,
        dispositivo: str | None = None,
        tipo_calculo: str | None = None,
        idioma: str | None = None,
    ) -> bool:
        """Atualiza configuração do modelo. Retorna True se exige recarregar."""
        with self._modelo_lock:
            novo_tamanho = (tamanho or self.tamanho).strip() or self.tamanho
            novo_dispositivo = (dispositivo or self.dispositivo).strip() or self.dispositivo
            novo_tipo = (tipo_calculo or self.tipo_calculo).strip() or self.tipo_calculo
            novo_idioma = (idioma or self.idioma).strip() or self.idioma
            mudou = (
                novo_tamanho != self.tamanho
                or novo_dispositivo != self.dispositivo
                or novo_tipo != self.tipo_calculo
            )
            self.tamanho = novo_tamanho
            self.dispositivo = novo_dispositivo
            self.tipo_calculo = novo_tipo
            self.idioma = novo_idioma
            if mudou:
                self._modelo = None
            return mudou

    def _opcoes_transcricao(self, perfil: str = "final") -> dict:
        base = dict(PERFIS.get(perfil, PERFIS["final"]))
        # Limiares conservadores para reduzir alucinações em silêncio/ruído,
        # sem cortar fala normal. Só aplicados na transcrição final por padrão.
        if perfil == "final":
            base.update(
                {
                    "condition_on_previous_text": False,
                    "compression_ratio_threshold": 2.4,
                    "log_prob_threshold": -1.0,
                    "no_speech_threshold": 0.6,
                    "temperature": 0.0,
                }
            )
        prompt = self._prompt
        hotwords = self._hotwords
        if prompt:
            base["initial_prompt"] = prompt
        if hotwords:
            base["hotwords"] = hotwords
        return base

    def _transcrever_amostras(
        self,
        amostras: np.ndarray,
        *,
        perfil: str = "final",
        beam_size: int | None = None,
        vad_filter: bool | None = None,
    ) -> list[Segmento]:
        """Transcreve float32 em memória — nada de áudio é escrito em disco."""
        opcoes = self._opcoes_transcricao(perfil)
        if beam_size is not None:
            opcoes["beam_size"] = int(beam_size)
            opcoes["best_of"] = max(int(beam_size), 1)
        if vad_filter is not None:
            opcoes["vad_filter"] = bool(vad_filter)
        try:
            with self._modelo_lock:
                modelo = self._carregar_modelo()
                kwargs = dict(opcoes)
                # faster-whisper aceita vad_filter como bool; vad_parameters pode ser
                # passado se necessário, mas mantemos compatibilidade simples.
                iterador, _ = modelo.transcribe(
                    amostras,
                    language=self.idioma,
                    **kwargs,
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
        self,
        caminho: str | Path,
        beam_size: int = 5,
        vad_filter: bool = True,
        perfil: str = "final",
    ) -> list[Segmento]:
        """Transcreve um WAV salvo (16 kHz, mono) com timestamps do arquivo."""
        try:
            pcm = ler_pcm_wav(caminho)
        except Exception as erro:
            with self._modelo_lock:
                self._erro = str(erro)
            return []
        return self._transcrever_amostras(
            pcm_para_float(pcm), perfil=perfil, beam_size=beam_size, vad_filter=vad_filter
        )

    def transcrever_pcm(
        self,
        pcm: bytes,
        beam_size: int = 5,
        perfil: str = "final",
    ) -> list[Segmento]:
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
            pcm_para_float(pcm_filtrado), perfil=perfil, beam_size=beam_size, vad_filter=True
        )
