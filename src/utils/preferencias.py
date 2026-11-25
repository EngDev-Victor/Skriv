"""Preferências locais do Skriv (tema, contexto de gravação, etc.).

Tudo fica em `%USERPROFILE%\\RakTarks\\preferencias.json`, protegido por DPAPI
quando disponível. As funções mesclam os valores existentes para que salvar o
tema não apague o contexto (e vice-versa).
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .crypto import escrever_protegido, ler_protegido
from .paths import obter_diretorio_app

CAMINHO = obter_diretorio_app() / "preferencias.json"
_LOCK = threading.RLock()


def carregar() -> dict[str, Any]:
    with _LOCK:
        bruto = ler_protegido(CAMINHO)
        if bruto is None:
            return {}
        try:
            dados = json.loads(bruto.decode("utf-8"))
            return dados if isinstance(dados, dict) else {}
        except (ValueError, TypeError, UnicodeDecodeError):
            return {}


def obter(chave: str, padrao: Any = None) -> Any:
    return carregar().get(chave, padrao)


def salvar(**valores: Any) -> dict[str, Any]:
    with _LOCK:
        dados = carregar()
        dados.update(valores)
        try:
            escrever_protegido(
                CAMINHO, json.dumps(dados, ensure_ascii=False, indent=2).encode("utf-8")
            )
        except OSError:
            pass
        return dados
