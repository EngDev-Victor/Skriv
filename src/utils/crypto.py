"""Proteção em repouso dos dados locais via DPAPI do Windows.

Não há senha para o usuário digitar nem chave para guardar: o DPAPI deriva a
chave do login do Windows. Isso impede leitura casual e vazamento por backup,
mas **não** protege contra malware rodando como o próprio usuário.

Arquivos gravados antes desta versão continuam legíveis: `desproteger()`
devolve o conteúdo original quando o cabeçalho `SKRV1` não está presente.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path

_MAGIA = b"SKRV1"
_ENTROPIA = b"Skriv|RakTarks|dados-locais-v1"
_DESCRICAO = "Skriv - dados locais"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


try:  # pragma: no cover - o app é Windows; em outros sistemas há fallback legado
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _advapi32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_wchar_p,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    _advapi32.CryptProtectData.restype = wintypes.BOOL
    _advapi32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    _advapi32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
except (AttributeError, OSError):  # pragma: no cover
    _advapi32 = None
    _kernel32 = None


def dpapi_disponivel() -> bool:
    return _advapi32 is not None and _kernel32 is not None


def _blob(dados: bytes) -> tuple[_DATA_BLOB, ctypes.Any]:
    """Cria um DATA_BLOB; o segundo valor mantém o buffer vivo durante a chamada."""
    buffer = ctypes.create_string_buffer(dados)
    return (
        _DATA_BLOB(len(dados), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))),
        buffer,
    )


def _copiar(blob: _DATA_BLOB) -> bytes:
    try:
        return ctypes.string_at(ctypes.cast(blob.pbData, ctypes.c_void_p), blob.cbData)
    finally:
        _kernel32.LocalFree(blob.pbData)


def proteger(dados: bytes) -> bytes:
    """Cifra bytes com DPAPI e acrescenta o cabeçalho do formato do Skriv."""
    if not dpapi_disponivel():
        raise RuntimeError("DPAPI indisponível neste sistema.")
    entrada, _mantem_entrada = _blob(dados)
    entropia, _mantem_entropia = _blob(_ENTROPIA)
    saida = _DATA_BLOB()
    sucesso = _advapi32.CryptProtectData(
        ctypes.byref(entrada),
        _DESCRICAO,
        ctypes.byref(entropia),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(saida),
    )
    if not sucesso:
        raise ctypes.WinError(ctypes.get_last_error())
    return _MAGIA + _copiar(saida)


def desproteger(dados: bytes) -> bytes:
    """Descifra bytes do Skriv; conteúdo sem cabeçalho é devolvido como está."""
    if not dados.startswith(_MAGIA):
        return bytes(dados)
    if not dpapi_disponivel():
        raise RuntimeError("DPAPI indisponível para ler este arquivo.")
    entrada, _mantem_entrada = _blob(dados[len(_MAGIA) :])
    entropia, _mantem_entropia = _blob(_ENTROPIA)
    saida = _DATA_BLOB()
    sucesso = _advapi32.CryptUnprotectData(
        ctypes.byref(entrada),
        None,
        ctypes.byref(entropia),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(saida),
    )
    if not sucesso:
        raise ctypes.WinError(ctypes.get_last_error())
    return _copiar(saida)


def escrever_protegido(caminho: str | Path, dados: bytes) -> None:
    """Grava cifrado quando o DPAPI existe; mantém o formato antigo se não há."""
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        conteudo = proteger(dados)
    except Exception:
        # Ambiente sem DPAPI (ex.: testes em outro sistema): não quebrar o app.
        conteudo = dados
    destino.write_bytes(conteudo)


def ler_protegido(caminho: str | Path) -> bytes | None:
    """Lê um arquivo cifrado ou legado; `None` se ausente ou ilegível."""
    try:
        dados = Path(caminho).read_bytes()
        return desproteger(dados)
    except Exception:
        # Arquivo ausente, corrompido ou cifrado por outro usuário do Windows.
        return None
