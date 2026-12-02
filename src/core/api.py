"""Fachada estável usada pela interface.

Um futuro front-end (web/celular) só precisa conhecer esta classe: a lógica de
gravação, banco, busca e exportação permanece exatamente a mesma.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..database.connection import Database
from ..database.repository import FiltroHistorico, LessonRepository, ResultadoBusca
from ..models.lesson import Lesson, Marcador, Segmento, TrechoCaptura
from ..services.audio_player import AudioPlayer
from ..services.export_service import ExportService
from ..services.recording_service import (
    RecordingSnapshot,
    RecordingService,
    ResultadoFinalizacao,
)
from ..services.storage_service import StorageService
from ..transcription.engine import WhisperEngine
from ..utils import preferencias


class SkrivAPI:
    def __init__(self, database: Database | None = None, engine: WhisperEngine | None = None) -> None:
        self.database = database or Database()
        self.repository = LessonRepository(self.database)
        self.storage = StorageService()
        trans = preferencias.obter("transcricao", {})
        trans = trans if isinstance(trans, dict) else {}
        self.engine = engine or WhisperEngine(
            tamanho=str(trans.get("modelo") or "small"),
            dispositivo=str(trans.get("dispositivo") or "cpu"),
            tipo_calculo=str(trans.get("compute_type") or "int8"),
        )
        self.recording = RecordingService(self.repository, self.engine, self.storage)
        self.export = ExportService()
        self.player = AudioPlayer()

    # ------------------------------------------------------- aliases legados
    @property
    def recording_service(self) -> RecordingService:
        return self.recording

    @property
    def export_service(self) -> ExportService:
        return self.export

    # ------------------------------------------------------------- gravação
    @property
    def snapshot(self) -> RecordingSnapshot:
        return self.recording.snapshot

    @property
    def finalizacao_em_andamento(self) -> bool:
        return self.recording.finalizacao_em_andamento

    def aguardar_finalizacao(self, timeout: float = 180.0) -> None:
        self.recording.aguardar_finalizacao(timeout)

    def definir_dispositivo(self, indice: int | None) -> None:
        """Escolhe o índice do microfone usado na próxima gravação."""
        self.recording.definir_dispositivo(indice)

    def iniciar_gravacao(self, aula: Lesson) -> None:
        self.recording.iniciar(aula)

    def pausar(self) -> None:
        self.recording.pausar()

    def retomar(self) -> None:
        self.recording.retomar()

    def finalizar_async(
        self,
        ao_concluir: Callable[[ResultadoFinalizacao | None, str | None], None] | None = None,
    ) -> None:
        self.recording.finalizar_async(ao_concluir)

    def adicionar_marcador(self, tipo: str, texto: str = "") -> Marcador | None:
        return self.recording.adicionar_marcador(tipo, texto)

    def dividir_trecho(self, contexto: dict[str, str]) -> TrechoCaptura | None:
        """Separa o trecho atual da gravação, mantendo a mesma sessão."""
        return self.recording.dividir_trecho(contexto)

    def definir_contexto_trecho(self, contexto: dict[str, str]) -> None:
        """Ajusta o contexto do trecho aberto sem dividir a gravação."""
        self.recording.definir_contexto_trecho(contexto)

    def preparar_continuacao(self, aula: Lesson) -> Lesson:
        """Inicia uma nova aula-continuação sem alterar a original."""
        return self.recording.preparar_continuacao(aula)

    def definir_mensagem(self, mensagem: str) -> None:
        self.recording.definir_mensagem(mensagem)

    def limpar_mensagem(self) -> None:
        self.recording.limpar_mensagem()

    # ------------------------------------------------------------- autosave
    def verificar_autosave(self) -> None:
        self.recording.verificar_autosave()

    def salvar_autosave(self, forcar: bool = False) -> None:
        self.recording.salvar_autosave(force=forcar)

    def sessao_pendente(self) -> bool:
        return self.recording.sessao_pendente()

    def recuperar_sessao(self) -> bool:
        return self.recording.recuperar_sessao()

    def descartar_sessao(self) -> None:
        self.recording.descartar_sessao()

    # ----------------------------------------------------------------- dados
    def listar_aulas(self, filtros: FiltroHistorico | None = None) -> list[Lesson]:
        return self.repository.listar(filtros)

    def obter_aula(self, aula_id: int) -> Lesson | None:
        return self.repository.obter_aula(aula_id)

    def excluir_aula(self, aula_id: int, apagar_arquivos: bool = False) -> None:
        """Remove o registro; com `apagar_arquivos`, apaga também a pasta da aula."""
        if apagar_arquivos:
            aula = self.repository.obter_aula(aula_id)
            if aula is None:
                raise ValueError("Aula não encontrada.")
            self.storage.remover_pasta_aula(aula)
        self.repository.excluir_aula(aula_id)

    def excluir_definitivamente(self, aula_id: int) -> None:
        """Exclusão irreversível: banco + WAV/transcrição/metadados em Dados/."""
        self.excluir_aula(aula_id, apagar_arquivos=True)

    def listar_recentes(self, limite: int = 8, tipo: str = "") -> list[Lesson]:
        return self.repository.listar_recentes(limite, tipo)

    def listar_por_tipo(self, tipo: str = "", limite: int = 8) -> list[Lesson]:
        """Atalho usado pela barra lateral para filtrar por categoria."""
        return self.repository.listar_recentes(limite, tipo)

    def listar_valores(self, coluna: str) -> list[str]:
        return self.repository.listar_valores(coluna)

    def buscar(self, termo: str) -> list[ResultadoBusca]:
        return self.repository.buscar(termo)

    def salvar_transcricao(self, aula: Lesson, segmentos: list[Segmento]) -> None:
        """Persiste correções manuais no banco e nos arquivos da aula."""
        if aula.id is None:
            raise ValueError("Não é possível salvar a transcrição de uma aula não salva.")
        aula.segmentos = list(segmentos)
        aula.conteudo = " ".join(s.texto for s in segmentos).strip()
        self.repository.atualizar_aula(aula)
        pasta = Path(aula.caminho_transcricao).parent if aula.caminho_transcricao else None
        if pasta and pasta.exists():
            self.storage.salvar_transcricao(pasta, aula.conteudo, segmentos)

    def estatisticas(self) -> dict:
        return self.repository.estatisticas()

    def exportar(self, aula: Lesson, destino: str | Path, formato: str) -> Path:
        if formato == "txt":
            return self.export.exportar_txt(aula, destino)
        if formato == "pdf":
            return self.export.exportar_pdf(aula, destino)
        raise ValueError(f"Formato não suportado: {formato}")

    def nome_sugerido(self, aula: Lesson) -> str:
        return self.export.nome_sugerido(aula)


__all__ = ["SkrivAPI", "RecordingSnapshot", "ResultadoFinalizacao"]
