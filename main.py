"""Ponto de entrada do Skriv."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _registrar_erro(mensagem: str) -> None:
    """Acumula falhas com timestamp, sem apagar o histórico anterior."""
    try:
        from src.utils.paths import obter_diretorio_app

        diretorio = obter_diretorio_app()
    except Exception:  # pragma: no cover - falha durante a inicialização
        diretorio = Path.home() / "RakTarks"
    try:
        diretorio.mkdir(parents=True, exist_ok=True)
        with (diretorio / "erro.txt").open("a", encoding="utf-8") as arquivo:
            arquivo.write(f"\n[{datetime.now().isoformat(timespec='seconds')}]\n{mensagem}\n")
    except Exception:
        pass


def main() -> int:
    try:
        from src.ui.app import SkrivApp
    except Exception as erro:  # pragma: no cover - mensagem amigável
        mensagem = (
            "Não foi possível iniciar o Skriv.\n\n"
            f"Detalhe: {erro}\n\n"
            "Instale as dependências com: pip install -r requirements.txt"
        )
        try:
            from tkinter import messagebox

            messagebox.showerror("Skriv", mensagem)
        except Exception:
            print(mensagem)
        _registrar_erro(mensagem)
        return 1

    try:
        aplicativo = SkrivApp()
        aplicativo.mainloop()
    except Exception as erro:  # pragma: no cover - falha de WebView2/áudio/disco
        mensagem = f"Erro ao executar o Skriv:\n\n{erro}"
        try:
            from tkinter import messagebox

            messagebox.showerror("Skriv", mensagem)
        except Exception:
            print(mensagem)
        _registrar_erro(mensagem)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
