import datetime as dt

import pytest

from processamento import normalizacao as nz


class TestProtocolo:
    def test_padrao(self):
        assert nz.normalizar_protocolo("PAG-2026-000123") == ("PAG-2026-000123", [])

    def test_sem_hifen_do_layout_fixo(self):
        assert nz.normalizar_protocolo("PAG2026000123 ") == ("PAG-2026-000123", ["protocolo_sem_hifen"])

    @pytest.mark.parametrize("v", [None, "", "              "])
    def test_ausente(self, v):
        assert nz.normalizar_protocolo(v) == (None, ["protocolo_ausente"])

    @pytest.mark.parametrize("v", ["PAG2026", "PA", "TOTAL", 1234.5])
    def test_truncado_ou_lixo(self, v):
        assert nz.normalizar_protocolo(v) == (None, ["protocolo_invalido"])


class TestData:
    @pytest.mark.parametrize("v,esperado", [
        ("2026-01-07", dt.date(2026, 1, 7)),
        ("07/01/2026", dt.date(2026, 1, 7)),
        ("07/01/26", dt.date(2026, 1, 7)),
        ("07-jan-2026", dt.date(2026, 1, 7)),
        ("13-SET-2026", dt.date(2026, 9, 13)),
        ("20260107", dt.date(2026, 1, 7)),
        (46029, dt.date(2026, 1, 7)),                    # serial do Excel
        (dt.datetime(2026, 1, 7, 0, 0), dt.date(2026, 1, 7)),
    ])
    def test_oito_formatos(self, v, esperado):
        assert nz.normalizar_data(v) == (esperado, [])

    def test_barra_e_sempre_dia_mes(self):
        assert nz.normalizar_data("05/08/2026")[0] == dt.date(2026, 8, 5)

    @pytest.mark.parametrize("v", ["15/13/2026", "2026-02-30", "31/04/26", "09-xxx-2026", "2026-00-07"])
    def test_impossivel_vira_desconhecida(self, v):
        assert nz.normalizar_data(v) == (None, ["data_impossivel"])

    @pytest.mark.parametrize("v", ["21-jan-2016", "02/02/27", "03/02/62", "18/03/2027"])
    def test_ano_trocado_vira_desconhecida(self, v):
        # decisão aprovada na sessão 2: não corrigir para 2026
        assert nz.normalizar_data(v) == (None, ["data_ano_suspeito"])

    @pytest.mark.parametrize("v", [None, "", "        "])
    def test_ausente(self, v):
        assert nz.normalizar_data(v) == (None, ["data_ausente"])

    def test_numero_que_nao_e_serial(self):
        assert nz.normalizar_data(8008025.41) == (None, ["data_formato_desconhecido"])


class TestValor:
    @pytest.mark.parametrize("v,esperado", [
        ("R$ 3.704,57", 3704.57), ("506,33", 506.33), ("10.418,55", 10418.55),
        ("5941.69", 5941.69), ("R$ 993,31", 993.31), ("R$ 1.043.907,00", 1043907.0),
        (1057.92, 1057.92), (10708, 10708.0),
    ])
    def test_formatos(self, v, esperado):
        assert nz.normalizar_valor(v)[0] == esperado

    def test_centavos_do_layout_fixo(self):
        assert nz.normalizar_valor("0000000816588", centavos=True) == (8165.88, [])

    def test_negativo_e_mantido_e_sinalizado(self):
        assert nz.normalizar_valor("R$ -3.068,48") == (-3068.48, ["valor_negativo"])
        assert nz.normalizar_valor("-000000727004", centavos=True) == (-7270.04, ["valor_negativo"])

    def test_zero_e_alto_redondo(self):
        assert nz.normalizar_valor("0,00") == (0.0, ["valor_zero"])
        assert nz.normalizar_valor("1.320.817,00") == (1320817.0, ["valor_alto_redondo"])
        assert nz.normalizar_valor("1.292.830,71") == (1292830.71, [])   # folha: alto, mas não redondo

    @pytest.mark.parametrize("v", [None, "", "   "])
    def test_ausente(self, v):
        assert nz.normalizar_valor(v) == (None, ["valor_ausente"])

    def test_desconhecido(self):
        assert nz.normalizar_valor("TOTAL") == (None, ["valor_formato_desconhecido"])


class TestCnpj:
    def test_formatado_e_so_digitos(self):
        assert nz.normalizar_cnpj("99.900.001/0001-00") == ("99900001000100", None, [])
        assert nz.normalizar_cnpj("99900001000100") == ("99900001000100", None, [])

    def test_letra_o(self):
        assert nz.normalizar_cnpj("99.9O0.001/0001-00") == ("99900001000100", None, ["cnpj_letra_o"])

    def test_espaco_apos_barra(self):
        assert nz.normalizar_cnpj("99.900.001/ 0001-00") == ("99900001000100", None, ["cnpj_espaco"])

    def test_ultimo_digito_faltando_nao_e_completado_aqui(self):
        assert nz.normalizar_cnpj("99.900.001/0001-0") == (None, "9990000100010", ["cnpj_incompleto"])
        assert nz.normalizar_cnpj("9990000100010 ") == (None, "9990000100010", ["cnpj_incompleto"])

    def test_ausente(self):
        assert nz.normalizar_cnpj("") == (None, None, ["cnpj_ausente"])


class TestCentroDeCusto:
    @pytest.mark.parametrize("v", ["CC-MKT-03", "cc-mkt-03", "MKT-03", "CCMKT03", " CC-MKT-03 "])
    def test_variantes(self, v):
        assert nz.normalizar_cc(v)[0] == "CC-MKT-03"

    def test_flag_fora_do_padrao(self):
        assert nz.normalizar_cc("MKT-03") == ("CC-MKT-03", ["cc_fora_do_padrao"])

    @pytest.mark.parametrize("v", ["CC-FI", "CC-JUR-", "CC", "C"])
    def test_truncado_vira_ausente(self, v):
        assert nz.normalizar_cc(v) == (None, ["cc_truncado"])

    def test_ausente(self):
        assert nz.normalizar_cc("          ") == (None, ["cc_ausente"])


class TestOutros:
    @pytest.mark.parametrize("v,esperado", [
        ("Transferência PIX", "PIX"), ("pix", "PIX"), ("Transf. TED", "TED"), ("ted", "TED"),
        ("Bol.", "BOLETO"), ("boleto bancário", "BOLETO"), ("BOL", "BOLETO"),
    ])
    def test_forma(self, v, esperado):
        assert nz.normalizar_forma(v) == (esperado, [])

    @pytest.mark.parametrize("v,esperado", [("1", 1), ("2", 2), ("1ª via", 1), ("2ª via", 2), (2, 2)])
    def test_via(self, v, esperado):
        assert nz.normalizar_via(v) == (esperado, [])

    def test_via_ausente_vale_1(self):
        assert nz.normalizar_via(None) == (1, ["via_ausente"])

    def test_conta(self):
        assert nz.normalizar_conta("001/1234/56789-0") == ("001/1234/56789-0", [])
        assert nz.normalizar_conta("BOL:" + "1" * 47)[1] == []
        assert nz.normalizar_conta("TOTAL") == (None, ["conta_invalida"])

    def test_nome(self):
        assert nz.normalizar_nome("  Gama  Exemplo Comunicação EPP ") == "GAMA EXEMPLO COMUNICACAO EPP"
