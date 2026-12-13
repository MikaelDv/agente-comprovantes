"""Leitor das planilhas de comprovantes.

O cabeçalho é localizado pelo vocabulário (a primeira linha, entre as 30 primeiras, com pelo
menos 6 nomes de coluna conhecidos), porque posição, nomes e ordem variam por arquivo e aba.
Abas sem cabeçalho reconhecível (as ``aux`` ocultas) são ignoradas e contadas. Linhas ``TOTAL``
são descartadas.
"""
from __future__ import annotations

import io
from collections import Counter

import openpyxl

from .modelo import Registro, montar_registro

VOCABULARIO = {
    "protocolo": {"protocolo", "id"},
    "data": {"data", "data_pgto", "dt. pagamento"},
    "valor": {"valor", "vlr", "valor (r$)"},
    "favorecido": {"favorecido", "razao_social", "fornecedor"},
    "cnpj": {"cnpj", "cnpj/cpf"},
    "cc": {"centro de custo", "cc", "c. custo"},
    "forma": {"forma", "tipo", "meio de pagamento"},
    "conta": {"conta destino", "destino", "dados bancários", "dados bancarios"},
    "via": {"via", "emissão", "emissao"},
}
_INVERSO = {nome: campo for campo, nomes in VOCABULARIO.items() for nome in nomes}
MINIMO_COLUNAS = 6
LINHAS_BUSCA_CABECALHO = 30


def _chave(c) -> str | None:
    return str(c).strip().lower() if c is not None else None


def localizar_cabecalho(linhas: list[tuple]) -> tuple[int, dict[int, str]] | None:
    for i, linha in enumerate(linhas[:LINHAS_BUSCA_CABECALHO]):
        mapa = {j: _INVERSO[_chave(c)] for j, c in enumerate(linha) if _chave(c) in _INVERSO}
        if len(mapa) >= MINIMO_COLUNAS and len(set(mapa.values())) == len(mapa):
            return i, mapa
    return None


def _eh_total(linha: tuple) -> bool:
    return any(isinstance(c, str) and c.strip().upper() == "TOTAL" for c in linha)


def ler_xlsx(bruto: bytes, *, arquivo: str, caminho: str,
             descartes: Counter | None = None) -> list[Registro]:
    descartes = descartes if descartes is not None else Counter()
    wb = openpyxl.load_workbook(io.BytesIO(bruto), data_only=True)
    registros = []
    for ws in wb.worksheets:
        linhas = list(ws.iter_rows(values_only=True))
        achado = localizar_cabecalho(linhas)
        if achado is None:
            descartes["xlsx_aba_sem_cabecalho"] += 1
            continue
        i_cab, mapa = achado
        if set(mapa.values()) != set(VOCABULARIO):
            descartes["xlsx_aba_cabecalho_incompleto"] += 1
        for n, linha in enumerate(linhas[i_cab + 1:], start=i_cab + 2):
            if not any(c is not None and str(c).strip() != "" for c in linha):
                continue
            if _eh_total(linha):
                descartes["xlsx_linha_total"] += 1
                continue
            crus = {campo: (linha[j] if j < len(linha) else None) for j, campo in mapa.items()}
            flags = []
            if ws.sheet_state != "visible":
                flags.append("xlsx_aba_oculta")
            registros.append(montar_registro(
                crus, origem="xlsx", layout="xlsx", arquivo=arquivo, caminho=caminho,
                aba=ws.title, linha=n, flags_leitura=flags))
    wb.close()
    return registros
