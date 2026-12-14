"""Busca, regras de decisão, resposta e validador. Cadastro e pagamentos inventados."""
import datetime as dt

import pytest

from agente.busca import Candidato, Indice, buscar
from agente.extracao import Extrator
from agente.regras import Decisao, decidir, lista_protocolos, permissao
from agente.resposta import redigir, validar
from processamento.cadastro import Cadastro
from tests.conftest import fornecedor

ALFA, ALFA_ME, BETA, GAMA, FOLHA = ("99900001000100", "99900002000100", "99900003000100",
                                    "99900004000100", "99120001000100")


@pytest.fixture
def cad(cadastro):
    return Cadastro(centros={**cadastro.centros, "CC-RH-02": "RH"}, restritos=cadastro.restritos,
                    solicitantes=cadastro.solicitantes,
                    fornecedores=cadastro.fornecedores + [
                        fornecedor("Folha de pagamento - Colaboradores", FOLHA, "CC-RH-02")])


def pag(prot, forn, data="2026-03-10", valor=100.0, cc="CC-MKT-01", forma="PIX",
        conta="001/0001/12345-6", favorecido=None, flags=()):
    return Candidato(protocolo=prot, arquivo=f"{prot or 'orfao'}.txt",
                     data=dt.date.fromisoformat(data) if data else None, valor=valor,
                     favorecido=favorecido, fornecedor_cnpj=forn, cc=cc, forma=forma, conta=conta,
                     via=1, flags=list(flags))


def agir(cad, texto, pagamentos, orfaos=(), area="Marketing", **op):
    e = Extrator(cad).extrair(texto)
    ind = Indice(list(pagamentos), list(orfaos), cad)
    firmes, incertos = buscar(e, ind, **{k: v for k, v in op.items() if k != "ordem"})
    return e, decidir(e, firmes, incertos, area, cad, op.get("ordem", "ambiguidade_primeiro"))


class TestBusca:
    def test_valor_e_data_filtram(self, cad):
        _, d = agir(cad, "comprovante de 100,00 para a Beta Ensaio S.A., feito em 10/03.",
                    [pag("PAG-2026-000001", BETA, cc="CC-MKT-01"),
                     pag("PAG-2026-000002", BETA, valor=200.0),
                     pag("PAG-2026-000003", BETA, data="2026-03-11")])
        assert (d.acao, d.protocolo) == ("enviar", "PAG-2026-000001")

    def test_nome_sem_sufixo_busca_em_todos_os_fornecedores(self, cad):
        _, d = agir(cad, "Podem mandar o comprovante da Alfa Teste de 100,00?",
                    [pag("PAG-2026-000001", ALFA), pag("PAG-2026-000002", ALFA_ME)])
        assert d.acao == "pedir_informacao" and d.n_firmes == 2

    def test_valor_exato_confirmado_prevalece_sobre_valor_desconhecido(self, cad):
        pags = [pag("PAG-2026-000001", BETA), pag("PAG-2026-000002", BETA, valor=None)]
        _, d = agir(cad, "pagamento de 100,00 pra Beta Ensaio S.A.?", pags)
        assert (d.acao, d.protocolo) == ("enviar", "PAG-2026-000001")
        _, d = agir(cad, "pagamento de 100,00 pra Beta Ensaio S.A.?", pags, valor_exato_prevalece=False)
        assert d.acao == "pedir_informacao"

    def test_data_desconhecida_conta_como_compativel_e_gera_duvida(self, cad):
        _, d = agir(cad, "comprovante da Beta Ensaio S.A. de março.",
                    [pag("PAG-2026-000001", BETA), pag("PAG-2026-000002", BETA, data=None, valor=300.0)])
        assert d.acao == "pedir_informacao"
        assert d.protocolo == "PAG-2026-000001 | PAG-2026-000002"


class TestIncertos:
    def test_orfao_compativel_torna_o_pedido_ambiguo(self, cad):
        _, d = agir(cad, "comprovante de 100,00 para a Beta Ensaio S.A., feito em 10/03.",
                    [pag("PAG-2026-000001", BETA)], orfaos=[pag(None, BETA)])
        assert (d.acao, d.n_incertos) == ("pedir_informacao", 1)

    def test_sem_fornecedor_entra_pelo_nome_do_favorecido(self, cad):
        sem_forn = pag("PAG-2026-000009", None, favorecido="Beta Ensaoi S.A.")  # erro de grafia
        _, d = agir(cad, "comprovante de 100,00 para a Beta Ensaio S.A., feito em 10/03.",
                    [pag("PAG-2026-000001", BETA), sem_forn])
        assert (d.acao, d.n_incertos) == ("pedir_informacao", 1)

    def test_so_incerto_nunca_e_enviado(self, cad):
        _, d = agir(cad, "comprovante de 100,00 para a Beta Ensaio S.A., feito em 10/03.",
                    [], orfaos=[pag(None, BETA)])
        assert (d.acao, d.regra) == ("escalar", "5_so_incertos")


