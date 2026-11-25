"""Janela do Skriv: o HTML do mockup roda em um webview local.

O arquivo `src/ui/web/mockup.html` é a interface. `ApiBridge` expõe a
`SkrivAPI` para o JavaScript; gravação, banco e transcrição continuam iguais.
Minimizar vai para a barra de tarefas e a gravação segue em segundo plano.
O X fecha e salva o estado atual.
"""

from __future__ import annotations

import sys
from pathlib import Path

import webview

from ..core.api import SkrivAPI
from ..utils import preferencias
from ..utils.paths import DISPLAY_NAME, garantir_diretorios
from .bridge import ApiBridge
from .js_api import JSApi

LARGURA_MINIMA = 520
ALTURA_MINIMA = 400


def _caminho_web() -> Path:
    """Encontra o HTML tanto no código-fonte quanto dentro do .exe."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "src" / "ui" / "web" / "mockup.html"
    return Path(__file__).resolve().parent / "web" / "mockup.html"


class RakTarksApp:
    """Shell legado mantido; `SkrivApp` é o nome público usado por main.py."""

    def __init__(self) -> None:
        garantir_diretorios()
        self.api = SkrivAPI()
        self.database = self.api.database
        self.repository = self.api.repository
        self.bridge = ApiBridge(self.api)

        html = _caminho_web()
        if not html.exists():
            raise FileNotFoundError(f"Interface não encontrada: {html}")

        salvo = preferencias.carregar()
        largura = self._dimensao(salvo, "janela_largura", 1300, LARGURA_MINIMA)
        altura = self._dimensao(salvo, "janela_altura", 840, ALTURA_MINIMA)
        tema = salvo.get("tema", "light")
        cor_fundo = "#262624" if tema == "dark" else "#faf9f5"

        self.window = webview.create_window(
            DISPLAY_NAME,
            url=html.resolve().as_uri(),
            # JSApi é uma allowlist: expor o bridge diretamente permitiria ao
            # JS alcançar `api.storage`, `api.exportar(destino)` etc.
            js_api=JSApi(self.bridge),
            width=largura,
            height=altura,
            min_size=(LARGURA_MINIMA, ALTURA_MINIMA),
            resizable=True,
            background_color=cor_fundo,
        )
        # events.resized roda em thread secundária; o tamanho é salvo no X,
        # que executa na thread da interface e pode consultar WindowState.
        self.window.events.closing += self._ao_fechar

    @staticmethod
    def _dimensao(salvo: dict, chave: str, padrao: int, minimo: int) -> int:
        try:
            valor = int(salvo.get(chave, padrao))
        except (TypeError, ValueError):
            return padrao
        return max(minimo, min(valor, 4096))

    def _salvar_tamanho(self, largura: int, altura: int) -> None:
        try:
            preferencias.salvar(
                janela_largura=max(LARGURA_MINIMA, int(largura)),
                janela_altura=max(ALTURA_MINIMA, int(altura)),
            )
        except (TypeError, ValueError, OSError):
            pass

    def _janela_normal(self) -> bool:
        """Ignora dimensões de maximize/minimize ao lembrar o tamanho."""
        try:
            estado = self.window.native.WindowState
        except Exception:
            return True
        try:
            return int(estado) == 0  # FormWindowState.Normal
        except (TypeError, ValueError):
            return str(estado) == "Normal"

    def _ao_fechar(self) -> bool:
        """O X encerra e salva o estado (inclusive AutoSave se estiver gravando)."""
        if self._janela_normal():
            try:
                self._salvar_tamanho(self.window.width, self.window.height)
            except Exception:
                pass
        self.bridge.fechar()
        return True

    def mainloop(self) -> None:
        webview.start(debug=False)


SkrivApp = RakTarksApp

__all__ = ["SkrivApp", "RakTarksApp"]
