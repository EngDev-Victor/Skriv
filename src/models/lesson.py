"""Modelos de domínio do Skriv."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .enums import Importancia, StatusAula, TipoAula


def _timestamp(segundos: float) -> str:
    total = max(0, int(segundos))
    horas, resto = divmod(total, 3600)
    minutos, segs = divmod(resto, 60)
    return f"{horas:02d}:{minutos:02d}:{segs:02d}"


@dataclass
class Segmento:
    """Trecho da transcrição com posição no áudio (em segundos)."""

    inicio: float
    fim: float
    texto: str

    def to_dict(self) -> dict[str, Any]:
        return {"inicio": round(self.inicio, 2), "fim": round(self.fim, 2), "texto": self.texto}

    @staticmethod
    def from_dict(dados: dict[str, Any]) -> "Segmento":
        return Segmento(
            inicio=float(dados.get("inicio", 0.0)),
            fim=float(dados.get("fim", 0.0)),
            texto=str(dados.get("texto", "")),
        )


@dataclass
class TrechoCaptura:
    """Parte de uma sessão de gravação, com contexto acadêmico próprio.

    `fim=None` significa que o trecho ainda está aberto (é o atual).
    """

    inicio: float
    fim: float | None = None
    periodo: str = ""
    materia: str = ""
    assunto: str = ""
    professor: str = ""
    tags: str = ""

    @property
    def aberto(self) -> bool:
        return self.fim is None

    def to_dict(self) -> dict[str, Any]:
        return {
            "inicio": round(self.inicio, 2),
            "fim": round(self.fim, 2) if self.fim is not None else None,
            "periodo": self.periodo,
            "materia": self.materia,
            "assunto": self.assunto,
            "professor": self.professor,
            "tags": self.tags,
        }

    @staticmethod
    def from_dict(dados: dict[str, Any]) -> "TrechoCaptura":
        fim = dados.get("fim")
        return TrechoCaptura(
            inicio=float(dados.get("inicio", 0.0)),
            fim=float(fim) if fim is not None else None,
            periodo=str(dados.get("periodo", "")),
            materia=str(dados.get("materia", "")),
            assunto=str(dados.get("assunto", "")),
            professor=str(dados.get("professor", "")),
            tags=str(dados.get("tags", "")),
        )


@dataclass
class Marcador:
    """Marcação rápida feita durante a gravação."""

    timestamp: float
    tipo: str
    texto: str = ""
    contexto: str = ""

    @property
    def rotulo(self) -> str:
        return f"[{_timestamp(self.timestamp)}] {self.tipo}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": round(self.timestamp, 2),
            "tipo": self.tipo,
            "texto": self.texto,
            "contexto": self.contexto,
        }

    @staticmethod
    def from_dict(dados: dict[str, Any]) -> "Marcador":
        return Marcador(
            timestamp=float(dados.get("timestamp", 0.0)),
            tipo=str(dados.get("tipo", "")),
            texto=str(dados.get("texto", "")),
            contexto=str(dados.get("contexto", "")),
        )


@dataclass
class Lesson:
    """Uma aula gravada e suas informações acadêmicas."""

    periodo: str
    materia: str
    assunto: str
    professor: str = ""
    data_inicio: datetime = field(default_factory=datetime.now)
    duracao_segundos: float = 0.0
    tipo: str = TipoAula.AULA.value
    importancia: str = Importancia.NORMAL.value
    caminho_audio: str = ""
    caminho_transcricao: str = ""
    conteudo: str = ""
    tags: str = ""
    status: str = StatusAula.FINALIZADA.value
    marcadores: list[Marcador] = field(default_factory=list)
    segmentos: list[Segmento] = field(default_factory=list)
    continuacao_de: int | None = None
    id: int | None = None

    @property
    def titulo(self) -> str:
        return f"{self.materia} — {self.assunto}"

    @property
    def duracao_formatada(self) -> str:
        return _timestamp(self.duracao_segundos)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "periodo": self.periodo,
            "materia": self.materia,
            "assunto": self.assunto,
            "professor": self.professor,
            "data_inicio": self.data_inicio.isoformat(),
            "duracao_segundos": round(self.duracao_segundos, 2),
            "tipo": self.tipo,
            "importancia": self.importancia,
            "caminho_audio": self.caminho_audio,
            "caminho_transcricao": self.caminho_transcricao,
            "tags": self.tags,
            "status": self.status,
            "continuacao_de": self.continuacao_de,
            "marcadores": [m.to_dict() for m in self.marcadores],
        }