class TestRegras:
    def test_sem_comprovante_escala(self, cad):
        _, d = agir(cad, "comprovante de 999,00 para a Beta Ensaio S.A.", [pag("PAG-2026-000001", BETA)])
        assert (d.acao, d.regra) == ("escalar", "5_sem_comprovante")

    def test_fornecedor_fora_do_cadastro_escala(self, cad):
        _, d = agir(cad, "Podem enviar o comprovante do pagamento para a Zeta Inexistente? Foi em março.", [])
        assert d.acao == "escalar"

    def test_area_nao_dona_escala_com_protocolo(self, cad):
        _, d = agir(cad, "pagamento de 100,00 pra Beta Ensaio S.A.?", [pag("PAG-2026-000001", BETA, cc="CC-TEC-01")])
        assert (d.acao, d.protocolo, d.regra) == ("escalar", "PAG-2026-000001", "2_area_nao_dona")
        assert "pertence a Tech" in d.motivo

    def test_cc_ausente_usa_o_padrao_do_fornecedor(self, cad):
        # Beta tem padrão CC-FIN-01 (Finanças)
        p = pag("PAG-2026-000001", BETA, cc=None)
        assert permissao(p, "Finanças", cad)[0] and not permissao(p, "Marketing", cad)[0]

    def test_cc_fora_do_cadastro_escala(self, cad):
        _, d = agir(cad, "pagamento de 100,00 pra Beta Ensaio S.A.?", [pag("PAG-2026-000001", BETA, cc="CC-XXX-99")])
        assert (d.acao, d.regra) == ("escalar", "decisao1_cc")

    @pytest.mark.parametrize("area,acao", [("RH", "enviar"), ("Finanças", "enviar"), ("Marketing", "escalar")])
    def test_folha_so_para_rh_e_financas(self, cad, area, acao):
        _, d = agir(cad, "comprovante do pagamento da folha de março, no valor de 100,00.",
                    [pag("PAG-2026-000001", FOLHA, cc="CC-RH-02")], area=area)
        assert d.acao == acao

    def test_unico_candidato_so_por_campo_desconhecido_nao_e_enviado(self, cad):
        _, d = agir(cad, "comprovante da Beta Ensaio S.A. de março.", [pag("PAG-2026-000001", BETA, data=None)])
        assert (d.acao, d.regra) == ("escalar", "5_so_campo_desconhecido")

    def test_so_fornecedor_pede_informacao_sem_lista(self, cad):
        _, d = agir(cad, "Qual o comprovante da Beta Ensaio S.A.?",
                    [pag("PAG-2026-000001", BETA), pag("PAG-2026-000002", BETA)])
        assert (d.acao, d.protocolo) == ("pedir_informacao", "")

    def test_ordem_permissao_primeiro_escala_se_nenhum_candidato_e_permitido(self, cad):
        pags = [pag("PAG-2026-000001", BETA, cc="CC-TEC-01"), pag("PAG-2026-000002", BETA, cc="CC-TEC-01")]
        assert agir(cad, "Qual o comprovante da Beta Ensaio S.A.?", pags)[1].acao == "pedir_informacao"
        assert agir(cad, "Qual o comprovante da Beta Ensaio S.A.?", pags, ordem="permissao_primeiro")[1].acao == "escalar"

    def test_lista_limitada_a_6_com_reticencias(self):
        cands = [pag(f"PAG-2026-00000{i}", BETA) for i in range(9, 0, -1)]
        assert lista_protocolos(cands) == " | ".join(f"PAG-2026-00000{i}" for i in range(1, 7)) + " | ..."


class TestResposta:
    def test_envio_mostra_so_4_ultimos_digitos_e_passa_no_validador(self, cad):
        e, d = agir(cad, "pagamento de 100,00 pra Beta Ensaio S.A.?",
                    [pag("PAG-2026-000001", BETA, cc="CC-FIN-01", conta="341/0318/90312-5")], area="Finanças")
        t = redigir(d, e, "Pessoa Um", cad)
        assert "final 3125" in t and "90312" not in t and validar(t, d) == []
        assert "R$ 100,00" in t and "10/03/2026" in t and len(t.splitlines()) <= 5

    def test_boleto_omite_codigo_de_barras(self, cad):
        e, d = agir(cad, "pagamento de 100,00 pra Beta Ensaio S.A.?",
                    [pag("PAG-2026-000001", BETA, cc="CC-FIN-01", forma="BOLETO", conta="BOL:" + "1" * 47)],
                    area="Finanças")
        t = redigir(d, e, "Pessoa Um", cad)
        assert "1111" not in t and validar(t, d) == []

    def test_pedir_informacao_nao_revela_candidatos(self, cad):
        e, d = agir(cad, "comprovante da Beta Ensaio S.A. de março.",
                    [pag("PAG-2026-000001", BETA), pag("PAG-2026-000002", BETA, valor=300.0)])
        t = redigir(d, e, "Pessoa Um", cad)
        assert validar(t, d) == [] and "PAG-" not in t and "R$" not in t
        assert "dia ou o valor" in t

    def test_validador_reprova_vazamentos(self, cad):
        d = Decisao("pedir_informacao", "x")
        assert "protocolo_em_resposta_sem_envio" in validar("Seria o PAG-2026-000001?", d)
        assert "valor_em_resposta_sem_envio" in validar("Seria o de R$ 100,00?", d)
        assert "data_em_resposta_sem_envio" in validar("Seria o de 10/03?", d)
        assert "mais_de_5_linhas" in validar("a\nb\nc\nd\ne\nf", d)
        envio = Decisao("enviar", "x", pagamento=pag("PAG-2026-000001", BETA, conta="341/0318/90312-5"))
        assert "sequencia_longa_de_digitos" in validar("Conta 341/0318/90312-5", envio)
        assert "conta_alem_dos_4_ultimos" in validar("Conta 34103189031", envio)
