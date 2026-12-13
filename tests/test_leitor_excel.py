import datetime as dt
import io
from collections import Counter

import openpyxl

from processamento.deteccao import detectar_formato
from processamento.leitor_excel import ler_xlsx

VOC_A = ["Protocolo", "Data", "Valor", "Favorecido", "CNPJ", "Centro de Custo", "Forma", "Conta destino", "Via"]
VOC_C = ["Meio de pagamento", "Valor (R$)", "Emissão", "CNPJ/CPF", "C. Custo", "Fornecedor",
         "Dados bancários", "Dt. Pagamento", "ID"]


def planilha(abas: dict) -> bytes:
    """abas: nome -> (linhas_antes_do_cabecalho, cabecalho, linhas, oculta)"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, (antes, cab, linhas, oculta) in abas.items():
        ws = wb.create_sheet(nome)
        for l in antes:
            ws.append(l)
        if antes:
            ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=4)
        if cab:
            ws.append(cab)
        for l in linhas:
            ws.append(l)
        if oculta:
            ws.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ler(bruto):
    assert detectar_formato(bruto) == "xlsx"
    desc = Counter()
    return ler_xlsx(bruto, arquivo="p.xlsx", caminho="x", descartes=desc), desc


def test_cabecalho_na_linha_5_com_titulo_mesclado_e_total():
    linhas = [
        ["PAG-2026-000001", "16/03/2026", 8005.66, "Alfa Teste Ltda", "99.900.001/0001-00", "CC-MKT-01", "TED", "260/9225/56370-5", "1ª via"],
        ["PAG-2026-000002", dt.datetime(2026, 3, 17), "R$ 1.340,88", "Beta Ensaio S.A.", "99.900.003/0001-00", "cc-fin-01", "pix", "001/0001/00001-1", "2ª via"],
        [None, None, None, None, None, None, None, "TOTAL", 9346.54],
    ]
    bruto = planilha({"Mar-26": ([["Controle de pagamentos"], ["gerado em ..."], []], VOC_A, linhas, False)})
    regs, desc = ler(bruto)
    assert len(regs) == 2 and desc["xlsx_linha_total"] == 1
    a, b = regs
    assert (a.protocolo, a.data, a.valor, a.via, a.aba, a.linha) == ("PAG-2026-000001", dt.date(2026, 3, 16), 8005.66, 1, "Mar-26", 5)
    assert (b.data, b.valor, b.cc, b.via) == (dt.date(2026, 3, 17), 1340.88, "CC-FIN-01", 2)


def test_vocabulario_c_em_outra_ordem_com_serial_do_excel():
    linha = ["Boleto", 10708, "1ª via", "99.900.004/0001-00", "C. qualquer", "Gama Exemplo Comunicação EPP",
             "BOL:" + "2" * 47, 46035, "PAG-2026-000003"]
    regs, _ = ler(planilha({"Jan-26": ([], VOC_C, [linha], False)}))
    [r] = regs
    assert (r.protocolo, r.data, r.valor, r.forma, r.favorecido) == (
        "PAG-2026-000003", dt.date(2026, 1, 13), 10708.0, "BOLETO", "Gama Exemplo Comunicação EPP")
    assert r.cc is None and "cc_truncado" in r.flags


def test_aba_auxiliar_oculta_e_ignorada_e_abas_irmas_sao_lidas():
    linha = ["PAG-2026-000004", "2026-10-20", 1.0, "Alfa Teste Ltda", "99.900.001/0001-00", "CC-MKT-01", "PIX", "001/0001/00001-1", "1ª via"]
    bruto = planilha({
        "Out-26": ([], VOC_A, [linha], False),
        "Out-26'": ([], VOC_A, [["PAG-2026-000005", *linha[1:]]], False),
        "aux": ([], None, [["forma", "codigo"], ["Pix", "PIX"]], True),
    })
    regs, desc = ler(bruto)
    assert [r.protocolo for r in regs] == ["PAG-2026-000004", "PAG-2026-000005"]
    assert [r.aba for r in regs] == ["Out-26", "Out-26'"]
    assert desc["xlsx_aba_sem_cabecalho"] == 1


def test_data_impossivel_em_texto():
    linha = ["PAG-2026-000006", "15/13/2026", 1.0, "Alfa Teste Ltda", None, None, "TED", None, None]
    [r], _ = ler(planilha({"A": ([], VOC_A, [linha], False)}))
    assert r.data is None
    assert {"data_impossivel", "cnpj_ausente", "cc_ausente", "via_ausente"} <= set(r.flags)
