"""Intervalo de confiança usado no relatório de avaliação."""
import pytest

from avaliacao.avaliar import intervalo_clopper_pearson


def test_zero_em_60_nao_e_risco_zero():
    lo, hi = intervalo_clopper_pearson(0, 60)
    assert lo == 0.0
    assert hi == pytest.approx(1 - 0.025 ** (1 / 60), abs=1e-6)  # ~5,96%


def test_valores_conhecidos():
    lo, hi = intervalo_clopper_pearson(5, 10)
    assert lo == pytest.approx(0.1871, abs=1e-3)
    assert hi == pytest.approx(0.8129, abs=1e-3)
    lo, hi = intervalo_clopper_pearson(10, 10)
    assert hi == 1.0 and lo == pytest.approx(0.025 ** (1 / 10), abs=1e-6)
