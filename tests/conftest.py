"""Fixtures compartilhadas. Todos os dados de teste são inventados (nenhum registro da base)."""
from __future__ import annotations

import pytest

from processamento.cadastro import Cadastro, Fornecedor, Solicitante
from processamento.normalizacao import normalizar_nome


def fornecedor(razao, cnpj, cc):
    return Fornecedor(razao, cnpj, cc, normalizar_nome(razao))


@pytest.fixture
def cadastro() -> Cadastro:
    return Cadastro(
        centros={"CC-MKT-01": "Marketing", "CC-TEC-01": "Tech", "CC-RH-02": "RH", "CC-FIN-01": "Finanças"},
        restritos={"CC-RH-02": "sim (RH e Finanças)"},
        fornecedores=[
            fornecedor("Alfa Teste Ltda", "99900001000100", "CC-MKT-01"),
            fornecedor("Alfa Teste ME", "99900002000100", "CC-TEC-01"),
            fornecedor("Beta Ensaio S.A.", "99900003000100", "CC-FIN-01"),
            fornecedor("Gama Exemplo Comunicação EPP", "99900004000100", "CC-TEC-01"),
        ],
        solicitantes=[
            Solicitante("Pessoa Um", "pessoa.um@exemplo.example", "Marketing", "U001TESTE"),
            Solicitante("Pessoa Dois", "pessoa.dois@exemplo.example", "Tech", "U002TESTE"),
        ],
    )
