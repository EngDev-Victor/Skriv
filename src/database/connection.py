"""Conexão e esquema do banco SQLite do Skriv."""

from __future__ import annotations

import sqlite3
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..utils.paths import obter_caminho_banco, garantir_diretorios

SCHEMA = """
CREATE TABLE IF NOT EXISTS periodos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS materias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    periodo_id INTEGER NOT NULL,
    nome TEXT NOT NULL,
    UNIQUE (periodo_id, nome),
    FOREIGN KEY (periodo_id) REFERENCES periodos(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS assuntos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    materia_id INTEGER NOT NULL,
    nome TEXT NOT NULL,
    UNIQUE (materia_id, nome),
    FOREIGN KEY (materia_id) REFERENCES materias(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS professores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS aulas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    periodo TEXT NOT NULL,
    materia TEXT NOT NULL,
    assunto TEXT NOT NULL,
    professor TEXT NOT NULL DEFAULT '',
    data_inicio TEXT NOT NULL,
    duracao_segundos REAL NOT NULL DEFAULT 0,
    tipo TEXT NOT NULL,
    importancia TEXT NOT NULL,
    caminho_audio TEXT NOT NULL,
    caminho_transcricao TEXT NOT NULL,
    conteudo TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'finalizada',
    continuacao_de INTEGER,
    criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS marcadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aula_id INTEGER NOT NULL,
    timestamp REAL NOT NULL,
    tipo TEXT NOT NULL,
    texto TEXT NOT NULL DEFAULT '',
    contexto TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (aula_id) REFERENCES aulas(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS segmentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    aula_id INTEGER NOT NULL,
    timestamp REAL NOT NULL,
    texto TEXT NOT NULL,
    FOREIGN KEY (aula_id) REFERENCES aulas(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_aulas_data ON aulas(data_inicio DESC);
CREATE INDEX IF NOT EXISTS idx_aulas_materia ON aulas(materia);
CREATE INDEX IF NOT EXISTS idx_marcadores_aula ON marcadores(aula_id);
CREATE INDEX IF NOT EXISTS idx_segmentos_aula ON segmentos(aula_id);
"""


def normcase(valor: str) -> str:
    """Remove acentos e caixa para buscas em português (AÇÃO == acao)."""
    texto = unicodedata.normalize("NFD", str(valor))
    sem_acento = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return sem_acento.casefold()


class Database:
    """Wrapper fino sobre sqlite3 com inicialização automática do esquema."""

    def __init__(self, caminho: str | Path | None = None) -> None:
        garantir_diretorios()
        self.caminho = Path(caminho) if caminho else obter_caminho_banco()
        self.inicializar()

    @contextmanager
    def conectar(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.caminho), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.create_function("NORMCASE", 1, normcase, deterministic=True)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def inicializar(self) -> None:
        with self.conectar() as conn:
            conn.executescript(SCHEMA)
            # Bancos criados antes da versão com continuações recebem a coluna.
            colunas = {linha["name"] for linha in conn.execute("PRAGMA table_info(aulas)")}
            if "continuacao_de" not in colunas:
                conn.execute("ALTER TABLE aulas ADD COLUMN continuacao_de INTEGER")
