"""Orquestra gravação, transcrição, marcadores, trechos, AutoSave e recuperação."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from ..audio.recorder import AudioRecorder
from ..audio.wav_utils import (
    SAMPLE_RATE,
    ler_pcm_wav_bytes,
    pcm_para_wav_bytes,
)
from ..database.repository import LessonRepository
from ..models.enums import StatusAula
from ..models.lesson import Lesson, Marcador, Segmento, TrechoCaptura
from ..transcription.engine import WhisperEngine
from ..transcription.worker import TranscriptionWorker
from ..utils.crypto import escrever_protegido, ler_protegido
from ..utils.paths import obter_diretorio_autosave
from .storage_service import StorageService

ESTADOS_ATIVOS = {StatusAula.GRAVANDO.value, StatusAula.PAUSADO.value, "transcrevendo"}
ESTADOS_GRAVACAO = {StatusAula.GRAVANDO.value, StatusAula.PAUSADO.value}
CHAVES_CONTEXTO = ("periodo", "materia", "assunto", "professor", "tags")


@dataclass
class RecordingSnapshot:
    """Estado exposto à interface, que faz polling sem tocar em threads de áudio."""

    estado: str = "parado"
    tempo_segundos: float = 0.0
    texto: str = ""
    segmentos: list[Segmento] = field(default_factory=list)
    trechos: list[TrechoCaptura] = field(default_factory=list)
    marcadores: list[Marcador] = field(default_factory=list)
    nivel: float = 0.0
    mensagem: str = ""
    # None = ainda não houve análise de voz; True/False = resultado do VAD.
    voz_detectada: bool | None = None


@dataclass
class ResultadoFinalizacao:
    """Resultado de uma gravação finalizada.

    `aulas` contém uma entrada por trecho quando houve divisão; `aula` mantém
    a última delas para compatibilidade com a interface existente.
    """

    aula: Lesson
    aulas: list[Lesson] = field(default_factory=list)
    aviso: str = ""


@dataclass
class _ContextoFinalizacao:
    recorder: AudioRecorder
    worker: TranscriptionWorker | None
    aula: Lesson
    pasta: Path
    marcadores: list[Marcador]
    segmentos_rt: list[Segmento]
    texto_rt: str
    trechos: list[TrechoCaptura]
    sufixo_pasta: str = ""
    tempo_inicial: float = 0.0


class RecordingService:
    AUTOSAVE_SEGUNDOS = 30

    def __init__(
        self,
        repository: LessonRepository,
        engine: WhisperEngine,
        storage: StorageService | None = None,
    ) -> None:
        self.repository = repository
        self.engine = engine
        self.storage = storage or StorageService()
        self._recorder: AudioRecorder | None = None
        self._worker: TranscriptionWorker | None = None
        self._aula: Lesson | None = None
        self._pasta: Path | None = None
        self._marcadores: list[Marcador] = []
        self._texto_rt: list[str] = []
        self._segmentos_rt: list[Segmento] = []
        self._trechos: list[TrechoCaptura] = []
        self._sufixo_pasta = ""
        self._tempo_inicial = 0.0
        self._descartar_resultados = False
        self._dispositivo: int | None = None
        self._thread_finalizacao: threading.Thread | None = None
        self._snapshot = RecordingSnapshot()
        self._ultimo_autosave = 0.0
        self._lock = threading.RLock()
        self._autosave_lock = threading.Lock()

    # -------------------------------------------------------------- observado
    @property
    def snapshot(self) -> RecordingSnapshot:
        with self._lock:
            tempo = self._recorder.duracao_segundos if self._recorder else 0.0
            nivel = (
                self._recorder.nivel
                if self._recorder and self._snapshot.estado in ESTADOS_GRAVACAO
                else 0.0
            )
            return replace(
                self._snapshot,
                tempo_segundos=tempo,
                nivel=nivel,
                marcadores=list(self._marcadores),
                segmentos=list(self._segmentos_rt),
                trechos=[replace(trecho) for trecho in self._trechos],
            )

    def limpar_mensagem(self) -> None:
        with self._lock:
            self._snapshot.mensagem = ""

    def definir_mensagem(self, mensagem: str) -> None:
        with self._lock:
            self._snapshot.mensagem = mensagem

    def _ao_fala(self, houve_fala: bool) -> None:
        with self._lock:
            self._snapshot.voz_detectada = bool(houve_fala)

    def _ao_segmento(self, texto: str, timestamp: float) -> None:
        with self._lock:
            if self._descartar_resultados or not texto.strip():
                return
            self._texto_rt.append(texto.strip())
            self._segmentos_rt.append(
                Segmento(inicio=timestamp, fim=timestamp, texto=texto.strip())
            )
            self._snapshot.texto = " ".join(self._texto_rt)
            self._snapshot.segmentos = list(self._segmentos_rt)

    def _ao_erro(self, mensagem: str) -> None:
        with self._lock:
            if self._descartar_resultados:
                return
            self._snapshot.mensagem = f"Transcrição: {mensagem}"

    # ------------------------------------------------------------------ ciclo
    def definir_dispositivo(self, indice: int | None) -> None:
        """Define o microfone usado nas próximas gravações."""
        with self._lock:
            self._dispositivo = indice if indice is not None and indice >= 0 else None

    @staticmethod
    def _contexto_transcricao(aula: Lesson, hotwords: str = "") -> tuple[str | None, str | None]:
        partes = [
            f"Matéria: {aula.materia}" if aula.materia else "",
            f"Assunto: {aula.assunto}" if aula.assunto else "",
            f"Professor: {aula.professor}" if aula.professor else "",
            f"Tags: {aula.tags}" if aula.tags else "",
            f"Tipo: {aula.tipo}" if aula.tipo else "",
        ]
        prompt = ". ".join(p for p in partes if p).strip()
        if prompt:
            prompt = (
                "Transcrição fiel em português do Brasil. "
                "Preserve termos técnicos, siglas e nomes próprios. " + prompt
            )
        termos = [p.strip() for p in hotwords.replace(";", ",").split(",") if p.strip()]
        for campo in (aula.materia, aula.assunto, aula.professor):
            if campo and campo.strip():
                termos.append(campo.strip())
        # Dedup preservando ordem
        vistos: set[str] = set()
        hotwords_limpos: list[str] = []
        for termo in termos:
            chave = termo.casefold()
            if chave in vistos:
                continue
            vistos.add(chave)
            hotwords_limpos.append(termo)
        return (prompt or None, ", ".join(hotwords_limpos[:30]) or None)

    def definir_contexto_transcricao(self, aula: Lesson | None = None, hotwords: str = "") -> None:
        alvo = aula or self._aula
        if alvo is None:
            return
        prompt, palavras = self._contexto_transcricao(alvo, hotwords=hotwords)
        self.engine.configurar_contexto(prompt=prompt, hotwords=palavras)

    def _iniciar_recorder(
        self, pcm_inicial: bytes = b"", tempo_inicial: float = 0.0
    ) -> tuple[AudioRecorder, TranscriptionWorker]:
        recorder = AudioRecorder(dispositivo=self._dispositivo)
        recorder.iniciar(pcm_inicial=pcm_inicial)
        worker = TranscriptionWorker(
            recorder,
            self.engine,
            self._ao_segmento,
            ao_erro=self._ao_erro,
            ao_fala=self._ao_fala,
            tempo_inicial=tempo_inicial,
        )
        worker.start()
        return recorder, worker

    @staticmethod
    def _trecho_inicial(aula: Lesson) -> TrechoCaptura:
        return TrechoCaptura(
            inicio=0.0,
            periodo=aula.periodo,
            materia=aula.materia,
            assunto=aula.assunto,
            professor=aula.professor,
            tags=aula.tags,
        )

    def iniciar(
        self,
        aula: Lesson,
        *,
        pcm_inicial: bytes = b"",
        trechos: list[TrechoCaptura] | None = None,
        marcadores: list[Marcador] | None = None,
        segmentos: list[Segmento] | None = None,
        texto_inicial: str = "",
        sufixo_pasta: str = "",
    ) -> None:
        with self._lock:
            if self._snapshot.estado in ESTADOS_ATIVOS:
                raise RuntimeError("Já existe uma gravação em andamento.")
            aula.status = StatusAula.GRAVANDO.value
            pasta = self.storage.preparar_pasta(
                aula, sufixo=sufixo_pasta, unico=True
            )
            aula.caminho_audio = str(pasta / "audio.wav")
            aula.caminho_transcricao = str(pasta / "transcricao.txt")
            # PCM int16 mono: 2 bytes por amostra. Evita retranscrever o áudio
            # de uma continuação como se fosse fala nova.
            tempo_inicial = len(pcm_inicial) / (SAMPLE_RATE * 2)
            self._aula = aula
            self.definir_contexto_transcricao(aula)
            recorder, worker = self._iniciar_recorder(pcm_inicial, tempo_inicial)
            self._pasta = pasta
            self._sufixo_pasta = sufixo_pasta
            self._tempo_inicial = tempo_inicial
            self._recorder = recorder
            self._worker = worker
            self._marcadores = list(marcadores or [])
            self._texto_rt = [texto_inicial] if texto_inicial.strip() else []
            self._segmentos_rt = list(segmentos or [])
            self._trechos = [replace(t) for t in trechos] or [self._trecho_inicial(aula)]
            self._descartar_resultados = False
            self._snapshot = RecordingSnapshot(
                estado=StatusAula.GRAVANDO.value,
                texto=texto_inicial,
                segmentos=list(self._segmentos_rt),
            )
            self._ultimo_autosave = time.monotonic()

    # --------------------------------------------------------------- contextos
    def definir_contexto_trecho(self, contexto: dict[str, str]) -> None:
        """Ajusta apenas o trecho aberto — não cria uma divisão automaticamente."""
        with self._lock:
            if not self._trechos:
                return
            trecho = self._trechos[-1]
            for chave in CHAVES_CONTEXTO:
                if chave in contexto:
                    setattr(trecho, chave, str(contexto[chave]))

    def dividir_trecho(self, contexto: dict[str, str]) -> TrechoCaptura | None:
        """Fecha o trecho atual e abre outro com o contexto informado."""
        with self._lock:
            if not self._recorder or self._snapshot.estado not in ESTADOS_GRAVACAO:
                return None
            agora = self._recorder.duracao_segundos
            if not self._trechos:
                if self._aula is None:
                    return None
                self._trechos.append(self._trecho_inicial(self._aula))
            atual = self._trechos[-1]
            if agora - atual.inicio < 0.5:
                # Evita trechos de 0 segundo quando o comando é repetido.
                for chave in CHAVES_CONTEXTO:
                    if chave in contexto:
                        setattr(atual, chave, str(contexto[chave]))
                self._snapshot.mensagem = "Espere um segundo antes de dividir novamente."
                return None
            if atual.aberto:
                atual.fim = agora
            novo = TrechoCaptura(
                inicio=agora,
                periodo=str(contexto.get("periodo", "")),
                materia=str(contexto.get("materia", "")),
                assunto=str(contexto.get("assunto", "")),
                professor=str(contexto.get("professor", "")),
                tags=str(contexto.get("tags", "")),
            )
            self._trechos.append(novo)
            self._snapshot.mensagem = ""
            return replace(novo)

    def preparar_continuacao(self, aula: Lesson) -> Lesson:
        """Cria a aula-continuação a partir de uma aula já salva.

        A original permanece intacta; o áudio dela é usado como base para que a
        continuação tenha uma linha do tempo contínua.
        """
        if aula.id is None:
            raise ValueError("Não é possível continuar uma aula que ainda não foi salva.")
        pcm = self.storage.carregar_pcm(aula)
        nova = replace(aula)
        nova.id = None
        nova.data_inicio = datetime.now()
        nova.duracao_segundos = 0.0
        nova.conteudo = ""
        nova.tipo = aula.tipo
        nova.status = StatusAula.GRAVANDO.value
        nova.marcadores = []
        nova.segmentos = []
        nova.continuacao_de = aula.id
        trecho = TrechoCaptura(
            inicio=0.0,
            periodo=aula.periodo,
            materia=aula.materia,
            assunto=aula.assunto,
            professor=aula.professor,
            tags=aula.tags,
        )
        # Sufixo único evita que duas continuações da mesma aula reutilizem
        # (e sobrescrevam) a pasta em Dados/, mesmo no mesmo minuto.
        selo = time.time_ns() % 1_000_000_000
        self.iniciar(
            nova,
            pcm_inicial=pcm,
            trechos=[trecho],
            sufixo_pasta=f"c{aula.id}_{selo}",
        )
        return nova

    def pausar(self) -> None:
        with self._lock:
            if self._snapshot.estado != StatusAula.GRAVANDO.value or not self._recorder:
                return
            self._recorder.pausar()
            if self._aula:
                self._aula.status = StatusAula.PAUSADO.value
            self._snapshot.estado = StatusAula.PAUSADO.value
            self._snapshot.mensagem = ""

    def retomar(self) -> None:
        with self._lock:
            if self._snapshot.estado != StatusAula.PAUSADO.value or not self._recorder:
                return
            self._recorder.retomar()
            if self._aula:
                self._aula.status = StatusAula.GRAVANDO.value
            self._snapshot.estado = StatusAula.GRAVANDO.value
            self._snapshot.mensagem = ""

    # ------------------------------------------------------------- finalização
    def _capturar_para_finalizar(self) -> _ContextoFinalizacao:
        with self._lock:
            if self._snapshot.estado not in ESTADOS_GRAVACAO:
                raise RuntimeError("Não há uma gravação ativa para finalizar.")
            if not self._recorder or not self._aula or not self._pasta:
                raise RuntimeError("Estado de gravação inconsistente.")
            self._snapshot.estado = "transcrevendo"
            return _ContextoFinalizacao(
                recorder=self._recorder,
                worker=self._worker,
                aula=self._aula,
                pasta=self._pasta,
                marcadores=list(self._marcadores),
                segmentos_rt=list(self._segmentos_rt),
                texto_rt=" ".join(self._texto_rt),
                trechos=[replace(t) for t in self._trechos],
                sufixo_pasta=self._sufixo_pasta,
                tempo_inicial=self._tempo_inicial,
            )

    @staticmethod
    def _recortar_pcm(pcm: bytes, inicio: float, fim: float, bytes_por_segundo: int) -> bytes:
        primeiro = max(0, int(inicio * bytes_por_segundo))
        ultimo = max(primeiro, int(fim * bytes_por_segundo))
        return pcm[primeiro:ultimo]

    @staticmethod
    def _no_trecho(valor: float, inicio: float, fim: float) -> bool:
        return inicio - 0.01 <= valor <= fim + 0.01

    def _salvar_trecho(
        self,
        contexto: _ContextoFinalizacao,
        trecho: TrechoCaptura,
        pcm: bytes,
        segmentos: list[Segmento],
        marcadores: list[Marcador],
        indice: int,
        total: int,
        duracao: float,
    ) -> Lesson:
        inicio = max(0.0, trecho.inicio)
        fim = min(duracao, trecho.fim if trecho.fim is not None else duracao)
        bytes_por_segundo = contexto.recorder.taxa_amostragem * 2

        segmentos_trecho = [
            Segmento(
                inicio=max(0.0, s.inicio - inicio),
                fim=max(0.0, min(fim - inicio, s.fim - inicio)),
                texto=s.texto,
            )
            for s in segmentos
            if self._no_trecho(s.inicio, inicio, fim)
        ]
        marcadores_trecho = [
            Marcador(
                timestamp=max(0.0, m.timestamp - inicio),
                tipo=m.tipo,
                texto=m.texto,
                contexto=m.contexto,
            )
            for m in marcadores
            if self._no_trecho(m.timestamp, inicio, fim)
        ]

        aula = replace(contexto.aula)
        aula.id = None
        aula.periodo = trecho.periodo or contexto.aula.periodo
        aula.materia = trecho.materia or contexto.aula.materia
        aula.assunto = trecho.assunto or contexto.aula.assunto
        aula.professor = trecho.professor or contexto.aula.professor
        aula.tags = trecho.tags or contexto.aula.tags
        aula.data_inicio = contexto.aula.data_inicio + timedelta(seconds=inicio)
        aula.duracao_segundos = max(0.0, fim - inicio)
        aula.conteudo = " ".join(s.texto for s in segmentos_trecho).strip()
        aula.segmentos = segmentos_trecho
        aula.marcadores = marcadores_trecho
        aula.status = StatusAula.FINALIZADA.value

        partes_sufixo = [contexto.sufixo_pasta]
        if total > 1:
            partes_sufixo.append(f"-p{indice + 1}")
        sufixo = "".join(parte for parte in partes_sufixo if parte)
        pasta = self.storage.preparar_pasta(aula, sufixo=sufixo)
        # O banco precisa apontar para os arquivos realmente gravados (com o
        # sufixo do trecho), senão /continuar tentaria ler a pasta vazia.
        aula.caminho_audio = str(pasta / "audio.wav")
        aula.caminho_transcricao = str(pasta / "transcricao.txt")
        pcm_trecho = self._recortar_pcm(pcm, inicio, fim, bytes_por_segundo)
        self.storage.salvar_audio(pasta, pcm_trecho)
        self.storage.salvar_transcricao(pasta, aula.conteudo, segmentos_trecho)
        self.storage.salvar_metadados(pasta, aula)
        self.storage.salvar_marcadores(pasta, marcadores_trecho)
        aula.id = self.repository.criar_aula(aula)
        return aula

    def _concluir_finalizacao(self, contexto: _ContextoFinalizacao) -> ResultadoFinalizacao:
        try:
            if contexto.worker:
                contexto.worker.parar()
                if contexto.worker.is_alive() and contexto.worker is not threading.current_thread():
                    contexto.worker.join(timeout=30)

            pcm = contexto.recorder.parar()
            duracao = contexto.recorder.duracao_segundos
            # Em continuações o PCM da aula original entra na base para manter a
            # linha do tempo contínua, mas só o áudio novo é transcrito de novo.
            inicio_bytes = int(
                contexto.tempo_inicial * contexto.recorder.taxa_amostragem * 2
            )
            pcm_novo = pcm[inicio_bytes:] if inicio_bytes else pcm
            self.definir_contexto_transcricao(contexto.aula)
            segmentos = self.engine.transcrever_pcm(pcm_novo, beam_size=5, perfil="final")
            if contexto.tempo_inicial and segmentos:
                segmentos = [
                    Segmento(
                        inicio=s.inicio + contexto.tempo_inicial,
                        fim=s.fim + contexto.tempo_inicial,
                        texto=s.texto,
                    )
                    for s in segmentos
                ]
            erro_transcricao = self.engine.consumir_erro()
            aviso = ""
            if erro_transcricao:
                aviso = (
                    f"A transcrição automática falhou ({erro_transcricao}). "
                    "O áudio foi salvo e a transcrição parcial foi mantida."
                )
                segmentos = segmentos or contexto.segmentos_rt
            if not segmentos:
                segmentos = contexto.segmentos_rt
            conteudo = " ".join(s.texto for s in segmentos).strip() or contexto.texto_rt

            trechos = contexto.trechos or [self._trecho_inicial(contexto.aula)]
            if trechos[-1].aberto:
                trechos[-1].fim = duracao
            for trecho in trechos:
                if trecho.fim is None or trecho.fim > duracao:
                    trecho.fim = duracao

            contexto.aula.duracao_segundos = duracao
            contexto.aula.conteudo = conteudo
            contexto.aula.segmentos = segmentos
            contexto.aula.marcadores = contexto.marcadores
            contexto.aula.status = StatusAula.FINALIZADA.value

            aulas = [
                self._salvar_trecho(
                    contexto, trecho, pcm, segmentos, contexto.marcadores, indice, len(trechos), duracao
                )
                for indice, trecho in enumerate(trechos)
            ]

            if len(trechos) > 1:
                try:
                    if contexto.pasta.exists() and not any(contexto.pasta.iterdir()):
                        contexto.pasta.rmdir()
                except OSError:
                    pass

            self.descartar_sessao()
            return ResultadoFinalizacao(aula=aulas[-1], aulas=aulas, aviso=aviso)
        except Exception:
            try:
                self.salvar_autosave(force=True)
            except Exception:
                pass
            raise
        finally:
            with self._lock:
                self._descartar_resultados = True
                self._recorder = None
                self._worker = None
                self._aula = None
                self._pasta = None
                self._marcadores = []
                self._texto_rt = []
                self._segmentos_rt = []
                self._trechos = []
                self._sufixo_pasta = ""
                self._tempo_inicial = 0.0
                self._snapshot = RecordingSnapshot(mensagem="")

    def finalizar(self) -> ResultadoFinalizacao:
        """Versão síncrona (útil em scripts/testes). A UI usa `finalizar_async`."""
        return self._concluir_finalizacao(self._capturar_para_finalizar())

    @property
    def finalizacao_em_andamento(self) -> bool:
        with self._lock:
            return bool(self._thread_finalizacao and self._thread_finalizacao.is_alive())

    def aguardar_finalizacao(self, timeout: float = 180.0) -> None:
        """Usado ao fechar a janela: espera a gravação em disco terminar."""
        with self._lock:
            thread = self._thread_finalizacao
        if thread and thread is not threading.current_thread():
            thread.join(timeout)

    def finalizar_async(
        self,
        ao_concluir: Callable[[ResultadoFinalizacao | None, str | None], None] | None = None,
    ) -> None:
        """Finaliza em thread separada para não congelar a interface gráfica."""
        with self._lock:
            if self._snapshot.estado == "transcrevendo":
                return
        try:
            contexto = self._capturar_para_finalizar()
        except RuntimeError as erro:
            if ao_concluir:
                ao_concluir(None, str(erro))
            return

        def executar() -> None:
            try:
                resultado = self._concluir_finalizacao(contexto)
                if ao_concluir:
                    ao_concluir(resultado, None)
            except Exception as erro:  # pragma: no cover - falha de disco/DB
                if ao_concluir:
                    ao_concluir(None, str(erro))
            finally:
                with self._lock:
                    self._thread_finalizacao = None

        try:
            thread = threading.Thread(target=executar, daemon=True, name="raktarks-finalize")
            with self._lock:
                self._thread_finalizacao = thread
            thread.start()
        except RuntimeError as erro:
            with self._lock:
                self._thread_finalizacao = None
                if self._snapshot.estado == "transcrevendo":
                    self._snapshot.estado = StatusAula.GRAVANDO.value
            if ao_concluir:
                ao_concluir(None, str(erro))

    # --------------------------------------------------------------- marcadores
    def adicionar_marcador(self, tipo: str, texto: str = "") -> Marcador | None:
        with self._lock:
            if not self._recorder or self._snapshot.estado not in ESTADOS_GRAVACAO:
                return None
            contexto = " ".join(" ".join(self._texto_rt[-5:]).split())[-200:]
            marcador = Marcador(
                timestamp=self._recorder.duracao_segundos,
                tipo=tipo,
                texto=texto.strip(),
                contexto=contexto,
            )
            self._marcadores.append(marcador)
            return marcador

    # ---------------------------------------------------------------- autosave
    def verificar_autosave(self) -> None:
        """Agenda o AutoSave fora da thread que responde ao polling da UI."""
        with self._lock:
            if self._snapshot.estado != StatusAula.GRAVANDO.value:
                return
            if time.monotonic() - self._ultimo_autosave < self.AUTOSAVE_SEGUNDOS:
                return
            self._ultimo_autosave = time.monotonic()
        if not self._autosave_lock.acquire(blocking=False):
            return

        def executar() -> None:
            try:
                self.salvar_autosave()
            finally:
                self._autosave_lock.release()

        threading.Thread(
            target=executar, daemon=True, name="raktarks-autosave"
        ).start()

    def salvar_autosave(self, force: bool = False) -> None:
        with self._lock:
            if not self._aula or not self._recorder:
                return
            if not force and self._snapshot.estado == "transcrevendo":
                return
            diretorio = obter_diretorio_autosave()
            diretorio.mkdir(parents=True, exist_ok=True)
            estado: dict[str, Any] = {
                "aula": self._aula.to_dict(),
                "pasta": str(self._pasta) if self._pasta else "",
                "marcadores": [m.to_dict() for m in self._marcadores],
                "segmentos": [s.to_dict() for s in self._segmentos_rt],
                "trechos": [t.to_dict() for t in self._trechos],
                "sufixo_pasta": self._sufixo_pasta,
                "texto": " ".join(self._texto_rt),
                "salvo_em": datetime.now().isoformat(),
            }
            # Os três arquivos contêm áudio/transcrição da aula: ficam cifrados
            # com DPAPI quando disponível. O WAV é montado em memória para não
            # existir uma cópia em texto claro em nenhum instante.
            escrever_protegido(
                diretorio / "sessao.json",
                json.dumps(estado, ensure_ascii=False, indent=2).encode("utf-8"),
            )
            escrever_protegido(
                diretorio / "transcricao_parcial.txt", estado["texto"].encode("utf-8")
            )
            escrever_protegido(
                diretorio / "audio_parcial.wav",
                pcm_para_wav_bytes(
                    self._recorder.obter_pcm(), self._recorder.taxa_amostragem
                ),
            )
            self._ultimo_autosave = time.monotonic()

    def _arquivos_autosave(self) -> list[Path]:
        diretorio = obter_diretorio_autosave()
        return [
            diretorio / "sessao.json",
            diretorio / "audio_parcial.wav",
            diretorio / "transcricao_parcial.txt",
        ]

    def sessao_pendente(self) -> bool:
        arquivo = self._arquivos_autosave()[0]
        # Um arquivo cifrado por outro usuário do Windows não pode ser lido;
        # nesse caso não oferecemos uma recuperação que falharia.
        return arquivo.exists() and ler_protegido(arquivo) is not None

    def descartar_sessao(self) -> None:
        for arquivo in self._arquivos_autosave():
            try:
                arquivo.unlink(missing_ok=True)
            except OSError:
                pass

    def recuperar_sessao(self) -> bool:
        """Restaura uma sessão interrompida e continua gravando a partir do parcial."""
        arquivo = self._arquivos_autosave()[0]
        if not arquivo.exists():
            return False
        try:
            conteudo = ler_protegido(arquivo)
            if conteudo is None:
                return False
            dados = json.loads(conteudo.decode("utf-8"))
            bruto = dados["aula"]
            aula = Lesson(
                periodo=bruto["periodo"],
                materia=bruto["materia"],
                assunto=bruto["assunto"],
                professor=bruto.get("professor", ""),
                data_inicio=datetime.fromisoformat(bruto["data_inicio"]),
                tipo=bruto.get("tipo", "Aula"),
                importancia=bruto.get("importancia", "Normal"),
                tags=bruto.get("tags", ""),
                status=StatusAula.GRAVANDO.value,
                continuacao_de=bruto.get("continuacao_de"),
            )
            pasta_bruta = dados.get("pasta")
            if pasta_bruta:
                pasta = Path(pasta_bruta)
                pasta.mkdir(parents=True, exist_ok=True)
            else:
                pasta = self.storage.preparar_pasta(aula)
            aula.caminho_audio = str(pasta / "audio.wav")
            aula.caminho_transcricao = str(pasta / "transcricao.txt")

            caminho_parcial = obter_diretorio_autosave() / "audio_parcial.wav"
            pcm_bruto = ler_protegido(caminho_parcial)
            pcm = ler_pcm_wav_bytes(pcm_bruto) if pcm_bruto is not None else b""
            texto = str(dados.get("texto", ""))
            marcadores = [Marcador.from_dict(item) for item in dados.get("marcadores", [])]
            segmentos = [Segmento.from_dict(item) for item in dados.get("segmentos", [])]
            trechos = [TrechoCaptura.from_dict(item) for item in dados.get("trechos", [])]

            with self._lock:
                if self._snapshot.estado in ESTADOS_ATIVOS:
                    return False
                tempo_inicial = len(pcm) / (SAMPLE_RATE * 2)
                recorder, worker = self._iniciar_recorder(pcm, tempo_inicial)
                self._aula = aula
                self._pasta = pasta
                self._sufixo_pasta = str(dados.get("sufixo_pasta", ""))
                self._tempo_inicial = tempo_inicial
                self._recorder = recorder
                self._worker = worker
                self._marcadores = marcadores
                self._texto_rt = [texto] if texto.strip() else []
                self._segmentos_rt = segmentos
                self._trechos = trechos or [self._trecho_inicial(aula)]
                self._descartar_resultados = False
                self._snapshot = RecordingSnapshot(
                    estado=StatusAula.GRAVANDO.value,
                    texto=texto,
                    segmentos=segmentos,
                    mensagem="Sessão recuperada. Continuando a gravação.",
                )
                self._ultimo_autosave = time.monotonic()
            return True
        except Exception:
            return False
