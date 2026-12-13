"""Detecção de formato e de encoding pelo conteúdo, nunca pelo nome ou extensão do arquivo."""
from __future__ import annotations

ZIP = b"PK\x03\x04"


def decodificar(bruto: bytes) -> tuple[str, str]:
    """UTF-8 (com ou sem BOM) se os bytes forem UTF-8 válido; senão cp1252.

    A declaração ``encoding=`` dos XML é ignorada de propósito: 5 arquivos declaram
    ISO-8859-1 mas estão em UTF-8, e obedecer à declaração gera mojibake.
    """
    try:
        return bruto.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return bruto.decode("cp1252", errors="replace"), "cp1252"


def detectar_formato(bruto: bytes) -> str:
    """``xlsx`` (zip), ``xml`` (começa com ``<`` após BOM/espaços) ou ``txt``."""
    if bruto.startswith(ZIP):
        return "xlsx"
    inicio = bruto[:64].lstrip(b"\xef\xbb\xbf \t\r\n")
    if inicio.startswith(b"<"):
        return "xml"
    return "txt"
