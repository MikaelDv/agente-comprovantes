"""Leitor tolerante dos XML de comprovantes (layouts v1 e v2, inclusive misturados).

Por que não um parser XML estrito: 10 dos 100 arquivos são malformados (``&`` sem escape,
``</CC>`` ou ``</tipo>`` ausente, arquivo cortado no fim). Um erro de sintaxe derrubaria o
arquivo inteiro (500 registros) por causa de um registro. Aqui o arquivo é dividido em
registros pelas tags de abertura, e cada campo é lido com uma expressão que tolera a falta
da tag de fechamento. Defeitos viram flags no registro.
"""
from __future__ import annotations

import html
import re

from .modelo import Registro, montar_registro

_RE_INICIO = re.compile(r"(?=<pagamento>|<pagamento\s|<Registro\b)")
_RE_AMP_CRU = re.compile(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)")


def _txt(s: str | None) -> str | None:
    return None if s is None else html.unescape(s).strip()


def _folha(trecho: str, tag: str, flags: list[str]) -> str | None:
    """Texto de um elemento folha ``<tag ...>texto``, tolerando ``</tag>`` ausente."""
    m = re.search(rf"<{tag}\b([^>]*)>([^<]*)", trecho)
    if not m:
        return None
    if m.group(1).endswith("/"):
        return None  # elemento vazio auto-fechado, ex. <cnpj/>
    if f"</{tag}>" not in trecho:
        flags.append(f"xml_sem_fechamento_{tag}")
    return _txt(m.group(2))


def _attr(trecho: str, nome: str) -> str | None:
    m = re.search(rf'\b{nome}="([^"]*)"', trecho)
    return _txt(m.group(1)) if m else None


def _conta(trecho: str, tag_conta: str, chaves: tuple[str, str, str], tag_boleto: str, flags) -> str | None:
    m = re.search(rf"<{tag_conta}\b([^>]*)", trecho)
    if m:
        partes = [_attr(m.group(1), k) or "" for k in chaves]
        return "/".join(partes)
    cb = _folha(trecho, tag_boleto, flags)
    return f"BOL:{cb}" if cb else None


def _ler_v1(p: str, flags: list[str]) -> tuple[dict, str | None]:
    if "</pagamento>" not in p:
        flags.append("xml_registro_truncado")
    crus = {
        "protocolo": _folha(p, "protocolo", flags),
        "data": _folha(p, "dataPagamento", flags),
        "valor": _folha(p, "valor", flags),
        "forma": _folha(p, "tipo", flags),
        "favorecido": _folha(p, "nome", flags),
        "cnpj": _folha(p, "cnpj", flags),
        "cc": _folha(p, "centroCusto", flags),
        "conta": _conta(p, "contaDestino", ("banco", "agencia", "conta"), "codigoBarras", flags),
    }
    m = re.search(r"<segundaVia\b([^>]*)", p)
    crus["via"] = "2" if m else "1"
    return crus, (_attr(m.group(1), "emitidoEm") if m else None)


def _ler_v2(p: str, flags: list[str]) -> tuple[dict, str | None]:
    cab_m = re.match(r"<Registro\b([^>]*)(>?)", p)
    cab = cab_m.group(1)
    if "</Registro>" not in p or not cab_m.group(2):
        flags.append("xml_registro_truncado")
    fav = re.search(r"<Fav\b([^>]*)>([^<]*)", p)
    if fav and "</Fav>" not in p:
        flags.append("xml_sem_fechamento_Fav")
    cc_m = re.search(r"<CC>([^<]*)", p)
    if cc_m and "</CC>" not in p:
        flags.append("xml_sem_fechamento_CC")
    crus = {
        "protocolo": _attr(cab, "protocolo"),
        "data": _attr(cab, "data"),
        "valor": _attr(cab, "vlr"),
        "forma": _attr(cab, "forma"),
        "via": _attr(cab, "via") or "1",
        "favorecido": _txt(fav.group(2)) if fav else None,
        "cnpj": _attr(fav.group(1), "cnpj") if fav else None,
        "cc": _txt(cc_m.group(1)) if cc_m else None,
        "conta": _conta(p, "Conta", ("b", "a", "c"), "CodBarras", flags),
    }
    return crus, _attr(cab, "emitido")


def ler_xml(texto: str, *, arquivo: str, caminho: str, encoding: str) -> list[Registro]:
    registros = []
    partes = _RE_INICIO.split(texto)[1:]
    for i, p in enumerate(partes, start=1):
        flags: list[str] = []
        if _RE_AMP_CRU.search(p):
            flags.append("xml_e_comercial_sem_escape")
        if p.startswith("<Registro"):
            layout = "xml_v2"
            crus, emitido = _ler_v2(p, flags)
        else:
            layout = "xml_v1"
            crus, emitido = _ler_v1(p, flags)
        registros.append(montar_registro(
            crus, origem="xml", layout=layout, arquivo=arquivo, caminho=caminho, aba=None,
            linha=i, encoding=encoding, flags_leitura=flags, emitido=emitido))
    return registros
