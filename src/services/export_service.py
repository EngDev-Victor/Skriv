"""Exportação de aulas em TXT e PDF."""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from ..models.lesson import Lesson
from ..utils.paths import sanitizar
from ..utils.time_utils import data_para_texto, formatar_tempo


class ExportService:
    def nome_sugerido(self, aula: Lesson) -> str:
        data = aula.data_inicio.strftime("%Y-%m-%d")
        return sanitizar(f"{aula.materia}_{aula.assunto}_{data}", "skriv_aula")

    def conteudo_txt(self, aula: Lesson) -> str:
        linhas = [
            "=" * 60,
            "SKRIV — REGISTRO DE AULA",
            "=" * 60,
            f"Período:    {aula.periodo}",
            f"Matéria:    {aula.materia}",
            f"Assunto:    {aula.assunto}",
            f"Professor:  {aula.professor or '-'}",
            f"Data:       {data_para_texto(aula.data_inicio.isoformat())}",
            f"Duração:    {formatar_tempo(aula.duracao_segundos)}",
            f"Tipo:       {aula.tipo}",
            f"Importância: {aula.importancia}",
            f"Tags:       {aula.tags or '-'}",
            "",
        ]
        if aula.marcadores:
            linhas.append("MARCADORES")
            linhas.append("-" * 60)
            for marcador in aula.marcadores:
                linhas.append(f"[{formatar_tempo(marcador.timestamp)}] {marcador.tipo}")
                if marcador.texto:
                    linhas.append(f"    {marcador.texto}")
                if marcador.contexto:
                    linhas.append(f"    Contexto: … {marcador.contexto}")
            linhas.append("")
        linhas.append("TRANSCRIÇÃO")
        linhas.append("-" * 60)
        linhas.append(aula.conteudo.strip() or "(sem transcrição)")
        return "\n".join(linhas) + "\n"

    def exportar_txt(self, aula: Lesson, destino: str | Path) -> Path:
        caminho = Path(destino)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(self.conteudo_txt(aula), encoding="utf-8")
        return caminho

    def exportar_pdf(self, aula: Lesson, destino: str | Path) -> Path:
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import cm
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
        except ImportError as erro:  # pragma: no cover - dependência externa
            raise RuntimeError("reportlab não está instalado. Execute: pip install reportlab") from erro

        caminho = Path(destino)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        estilos = getSampleStyleSheet()
        normal = estilos["Normal"]
        titulo = estilos["Title"]
        subtitulo = estilos["Heading2"]
        elementos: list = [
            Paragraph("Skriv — Registro de Aula", titulo),
            Spacer(1, 0.4 * cm),
        ]
        metadados = [
            ("Período", aula.periodo),
            ("Matéria", aula.materia),
            ("Assunto", aula.assunto),
            ("Professor", aula.professor or "-"),
            ("Data", data_para_texto(aula.data_inicio.isoformat())),
            ("Duração", formatar_tempo(aula.duracao_segundos)),
            ("Tipo", aula.tipo),
            ("Importância", aula.importancia),
            ("Tags", aula.tags or "-"),
        ]
        for rotulo, valor in metadados:
            elementos.append(
                Paragraph(f"<b>{escape(rotulo)}:</b> {escape(str(valor))}", normal)
            )
        elementos.append(Spacer(1, 0.4 * cm))

        if aula.marcadores:
            elementos.append(Paragraph("Marcadores", subtitulo))
            for marcador in aula.marcadores:
                texto = f"[{formatar_tempo(marcador.timestamp)}] <b>{escape(marcador.tipo)}</b>"
                if marcador.texto:
                    texto += f" — {escape(marcador.texto)}"
                elementos.append(Paragraph(texto, normal))
                if marcador.contexto:
                    elementos.append(
                        Paragraph(f"<i>Contexto: … {escape(marcador.contexto)}</i>", normal)
                    )
            elementos.append(Spacer(1, 0.4 * cm))

        elementos.append(Paragraph("Transcrição", subtitulo))
        conteudo = aula.conteudo.strip() or "(sem transcrição)"
        for paragrafo in conteudo.splitlines():
            if paragrafo.strip():
                elementos.append(Paragraph(escape(paragrafo.strip()), normal))

        SimpleDocTemplate(
            str(caminho),
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
            title=f"Skriv - {aula.titulo}",
        ).build(elementos)
        return caminho
