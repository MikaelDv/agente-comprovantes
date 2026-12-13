"""Extração do conteúdo do pedido. Textos e cadastro inventados."""
import datetime as dt

import pytest

from agente.extracao import Extrator, distancia
from processamento.cadastro import Cadastro
from tests.conftest import fornecedor

RECEBIDO = dt.datetime(2026, 11, 10, 9, 30, tzinfo=dt.timezone(dt.timedelta(hours=-3)))


@pytest.fixture
def x(cadastro) -> Extrator:
    cad = Cadastro(
        centros=cadastro.centros, restritos=cadastro.restritos, solicitantes=cadastro.solicitantes,
        fornecedores=cadastro.fornecedores + [
            fornecedor("Hospedagem NuvemTeste Ltda", "99100001000100", "CC-TEC-01"),
            fornecedor("Delta Serviços Ltda", "99900005000100", "CC-MKT-01"),
            fornecedor("Folha de pagamento - Colaboradores", "99120001000100", "CC-RH-02"),
        ])
    return Extrator(cad)


class TestValor:
    def test_exato_com_e_sem_cifrao(self, x):
        for t in ("pagamento de R$ 1.234,56 pra Beta Ensaio S.A.?", "pagamento de 1.234,56 pra Beta Ensaio S.A.?"):
            e = x.extrair(t)
            assert (e.valor_tipo, e.valor_min, e.valor_max) == ("exato", 1234.56, 1234.56)

    def test_aproximado_usa_meia_unidade_da_ultima_casa(self, x):
        e = x.extrair("da Beta Ensaio S.A., de 10/03, uns R$ 12,6 mil.")
        assert (e.valor_tipo, e.valor_min, e.valor_max) == ("aproximado", 12550.0, 12650.0)
        e = x.extrair("da Beta Ensaio S.A., cerca de R$ 3 mil.")
        assert (e.valor_min, e.valor_max) == (2500.0, 3500.0)

    def test_dois_valores_diferentes_sinaliza(self, x):
        e = x.extrair("da Beta Ensaio S.A. de 1.000,00 ou 2.000,00?")
        assert "varios_valores" in e.flags


class TestData:
    @pytest.mark.parametrize("trecho,esperado", [
        ("feito em 2026-03-10", dt.date(2026, 3, 10)),
        ("feito em 10/03/2026", dt.date(2026, 3, 10)),
        ("feito em 10/03", dt.date(2026, 3, 10)),
        ("feito em 10 de março", dt.date(2026, 3, 10)),
    ])
    def test_dia(self, x, trecho, esperado):
        e = x.extrair(f"pagamento para a Beta Ensaio S.A., {trecho}.")
        assert (e.data_tipo, e.data_min, e.data_max) == ("dia", esperado, esperado)

    def test_mes_por_extenso_e_mm_aaaa(self, x):
        for t in ("da Beta Ensaio S.A. de abril.", "folha de pagamento de 04/2026? Valor 10,00."):
            e = x.extrair(t)
            assert (e.data_tipo, e.data_min, e.data_max) == ("mes", dt.date(2026, 4, 1), dt.date(2026, 4, 30))

    def test_ontem_e_relativo_a_data_do_pedido(self, x):
        e = x.extrair("pagamento da Beta Ensaio S.A. que saiu ontem.", RECEBIDO)
        assert (e.data_tipo, e.data_min) == ("relativa", dt.date(2026, 11, 9))
        assert "data_relativa_sem_data_do_pedido" in x.extrair("da Beta Ensaio S.A. que saiu ontem.").flags

    def test_data_impossivel_nao_vira_data(self, x):
        e = x.extrair("pagamento para a Beta Ensaio S.A., feito em 31/02.")
        assert e.data_tipo is None and "data_impossivel_no_pedido" in e.flags

    def test_valor_nao_e_lido_como_data(self, x):
        e = x.extrair("pagamento de 10,05 pra Beta Ensaio S.A.?")
        assert e.data_tipo is None and e.valor_min == 10.05


