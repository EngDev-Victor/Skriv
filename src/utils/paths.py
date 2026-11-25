"""Resolução de caminhos e higienização de nomes de pasta (Windows)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

# Nome mostrado ao usuário. O nome da pasta de dados permanece "RakTarks"
# para preservar gravações já existentes em %USERPROFILE%\RakTarks\.
DISPLAY_NAME = "Skriv"
APP_NAME = "RakTarks"
CARACTERES_INVALIDOS = '<>:"/\\|?*'
NOMES_RESERVADOS = (
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def obter_diretorio_app() -> Path:
    return Path.home() / APP_NAME


def obter_diretorio_dados() -> Path:
    return obter_diretorio_app() / "Dados"


def obter_caminho_banco() -> Path:
    return obter_diretorio_app() / "raktarks.db"


def obter_diretorio_autosave() -> Path:
    return obter_diretorio_app() / ".autosave"


def garantir_diretorios() -> None:
    for diretorio in (obter_diretorio_app(), obter_diretorio_dados(), obter_diretorio_autosave()):
        diretorio.mkdir(parents=True, exist_ok=True)


def sanitizar(nome: str, padrao: str = "Sem nome") -> str:
    """Remove caracteres inválidos em nomes de arquivo no Windows."""
    limpo = "".join(
        caractere
        for caractere in str(nome).strip()
        if caractere not in CARACTERES_INVALIDOS and ord(caractere) >= 32
    )
    limpo = limpo.strip(" .")[:80]
    if not limpo:
        return padrao
    if limpo.split(".")[0].strip().upper() in NOMES_RESERVADOS:
        limpo = f"_{limpo}"
    return limpo


def caminho_aula(
    periodo: str,
    materia: str,
    assunto: str,
    data_inicio: datetime | None = None,
    sufixo: str = "",
) -> Path:
    """Monta: Dados/<Período>/<Matéria>/<Assunto>/Aula_YYYY-MM-DD_HH-MM[_sufixo]/."""
    from .time_utils import nome_arquivo_data

    data_inicio = data_inicio or datetime.now()
    nome = f"Aula_{nome_arquivo_data(data_inicio)}"
    if sufixo:
        nome += f"_{sanitizar(sufixo, 'parte')}"
    return (
        obter_diretorio_dados()
        / sanitizar(periodo, "Período")
        / sanitizar(materia, "Matéria")
        / sanitizar(assunto, "Assunto")
        / nome
    )


def caminho_relativo(caminho: str | Path) -> str:
    """Caminho amigável para exibição/exports."""
    try:
        return str(Path(caminho).relative_to(obter_diretorio_app()))
    except (ValueError, TypeError):
        return str(caminho)
