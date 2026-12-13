import datetime as dt
from collections import Counter

from processamento.deteccao import decodificar, detectar_formato
from processamento.leitor_txt import ler_txt

CAB = "protocolo;data;valor;favorecido;cnpj;centro_custo;forma;conta_destino;via"
PV1 = "PAG-2026-000001;08-jun-2026;R$ 4.101,12;Alfa Teste Ltda;99.900.001/0001-00;CC-MKT-01;TED;001/1234/56789-0;1"
PV2 = "PAG-2026-000002;10/06/26;1234,56;Beta Ensaio S.A.;99.900.003/0001-00;CC-FIN-01;pix;237/0001/11111-1;2"
PIPE1 = "2026-07-02|Alfa Teste Ltda|99.900.001/0001-00|5073,90|Transf. TED|CC-MKT-01|PAG-2026-000010|1|001/1706/12631-5"


def fixo(data="20261014", valor="0000000816588", cnpj="99900001000100", nome="ALFA TESTE LTDA",
         cc="CC-MKT-01", prot="PAG2026000020", forma="PIX", via="1"):
    linha = f"{data}{valor}{cnpj}{nome:<40}{cc:<10}{prot:<14}{forma}{via}"
    assert len(linha) == 103
    return linha


def ler(linhas, encoding="utf-8", eol="\n"):
    bruto = eol.join(linhas).encode(encoding) + eol.encode()
    assert detectar_formato(bruto) == "txt"
    texto, enc = decodificar(bruto)
    desc = Counter()
    return ler_txt(texto, arquivo="a.txt", caminho="x", encoding=enc, descartes=desc), desc


def test_ponto_e_virgula_com_cabecalho():
    (a, b), desc = ler([CAB, PV1, PV2])
    assert (a.layout, a.protocolo, a.data, a.valor, a.forma, a.via) == ("txt_pv", "PAG-2026-000001", dt.date(2026, 6, 8), 4101.12, "TED", 1)
    assert (b.data, b.valor, b.via) == (dt.date(2026, 6, 10), 1234.56, 2)
    assert desc["txt_cabecalho"] == 1 and a.flags == []


def test_cp1252_e_crlf():
    (r,), _ = ler([CAB, PV1.replace("Alfa Teste Ltda", "Gama Exemplo Comunicação EPP")], encoding="cp1252", eol="\r\n")
    assert r.favorecido == "Gama Exemplo Comunicação EPP" and r.encoding == "cp1252"


def test_cabecalho_repetido_trailer_e_linhas_vazias_sao_descartados():
    regs, desc = ler([CAB, PV1, "", CAB, PV2, "TOTAL;2;5335.68"])
    assert len(regs) == 2
    assert desc == Counter({"txt_cabecalho": 2, "txt_linha_vazia": 1, "txt_trailer_total": 1})


def test_pipe_sem_cabecalho():
    (r,), _ = ler([PIPE1, "TOTAL|1|5073.90"])
    assert (r.layout, r.protocolo, r.data, r.valor, r.cc, r.conta) == (
        "txt_pipe", "PAG-2026-000010", dt.date(2026, 7, 2), 5073.90, "CC-MKT-01", "001/1706/12631-5")


def test_pipe_com_delimitador_duplicado():
    (r,), _ = ler([PIPE1.replace("2026-07-02|", "2026-07-02||")])
    assert r.favorecido == "Alfa Teste Ltda" and r.protocolo == "PAG-2026-000010"
    assert "txt_delimitador_duplicado" in r.flags


def test_largura_fixa():
    regs, desc = ler([fixo(), fixo(prot="PAG2026000021", valor="-000000727004", via="2"), "99999999TOTAL 000000002"])
    a, b = regs
    assert (a.layout, a.protocolo, a.data, a.valor, a.cnpj, a.favorecido, a.cc, a.forma, a.conta) == (
        "txt_fixo", "PAG-2026-000020", dt.date(2026, 10, 14), 8165.88, "99900001000100", "ALFA TESTE LTDA", "CC-MKT-01", "PIX", None)
    assert (b.valor, b.via) == (-7270.04, 2) and "valor_negativo" in b.flags
    assert desc["txt_trailer_total"] == 1
    assert not any(f.startswith("favorecido") or f.startswith("conta") for f in a.flags)


def test_largura_fixa_truncada_aproveita_so_campos_inteiros():
    linha = fixo()[:80]       # corta no meio do centro de custo
    _, r = ler([fixo(), linha])[0]
    assert r.cnpj == "99900001000100" and r.favorecido == "ALFA TESTE LTDA"
    assert r.cc is None and r.protocolo is None
    assert "txt_linha_truncada" in r.flags and "txt_campo_cortado_cc" in r.flags


class TestCamposColados:
    def _um(self, linha):
        (r,), _ = ler([CAB, linha])
        return r

    def test_protocolo_e_data(self):
        r = self._um(PV1.replace("PAG-2026-000001;", "PAG-2026-000001"))
        assert (r.protocolo, r.data) == ("PAG-2026-000001", dt.date(2026, 6, 8))
        assert "txt_campos_colados_protocolo+data" in r.flags

    def test_data_e_valor(self):
        r = self._um(PV1.replace("08-jun-2026;", "08-jun-2026"))
        assert (r.data, r.valor) == (dt.date(2026, 6, 8), 4101.12)

    def test_valor_e_favorecido(self):
        r = self._um(PV1.replace("4.101,12;", "4.101,12"))
        assert (r.valor, r.favorecido) == (4101.12, "Alfa Teste Ltda")

    def test_favorecido_e_cnpj(self):
        r = self._um(PV1.replace("Ltda;", "Ltda"))
        assert (r.favorecido, r.cnpj) == ("Alfa Teste Ltda", "99900001000100")

    def test_data_curta_e_valor_ambiguos_nao_sao_chutados(self):
        # "10/06/261234,56" = 10/06/26 + 1234,56 ou 10/06/2612 (ano inválido) + 34,56
        r = self._um(PV2.replace("10/06/26;", "10/06/26"))
        assert (r.data, r.valor) == (dt.date(2026, 6, 10), 1234.56)

    def test_desempate_pelo_ano_esperado(self):
        # 22/07/2026 + 3.259,25  ou  22/07/20 + 263.259,25: só a primeira cai em 2026
        r = self._um(PV1.replace("08-jun-2026;R$ 4.101,12", "22/07/20263.259,25"))
        assert (r.data, r.valor) == (dt.date(2026, 7, 22), 3259.25)
        assert "txt_campos_colados_data+valor_desempate_por_ano" in r.flags

    def test_irrecuperavel_salva_so_o_protocolo(self):
        (_, r), _ = ler([CAB, PV1, "PAG-2026-000001;lixo;a;b;c;d;e"])
        assert r.protocolo == "PAG-2026-000001" and r.valor is None
        assert "txt_linha_irrecuperavel" in r.flags
