"""Testes de integração sobre a base real. Pulados se a base não estiver em data/raw/."""
from collections import Counter
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1] / "data" / "raw"
NECESSARIOS = ["comprovantes", "pedidos", "centros_de_custo.xlsx"]
FALTANDO = [n for n in NECESSARIOS if not (BASE / n).exists()]
pytestmark = pytest.mark.skipif(
    bool(FALTANDO),
    reason=("integração pulada: base real ausente em data/raw/ (falta: " + ", ".join(FALTANDO)
            + "). A base não é versionada; veja 'Onde colocar a base' no README."),
)


@pytest.fixture(scope="module")
def processado():
    from processamento.cadastro import carregar_cadastro
    from processamento.consolidacao import carregar_registros, consolidar
    from processamento.pedidos import carregar_pedidos
    cad = carregar_cadastro(BASE / "centros_de_custo.xlsx")
    regs, desc = carregar_registros(BASE)
    pags, orfaos = consolidar(regs, cad)
    return regs, desc, pags, orfaos, carregar_pedidos(BASE, cad)


def test_total_de_registros_bate_com_o_readme(processado):
    regs, desc, *_ = processado
    assert len(regs) == 150_000
    assert Counter(r.origem for r in regs) == {"xml": 49_993, "txt": 49_999, "xlsx": 50_008}
    assert desc["arquivos_xml"] == 100 and desc["arquivos_txt"] == 50 and desc["arquivos_xlsx"] == 25


def test_nenhum_registro_e_linha_de_total(processado):
    regs, *_ = processado
    assert not any("TOTAL" in str(v) for r in regs for v in r.bruto.values())


def test_cada_registro_vira_pagamento_ou_orfao(processado):
    regs, _, pags, orfaos, _ = processado
    assert sum(p.n_registros for p in pags) + len(orfaos) == len(regs)
    assert max(p.n_registros for p in pags) <= 2


def test_segunda_via_sempre_escolhida(processado):
    _, _, pags, _, _ = processado
    com_v2 = [p for p in pags if "vias_1_e_2" in p.flags]
    assert com_v2 and all(p.via == 2 for p in com_v2)


def test_copias_nao_divergem_exceto_codigo_de_barras(processado):
    _, _, pags, _, _ = processado
    div = Counter(f for p in pags for f in p.flags if f.startswith("divergencia"))
    assert set(div) <= {"divergencia_entre_copias_conta"}
    assert all(p.conta.startswith("BOL:") for p in pags if "divergencia_entre_copias_conta" in p.flags)


def test_linhas_irregulares_de_txt_foram_recuperadas(processado):
    regs, *_ = processado
    assert sum(1 for r in regs if "txt_linha_irrecuperavel" in r.flags) == 0
    assert sum(1 for r in regs if any(f.startswith("txt_campos_colados") for f in r.flags)) == 93
    assert sum(1 for r in regs if "txt_delimitador_duplicado" in r.flags) == 68


def test_pedidos_todos_identificados(processado):
    *_, pedidos = processado
    assert len(pedidos) == 8000 and len({p.id_pedido for p in pedidos}) == 8000
    assert all(p.area for p in pedidos)
    assert Counter(p.canal for p in pedidos) == {"csv": 3000, "slack": 3000, "email": 2000}