class TestFornecedor:
    def test_razao_social_exata_sem_acento_e_caixa(self, x):
        e = x.extrair("Qual o comprovante da GAMA EXEMPLO COMUNICACAO EPP?")
        assert (e.fornecedor_tipo, e.fornecedores) == ("exato", ["99900004000100"])

    def test_sem_sufixo_aponta_para_todos_os_que_compartilham_o_nome(self, x):
        e = x.extrair("Podem mandar o comprovante da Alfa Teste?")
        assert (e.fornecedor_tipo, e.fornecedores) == ("sem_sufixo", ["99900001000100", "99900002000100"])

    def test_parte_distinta_de_um_unico_nome(self, x):
        e = x.extrair("Oi! Qual o comprovante da NuvemTeste?")
        assert (e.fornecedor_tipo, e.fornecedores) == ("parte_do_nome", ["99100001000100"])

    def test_palavra_generica_nao_identifica(self, x):
        e = x.extrair("Qual o comprovante da Serviços?")
        assert e.fornecedor_tipo == "fora_cadastro"

    def test_erro_de_grafia_com_sufixo(self, x):
        e = x.extrair("Preciso do comprovante do pagamento da Gama Exmplo Comunicação EPP, de 10/03, uns R$ 2,7 mil.")
        assert (e.fornecedor_tipo, e.fornecedores) == ("grafia_aproximada", ["99900004000100"])
        assert e.fornecedor_mencao == "Gama Exmplo Comunicação EPP"

    def test_erro_de_grafia_em_s_a_mantem_o_sufixo(self, x):
        e = x.extrair("Podem mandar o comprovante da Beta Ensaoi S.A. paga em 10/03? Foi cerca de R$ 1,0 mil.")
        assert (e.fornecedor_tipo, e.fornecedores) == ("grafia_aproximada", ["99900003000100"])

    def test_nome_curto_parecido_sem_sufixo_nao_e_aproximado(self, x):
        # "Delta Serviço" está a 1 letra de "Delta Serviços", mas sem sufixo não aproxima
        e = x.extrair("Podem enviar o comprovante do pagamento para a Delta Serviço? Foi em outubro.")
        assert (e.fornecedor_tipo, e.fornecedores, e.fornecedor_mencao) == ("fora_cadastro", [], "Delta Serviço")

    def test_grafia_empatada_nao_escolhe(self, cadastro):
        cad = Cadastro(centros=cadastro.centros, restritos=cadastro.restritos, solicitantes=cadastro.solicitantes,
                       fornecedores=cadastro.fornecedores + [fornecedor("Alfa Testa Ltda", "99900009000100", "CC-MKT-01")])
        x = Extrator(cad)
        # "Alfa Testi Ltda" está a 1 letra de "Alfa Teste Ltda" e de "Alfa Testa Ltda"
        e = x.extrair("da Alfa Testi Ltda, de 10/03, uns R$ 1,0 mil.")
        assert (e.fornecedor_tipo, e.fornecedores) == ("grafia_aproximada_ambigua", ["99900001000100", "99900009000100"])
        # "Alfa Testo ME" só está a 1 letra de "Alfa Teste ME": único
        assert x.extrair("da Alfa Testo ME, uns R$ 1,0 mil.").fornecedores == ["99900002000100"]

    def test_nome_fora_do_cadastro(self, x):
        e = x.extrair("Podem enviar o comprovante do pagamento para a Zeta Inexistente? Foi em outubro.")
        assert (e.fornecedor_tipo, e.fornecedor_mencao) == ("fora_cadastro", "Zeta Inexistente")
        assert (e.data_tipo, e.data_min) == ("mes", dt.date(2026, 10, 1))

    def test_folha_aponta_para_o_fornecedor_folha(self, x):
        e = x.extrair("Preciso do comprovante do pagamento da folha de março, no valor de R$ 100.000,00.")
        assert (e.fornecedor_tipo, e.fornecedores, e.folha) == ("folha", ["99120001000100"], True)

    def test_sem_fornecedor(self, x):
        assert x.extrair("Podem me mandar o comprovante?").fornecedor_tipo == "ausente"


class TestOutros:
    def test_forma_e_protocolo(self, x):
        e = x.extrair("comprovante do pix PAG-2026-000123 para Beta Ensaio S.A.")
        assert (e.forma, e.protocolo) == ("PIX", "PAG-2026-000123")

    def test_texto_lido_por_completo(self, x):
        e = x.extrair("Oi! Podem me enviar o comprovante do ted para Beta Ensaio S.A. do 10/03? O valor foi 1.000,00.")
        assert e.completa, e.residuo

    def test_numero_ou_nome_solto_marca_residuo(self, x):
        assert not x.extrair("comprovante da Beta Ensaio S.A. nota 4471").completa
        assert not x.extrair("comprovante da Beta Ensaio S.A. pedido pela Marina").completa


def test_distancia():
    assert distancia("ESTRLA", "ESTRELA") == 1
    assert distancia("ABCD", "ABDC") == 1          # transposição
    assert distancia("A", "ABCDEFG", limite=2) == 3  # para acima do limite
