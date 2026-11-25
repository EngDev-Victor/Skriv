"""Utilitários de tempo e formatação."""

from __future__ import annotations

from datetime import datetime


def formatar_tempo(segundos: float) -> str:
    """Retorna HH:MM:SS a partir de segundos."""
    total = max(0, int(segundos))
    horas, resto = divmod(total, 3600)
    minutos, segs = divmod(resto, 60)
    return f"{horas:02d}:{minutos:02d}:{segs:02d}"


def formatar_timestamp(segundos: float) -> str:
    """Retorna [HH:MM:SS] para uso em marcadores e transcrição."""
    return f"[{formatar_tempo(segundos)}]"


def nome_arquivo_data(momento: datetime | None = None) -> str:
    """YYYY-MM-DD_HH-MM-SS, usado no nome da pasta da aula."""
    momento = momento or datetime.now()
    return momento.strftime("%Y-%m-%d_%H-%M-%S")


def data_para_texto(valor: str) -> str:
    """Converte ISO string para dd/mm/aaaa às HH:MM."""
    try:
        return datetime.fromisoformat(valor).strftime("%d/%m/%Y às %H:%M")
    except (TypeError, ValueError):
        return valor
