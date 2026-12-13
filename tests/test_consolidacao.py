import datetime as dt

from processamento.consolidacao import consolidar, resolver_fornecedor
from processamento.modelo import montar_registro

BASE = {"protocolo": "PAG-2026-000001", "data": "2026-03-10", "valor": "100,00", "favorecido": "Alfa Teste Ltda",
        "cnpj": "99.900.001/0001-00", "cc": "CC-MKT-01", "forma": "PIX", "conta": "001/0001/00001-1", "via": "1"}


def reg(ordem, arquivo="a.txt", layout="txt_pv", **mudancas):
    crus = {**BASE, **mudancas}
    r = montar_registro(crus, origem=layout.split("_")[0], layout=layout, arquivo=arquivo,
                        caminho=arquivo, aba=None, linha=ordem + 1, centavos=False)
    r.ordem = ordem
    return r


class TestEscolhaEntreCopias:
    def test_segunda_via_vence_mesmo_lida_depois(self, cadastro):
        [p], _ = consolidar([reg(0, "a.txt"), reg(1, "b.xml", via="2")], cadastro)
        assert (p.arquivo, p.via, p.n_registros) == ("b.xml", 2, 2)
        assert "vias_1_e_2" in p.flags

    def test_entre_primeiras_vias_vence_a_mais_completa(self, cadastro):
        [p], _ = consolidar([reg(0, "a.txt", cc=None), reg(1, "b.txt")], cadastro)
        assert p.arquivo == "b.txt"
        assert {"copias_vias_1_1", "copias_em_arquivos_diferentes"} <= set(p.flags)

    def test_empate_de_completude_decide_a_ordem_de_leitura(self, cadastro):
        [p], _ = consolidar([reg(0, "a.txt"), reg(1, "b.txt")], cadastro)
        assert p.arquivo == "a.txt"

    def test_campo_faltante_e_completado_pela_copia(self, cadastro):
        [p], _ = consolidar([reg(0, "a.txt", via="2", data=None), reg(1, "b.txt")], cadastro)
        assert p.arquivo == "a.txt" and p.data == dt.date(2026, 3, 10)
        assert "data_completado_de_copia" in p.flags

    def test_divergencia_entre_copias_e_sinalizada(self, cadastro):
        [p], _ = consolidar([reg(0, valor="100,00"), reg(1, "b.txt", valor="200,00")], cadastro)
        assert "divergencia_entre_copias_valor" in p.flags

    def test_nome_em_caixa_diferente_nao_e_divergencia(self, cadastro):
        [p], _ = consolidar([reg(0), reg(1, "b.txt", favorecido="ALFA TESTE LTDA")], cadastro)
        assert not any(f.startswith("divergencia") for f in p.flags)


class TestOrfaos:
    def test_sem_protocolo_vira_orfao_e_nunca_agrupa(self, cadastro):
        pags, orfaos = consolidar([reg(0, protocolo=""), reg(1, protocolo=None), reg(2)], cadastro)
        assert len(pags) == 1 and len(orfaos) == 2
        assert all(o.orfao and "orfao_sem_protocolo" in o.flags for o in orfaos)
        assert orfaos[0].fornecedor_cnpj == "99900001000100"


class TestFornecedorECentroDeCusto:
    def test_cnpj_do_cadastro(self, cadastro):
        assert resolver_fornecedor(reg(0), cadastro) == ("99900001000100", [])

    def test_nome_com_erro_de_grafia_e_identificado_pelo_cnpj(self, cadastro):
        assert resolver_fornecedor(reg(0, favorecido="Alfa Tste Ltda"), cadastro) == ("99900001000100", ["nome_difere_cadastro"])

    def test_cnpj_incompleto_completado_so_com_nome_confirmando(self, cadastro):
        assert resolver_fornecedor(reg(0, cnpj="99.900.001/0001-0"), cadastro) == ("99900001000100", ["cnpj_completado_por_nome"])
        assert resolver_fornecedor(reg(0, cnpj="99.900.001/0001-0", favorecido="Outro Nome"), cadastro) == (
            None, ["fornecedor_nao_identificado", "cnpj_recuperado_nome_nao_confere"])

    def test_cnpj_incompleto_com_digito_faltando_no_meio(self, cadastro):
        # 99900001000100 sem o 4º dígito -> 9990001000100
        assert resolver_fornecedor(reg(0, cnpj="9990001000100"), cadastro) == ("99900001000100", ["cnpj_completado_por_nome"])

    def test_cnpj_incompleto_nao_cai_para_o_nome_se_nada_bate(self, cadastro):
        # nome confere com Alfa, mas o que sobra do CNPJ não vem de nenhum CNPJ do cadastro
        assert resolver_fornecedor(reg(0, cnpj="1234567890123"), cadastro) == (
            None, ["fornecedor_nao_identificado", "cnpj_recuperado_sem_candidato"])

    def test_letra_o_e_espaco_exigem_nome_confirmando(self, cadastro):
        assert resolver_fornecedor(reg(0, cnpj="99.9OO.001/0001-00"), cadastro) == (
            "99900001000100", ["cnpj_corrigido_confirmado_por_nome"])
        assert resolver_fornecedor(reg(0, cnpj="99.900.001/0001 -00"), cadastro) == (
            "99900001000100", ["cnpj_corrigido_confirmado_por_nome"])
        assert resolver_fornecedor(reg(0, cnpj="99.9OO.001/0001-00", favorecido="Alfa Tste Ltda"), cadastro) == (
            None, ["fornecedor_nao_identificado", "cnpj_recuperado_nome_nao_confere"])
        assert resolver_fornecedor(reg(0, cnpj="99.999.999/OOO1-00"), cadastro) == (
            None, ["fornecedor_nao_identificado", "cnpj_recuperado_sem_candidato"])

    def test_sem_cnpj_usa_nome_exato_e_nao_aproxima(self, cadastro):
        assert resolver_fornecedor(reg(0, cnpj=None), cadastro) == ("99900001000100", ["fornecedor_por_nome"])
        # "Alfa Teste" sem sufixo bate em duas razões sociais (Ltda e ME): não escolhe
        assert resolver_fornecedor(reg(0, cnpj=None, favorecido="Alfa Teste"), cadastro) == (None, ["fornecedor_nao_identificado"])

    def test_layout_fixo_nome_cortado_em_40_por_prefixo_unico(self, cadastro):
        r = reg(0, layout="txt_fixo", cnpj=None, favorecido="GAMA EXEMPLO COMUNICACAO")
        assert resolver_fornecedor(r, cadastro) == ("99900004000100", ["fornecedor_por_nome"])

    def test_cnpj_fora_do_cadastro(self, cadastro):
        assert resolver_fornecedor(reg(0, cnpj="99.999.999/0001-00"), cadastro) == ("99999999000100", ["fornecedor_fora_cadastro"])

    def test_cc_fora_do_cadastro_e_sinalizado_e_mantido(self, cadastro):
        [p], _ = consolidar([reg(0, cc="CC-MKT-98")], cadastro)
        assert p.cc == "CC-MKT-98" and p.cc_no_cadastro is False and "cc_fora_cadastro" in p.flags

    def test_cc_ausente_fica_none_para_a_regra_decidir(self, cadastro):
        [p], _ = consolidar([reg(0, cc="")], cadastro)
        assert p.cc is None and p.cc_no_cadastro is None
