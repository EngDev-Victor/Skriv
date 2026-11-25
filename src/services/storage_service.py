"""Persistência em disco da estrutura acadêmica e dos arquivos da aula."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..audio.wav_utils import escrever_wav, ler_pcm_wav
from ..models.lesson import Lesson, Marcador, Segmento
from ..utils.paths import caminho_aula, obter_diretorio_dados


class StorageService:
    def preparar_pasta(
        self, aula: Lesson, sufixo: str = "", unico: bool = False
    ) -> Path:
        """Cria a pasta da aula.

        Com `unico=True`, uma gravação iniciada no mesmo segundo (ou uma retomada
        de pasta antiga) nunca reaproveita um diretório já existente. Na
        finalização dos trechos o comportamento permanece idempotente.
        """
        base = caminho_aula(
            aula.periodo, aula.materia, aula.assunto, aula.data_inicio, sufixo
        )
        pasta = base
        if unico:
            contador = 2
            while pasta.exists():
                pasta = base.with_name(f"{base.name}-{contador}")
                contador += 1
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta

    def remover_pasta_aula(self, aula: Lesson) -> bool:
        """Apaga a pasta da aula, confinada a `Dados/`.

        Os caminhos vêm do banco. Mesmo assim, cada um é resolvido e só é
        apagado se estiver dentro da raiz de dados — um registro adulterado não
        pode apagar arquivos de outra pasta. Devolve `True` se algo foi removido.
        """
        raiz = obter_diretorio_dados().resolve()
        pastas: set[Path] = set()
        for valor in (aula.caminho_audio, aula.caminho_transcricao):
            if not valor:
                continue
            try:
                caminho = Path(valor).resolve()
            except (OSError, ValueError, TypeError):
                continue
            if caminho.is_relative_to(raiz) and caminho.parent != raiz:
                pastas.add(caminho.parent)

        removido = False
        for pasta in sorted(pastas, key=lambda item: len(item.parts), reverse=True):
            try:
                shutil.rmtree(pasta)
                removido = True
            except FileNotFoundError:
                continue
            except OSError as erro:
                raise RuntimeError(f"Não foi possível apagar {pasta.name}: {erro}") from erro
        return removido

    def carregar_pcm(self, aula: Lesson) -> bytes:
        """Lê o áudio de uma aula salva para iniciar uma continuação."""
        if not aula.caminho_audio:
            raise ValueError("A aula não possui arquivo de áudio.")
        return ler_pcm_wav(aula.caminho_audio)

    def salvar_audio(self, pasta: Path, pcm: bytes) -> Path:
        return escrever_wav(pasta / "audio.wav", pcm)

    def salvar_transcricao(self, pasta: Path, conteudo: str, segmentos: list[Segmento]) -> None:
        (pasta / "transcricao.txt").write_text(conteudo, encoding="utf-8")
        dados = [segmento.to_dict() for segmento in segmentos]
        (pasta / "transcricao_segmentos.json").write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def salvar_metadados(self, pasta: Path, aula: Lesson) -> None:
        (pasta / "metadata.json").write_text(
            json.dumps(aula.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def salvar_marcadores(self, pasta: Path, marcadores: list[Marcador]) -> None:
        dados = [marcador.to_dict() for marcador in marcadores]
        (pasta / "marcadores.json").write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def carregar_marcadores(self, pasta: str | Path) -> list[Marcador]:
        caminho = Path(pasta) / "marcadores.json"
        if not caminho.exists():
            return []
        try:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            return [Marcador.from_dict(item) for item in dados]
        except (OSError, ValueError, TypeError):
            return []
