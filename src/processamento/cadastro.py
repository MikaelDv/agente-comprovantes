"""Leitura de ``centros_de_custo.xlsx``: centros de custo, fornecedores e solicitantes."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl

from .normalizacao import normalizar_nome


@dataclass(frozen=True)
class Fornecedor:
    razao_social: str
    cnpj: str            # 14 dígitos
    cc_padrao: str
    nome_norm: str


@dataclass(frozen=True)
class Solicitante:
    nome: str
    email: str
    area: str
    id_slack: str


@dataclass
class Cadastro:
    centros: dict[str, str]                      # código -> área dona
    restritos: dict[str, str]                    # código -> texto da coluna "restrito"
    fornecedores: list[Fornecedor]
    solicitantes: list[Solicitante]
    por_cnpj: dict[str, Fornecedor] = field(init=False)
    por_nome: dict[str, Fornecedor] = field(init=False)
    por_email: dict[str, Solicitante] = field(init=False)
    por_slack: dict[str, Solicitante] = field(init=False)

    def __post_init__(self):
        self.por_cnpj = {f.cnpj: f for f in self.fornecedores}
        self.por_nome = {f.nome_norm: f for f in self.fornecedores}
        self.por_email = {s.email.lower(): s for s in self.solicitantes}
        self.por_slack = {s.id_slack: s for s in self.solicitantes}


def _linhas(ws):
    linhas = list(ws.iter_rows(values_only=True))
    cab = [str(c).strip().lower() for c in linhas[0]]
    return [dict(zip(cab, l)) for l in linhas[1:] if any(c is not None for c in l)]


def carregar_cadastro(caminho: str | Path | bytes) -> Cadastro:
    fonte = io.BytesIO(caminho) if isinstance(caminho, bytes) else caminho
    wb = openpyxl.load_workbook(fonte, data_only=True)
    cc = _linhas(wb["centros_de_custo"])
    forn = _linhas(wb["fornecedores"])
    sol = _linhas(wb["solicitantes"])
    return Cadastro(
        centros={l["codigo"].strip(): l["area_dona"].strip() for l in cc},
        restritos={l["codigo"].strip(): str(l.get("restrito") or "").strip() for l in cc},
        fornecedores=[Fornecedor(l["razao_social"].strip(), re.sub(r"\D", "", l["cnpj"]),
                                 l["centro_custo_padrao"].strip(), normalizar_nome(l["razao_social"]))
                      for l in forn],
        solicitantes=[Solicitante(l["nome"].strip(), l["email"].strip(), l["area"].strip(),
                                  l["id_slack"].strip()) for l in sol],
    )
