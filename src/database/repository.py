"""Acesso a dados: CRUD, filtros, busca e estatísticas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from ..models.lesson import Lesson, Marcador, Segmento
from .connection import Database, normcase

COLUNAS_PERMITIDAS = {"periodo", "materia", "assunto", "professor", "tipo", "importancia", "status"}


@dataclass
class FiltroHistorico:
    periodo: str = ""
    materia: str = ""
    assunto: str = ""
    professor: str = ""
    tipo: str = ""
    data_inicio: str = ""
    data_fim: str = ""
    apenas_importantes: bool = False


@dataclass
class ResultadoBusca:
    aula_id: int
    periodo: str
    materia: str
    assunto: str
    data_inicio: str
    timestamp: float
    trecho: str


class LessonRepository:
    def __init__(self, database: Database | None = None) -> None:
        self.db = database or Database()

    # ------------------------------------------------------------------ helpers
    def _carregar_relacionamentos(self, conn: Any, aula_id: int) -> tuple[list[Marcador], list[Segmento]]:
        marcadores = [
            Marcador.from_dict(dict(linha))
            for linha in conn.execute(
                "SELECT timestamp, tipo, texto, contexto FROM marcadores WHERE aula_id = ? ORDER BY timestamp",
                (aula_id,),
            )
        ]
        segmentos = [
            Segmento.from_dict(
                {"inicio": linha["timestamp"], "fim": linha["timestamp"], "texto": linha["texto"]}
            )
            for linha in conn.execute(
                "SELECT timestamp, texto FROM segmentos WHERE aula_id = ? ORDER BY timestamp",
                (aula_id,),
            )
        ]
        return marcadores, segmentos

    def _linha_para_aula(self, conn: Any, linha: Any) -> Lesson:
        marcadores, segmentos = self._carregar_relacionamentos(conn, linha["id"])
        return Lesson(
            id=linha["id"],
            periodo=linha["periodo"],
            materia=linha["materia"],
            assunto=linha["assunto"],
            professor=linha["professor"],
            data_inicio=datetime.fromisoformat(linha["data_inicio"]),
            duracao_segundos=linha["duracao_segundos"],
            tipo=linha["tipo"],
            importancia=linha["importancia"],
            caminho_audio=linha["caminho_audio"],
            caminho_transcricao=linha["caminho_transcricao"],
            conteudo=linha["conteudo"],
            tags=linha["tags"],
            status=linha["status"],
            continuacao_de=linha["continuacao_de"] if "continuacao_de" in linha.keys() else None,
            marcadores=marcadores,
            segmentos=segmentos,
        )

    def _sincronizar_taxonomia(self, conn: Any, aula: Lesson) -> None:
        conn.execute("INSERT OR IGNORE INTO periodos (nome) VALUES (?)", (aula.periodo,))
        periodo_id = conn.execute("SELECT id FROM periodos WHERE nome = ?", (aula.periodo,)).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO materias (periodo_id, nome) VALUES (?, ?)",
            (periodo_id, aula.materia),
        )
        materia_id = conn.execute(
            "SELECT id FROM materias WHERE periodo_id = ? AND nome = ?", (periodo_id, aula.materia)
        ).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO assuntos (materia_id, nome) VALUES (?, ?)",
            (materia_id, aula.assunto),
        )
        if aula.professor:
            conn.execute("INSERT OR IGNORE INTO professores (nome) VALUES (?)", (aula.professor,))

    # --------------------------------------------------------------------- CRUD
    def criar_aula(self, aula: Lesson) -> int:
        with self.db.conectar() as conn:
            self._sincronizar_taxonomia(conn, aula)
            cursor = conn.execute(
                """
                INSERT INTO aulas
                    (periodo, materia, assunto, professor, data_inicio, duracao_segundos,
                     tipo, importancia, caminho_audio, caminho_transcricao, conteudo,
                     tags, status, continuacao_de)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aula.periodo,
                    aula.materia,
                    aula.assunto,
                    aula.professor,
                    aula.data_inicio.isoformat(),
                    aula.duracao_segundos,
                    aula.tipo,
                    aula.importancia,
                    aula.caminho_audio,
                    aula.caminho_transcricao,
                    aula.conteudo,
                    aula.tags,
                    aula.status,
                    aula.continuacao_de,
                ),
            )
            aula_id = int(cursor.lastrowid)
            self._salvar_relacionamentos(conn, aula_id, aula)
            return aula_id

    def _salvar_relacionamentos(self, conn: Any, aula_id: int, aula: Lesson) -> None:
        conn.execute("DELETE FROM marcadores WHERE aula_id = ?", (aula_id,))
        conn.execute("DELETE FROM segmentos WHERE aula_id = ?", (aula_id,))
        conn.executemany(
            "INSERT INTO marcadores (aula_id, timestamp, tipo, texto, contexto) VALUES (?, ?, ?, ?, ?)",
            [
                (aula_id, m.timestamp, m.tipo, m.texto, m.contexto)
                for m in aula.marcadores
            ],
        )
        conn.executemany(
            "INSERT INTO segmentos (aula_id, timestamp, texto) VALUES (?, ?, ?)",
            [(aula_id, s.inicio, s.texto) for s in aula.segmentos],
        )

    def atualizar_aula(self, aula: Lesson) -> None:
        if aula.id is None:
            raise ValueError("Não é possível atualizar uma aula sem id.")
        with self.db.conectar() as conn:
            conn.execute(
                """
                UPDATE aulas SET
                    periodo = ?, materia = ?, assunto = ?, professor = ?, data_inicio = ?,
                    duracao_segundos = ?, tipo = ?, importancia = ?, caminho_audio = ?,
                    caminho_transcricao = ?, conteudo = ?, tags = ?, status = ?,
                    continuacao_de = ?
                WHERE id = ?
                """,
                (
                    aula.periodo,
                    aula.materia,
                    aula.assunto,
                    aula.professor,
                    aula.data_inicio.isoformat(),
                    aula.duracao_segundos,
                    aula.tipo,
                    aula.importancia,
                    aula.caminho_audio,
                    aula.caminho_transcricao,
                    aula.conteudo,
                    aula.tags,
                    aula.status,
                    aula.continuacao_de,
                    aula.id,
                ),
            )
            self._salvar_relacionamentos(conn, aula.id, aula)

    def obter_aula(self, aula_id: int) -> Lesson | None:
        with self.db.conectar() as conn:
            linha = conn.execute("SELECT * FROM aulas WHERE id = ?", (aula_id,)).fetchone()
            return self._linha_para_aula(conn, linha) if linha else None

    def excluir_aula(self, aula_id: int) -> None:
        """Exclui apenas o registro; os arquivos em Dados/ são preservados."""
        with self.db.conectar() as conn:
            conn.execute("DELETE FROM aulas WHERE id = ?", (aula_id,))

    # ------------------------------------------------------------------- listas
    def listar(self, filtros: FiltroHistorico | None = None) -> list[Lesson]:
        filtros = filtros or FiltroHistorico()
        condicoes: list[str] = []
        parametros: list[Any] = []
        campos = (
            ("periodo", filtros.periodo),
            ("materia", filtros.materia),
            ("assunto", filtros.assunto),
            ("professor", filtros.professor),
            ("tipo", filtros.tipo),
        )
        for coluna, valor in campos:
            if valor:
                condicoes.append(f"{coluna} = ?")
                parametros.append(valor)
        if filtros.data_inicio:
            condicoes.append("date(data_inicio) >= date(?)")
            parametros.append(filtros.data_inicio)
        if filtros.data_fim:
            condicoes.append("date(data_inicio) <= date(?)")
            parametros.append(filtros.data_fim)
        if filtros.apenas_importantes:
            condicoes.append("importancia IN ('Importante', 'Cai na Prova')")
        where = f"WHERE {' AND '.join(condicoes)}" if condicoes else ""
        with self.db.conectar() as conn:
            linhas = conn.execute(
                f"SELECT * FROM aulas {where} ORDER BY data_inicio DESC", parametros
            ).fetchall()
            return [self._linha_para_aula(conn, linha) for linha in linhas]

    def listar_recentes(self, limite: int = 8, tipo: str = "") -> list[Lesson]:
        """Aulas mais recentes, usadas pela lateral e pela continuação."""
        with self.db.conectar() as conn:
            if tipo:
                linhas = conn.execute(
                    "SELECT * FROM aulas WHERE tipo = ? ORDER BY data_inicio DESC LIMIT ?",
                    (tipo, limite),
                ).fetchall()
            else:
                linhas = conn.execute(
                    "SELECT * FROM aulas ORDER BY data_inicio DESC LIMIT ?", (limite,)
                ).fetchall()
            return [self._linha_para_aula(conn, linha) for linha in linhas]

    def listar_valores(self, coluna: str) -> list[str]:
        if coluna not in COLUNAS_PERMITIDAS:
            raise ValueError(f"Coluna não permitida: {coluna}")
        with self.db.conectar() as conn:
            return [
                linha[0]
                for linha in conn.execute(
                    f"SELECT DISTINCT {coluna} FROM aulas WHERE {coluna} <> '' ORDER BY {coluna}"
                )
            ]

    # -------------------------------------------------------------------- busca
    def buscar(self, termo: str, limite: int = 200) -> list[ResultadoBusca]:
        termo = termo.strip()
        if not termo:
            return []
        # `%` e `_` são curingas do LIKE; sem escape, buscar "%" devolve tudo.
        seguro = normcase(termo).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{seguro}%"
        with self.db.conectar() as conn:
            linhas = conn.execute(
                """
                SELECT a.id, a.periodo, a.materia, a.assunto, a.data_inicio,
                       s.timestamp AS ts, s.texto AS trecho
                FROM segmentos s JOIN aulas a ON a.id = s.aula_id
                WHERE NORMCASE(s.texto) LIKE ? ESCAPE '\\'
                UNION ALL
                SELECT a.id, a.periodo, a.materia, a.assunto, a.data_inicio,
                       0.0 AS ts, a.conteudo AS trecho
                FROM aulas a
                WHERE NORMCASE(a.conteudo) LIKE ? ESCAPE '\\'
                  AND NOT EXISTS (
                      SELECT 1 FROM segmentos s
                      WHERE s.aula_id = a.id AND NORMCASE(s.texto) LIKE ? ESCAPE '\\'
                  )
                ORDER BY data_inicio DESC, ts ASC
                LIMIT ?
                """,
                (like, like, like, limite),
            ).fetchall()
            return [
                ResultadoBusca(
                    aula_id=linha["id"],
                    periodo=linha["periodo"],
                    materia=linha["materia"],
                    assunto=linha["assunto"],
                    data_inicio=linha["data_inicio"],
                    timestamp=linha["ts"],
                    trecho=self._destacar(linha["trecho"], termo),
                )
                for linha in linhas
            ]

    @staticmethod
    def _destacar(texto: str, termo: str, raio: int = 90) -> str:
        """Destaca a ocorrência ignorando acentos/caixa, preservando índices do original."""
        texto = " ".join(str(texto).split())
        alvo = normcase(termo)
        indice = normcase(texto).find(alvo)
        if not alvo or indice < 0:
            return texto[: raio * 2]

        # Mapeia cada posição normalizada para a posição correspondente no texto original.
        mapa: list[int] = []
        for posicao, caractere in enumerate(texto):
            mapa.extend([posicao] * len(normcase(caractere)))
        mapa.append(len(texto))

        inicio_original = mapa[indice]
        fim_original = mapa[min(indice + len(alvo), len(mapa) - 1)]
        inicio = max(0, inicio_original - raio)
        fim = min(len(texto), fim_original + raio)
        trecho = texto[inicio:fim]
        return f"{'…' if inicio else ''}{trecho}{'…' if fim < len(texto) else ''}"

    # -------------------------------------------------------------- estatísticas
    def estatisticas(self) -> dict[str, Any]:
        with self.db.conectar() as conn:
            total = conn.execute(
                "SELECT COUNT(*) AS aulas, COALESCE(SUM(duracao_segundos), 0) AS segundos "
                "FROM aulas WHERE status <> 'gravando'"
            ).fetchone()
            por_materia = conn.execute(
                "SELECT materia, SUM(duracao_segundos) AS segundos, COUNT(*) AS aulas "
                "FROM aulas GROUP BY materia ORDER BY segundos DESC LIMIT 10"
            ).fetchall()
            top_assuntos = conn.execute(
                "SELECT assunto, COUNT(*) AS quantidade FROM aulas "
                "GROUP BY assunto ORDER BY quantidade DESC LIMIT 10"
            ).fetchall()
            return {
                "aulas": int(total["aulas"]),
                "segundos": float(total["segundos"]),
                "materias": len(conn.execute("SELECT DISTINCT materia FROM aulas").fetchall()),
                "periodos": len(conn.execute("SELECT DISTINCT periodo FROM aulas").fetchall()),
                "por_materia": [(linha["materia"], float(linha["segundos"]), int(linha["aulas"])) for linha in por_materia],
                "top_assuntos": [(linha["assunto"], int(linha["quantidade"])) for linha in top_assuntos],
            }
