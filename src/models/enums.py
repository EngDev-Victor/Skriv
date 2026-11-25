"""Enumerações usadas em todo o Skriv."""

from enum import Enum


class TipoAula(str, Enum):
    AULA = "Aula"
    SEMINARIO = "Seminário"
    TRABALHO_GRUPO = "Trabalho em grupo"
    ORIENTACAO = "Orientação"
    REUNIAO = "Reunião"
    ANOTACAO = "Anotação"

    @classmethod
    def valores(cls) -> list[str]:
        return [item.value for item in cls]


class Importancia(str, Enum):
    NORMAL = "Normal"
    IMPORTANTE = "Importante"
    CAI_NA_PROVA = "Cai na Prova"

    @classmethod
    def valores(cls) -> list[str]:
        return [item.value for item in cls]


class StatusAula(str, Enum):
    GRAVANDO = "gravando"
    PAUSADO = "pausado"
    FINALIZADA = "finalizada"
    RECUPERADA = "recuperada"


class TipoMarcador(str, Enum):
    IMPORTANTE = "Importante"
    DUVIDA = "Dúvida"
    CAI_NA_PROVA = "Cai na Prova"
    REVISAR = "Revisar"

    @classmethod
    def valores(cls) -> list[str]:
        return [item.value for item in cls]


EMOJIS_MARCADOR = {
    TipoMarcador.IMPORTANTE.value: "⭐",
    TipoMarcador.DUVIDA.value: "❓",
    TipoMarcador.CAI_NA_PROVA.value: "📚",
    TipoMarcador.REVISAR.value: "📝",
}
