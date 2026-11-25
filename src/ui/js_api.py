"""Superfície mínima da API Python exposta ao JavaScript do webview.

O pywebview percorre recursivamente os atributos públicos do objeto passado em
``js_api``. Se o ``ApiBridge`` for passado diretamente, o JS consegue alcançar
``api.api.exportar(aula, destino, formato)`` (gravação em qualquer caminho),
``api.api.excluir_aula(...)`` e outros objetos internos.

Aqui existem apenas os métodos que a interface realmente chama. Todo o estado
vive em ``_bridge``: nomes começando com ``_`` são ignorados pelo pywebview.
"""

from __future__ import annotations

from typing import Any

from .bridge import ApiBridge


class JSApi:
    """Allowlist de chamadas Python ← JavaScript."""

    def __init__(self, bridge: ApiBridge) -> None:
        self._bridge = bridge

    # -------------------------------------------------------------- startup
    def inicializar(self) -> dict[str, Any]:
        return self._bridge.inicializar()

    def snapshot(self) -> dict[str, Any]:
        return self._bridge.snapshot()

    def tema(self, valor: str) -> dict[str, Any]:
        return self._bridge.tema(valor)

    def dispositivo(self, indice: Any) -> dict[str, Any]:
        return self._bridge.dispositivo(indice)

    def config(self) -> dict[str, Any]:
        return self._bridge.config()

    def salvar_config(self, dados: dict[str, Any]) -> dict[str, Any]:
        return self._bridge.salvar_config(dados)

    # ------------------------------------------------------------- gravação
    def record(self) -> dict[str, Any]:
        return self._bridge.record()

    def pause(self) -> dict[str, Any]:
        return self._bridge.pause()

    def stop(self) -> dict[str, Any]:
        return self._bridge.stop()

    def novo(self) -> dict[str, Any]:
        return self._bridge.novo()

    def mark(self, tipo: str = "Importante") -> dict[str, Any]:
        return self._bridge.mark(tipo)

    def dividir(self) -> dict[str, Any]:
        return self._bridge.dividir()

    def continuar(self, aula_id: Any) -> dict[str, Any]:
        return self._bridge.continuar(aula_id)

    # ---------------------------------------------------------- transcrição
    def abrir(self, aula_id: Any) -> dict[str, Any]:
        return self._bridge.abrir(aula_id)

    def save(self, texto: str) -> dict[str, Any]:
        return self._bridge.save(texto)

    def review(self) -> dict[str, Any]:
        return self._bridge.review()

    def exportar(self, formato: str = "txt") -> dict[str, Any]:
        return self._bridge.exportar(formato)

    # ---------------------------------------------------------------- dados
    def recentes(self, tipo: str = "", limite: int = 12) -> list[dict[str, Any]]:
        return self._bridge.recentes(tipo, limite)

    def historico(self, filtros: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return self._bridge.historico(filtros)

    def excluir(self, aula_id: Any) -> dict[str, Any]:
        return self._bridge.excluir(aula_id)

    def excluir_definitivamente(self, aula_id: Any) -> dict[str, Any]:
        return self._bridge.excluir_definitivamente(aula_id)

    def buscar(self, termo: str) -> list[dict[str, Any]]:
        return self._bridge.buscar(termo)

    def estatisticas(self) -> dict[str, Any]:
        return self._bridge.estatisticas()

    # ---------------------------------------------------------- recuperação
    def recuperar(self) -> dict[str, Any]:
        return self._bridge.recuperar()

    def descartar(self) -> dict[str, Any]:
        return self._bridge.descartar()


__all__ = ["JSApi"]
