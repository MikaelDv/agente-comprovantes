import datetime as dt

from processamento.deteccao import decodificar, detectar_formato
from processamento.leitor_xml import ler_xml

V1 = """  <pagamento>
    <protocolo>PAG-2026-000001</protocolo>
    <dataPagamento>07-jan-2026</dataPagamento>
    <valor moeda="BRL">R$ 1.234,56</valor>
    <tipo>Transferência PIX</tipo>
    <favorecido><nome>Alfa Teste Ltda</nome><cnpj>99.900.001/0001-00</cnpj></favorecido>
    <contaDestino banco="001" agencia="1234" conta="56789-0"/>
    <centroCusto>CC-MKT-01</centroCusto>
    <descricao>Teste</descricao>
    <autenticacao>ABC123</autenticacao>
  </pagamento>
"""
V2 = """  <Registro protocolo="PAG-2026-000002" data="08/01/26" vlr="99.10" forma="Bol."><Fav cnpj="99.900.003/0001-00">Beta Ensaio S.A.</Fav><CC>CC-FIN-01</CC><CodBarras>{cb}</CodBarras><Obs>x</Obs></Registro>
""".replace("{cb}", "1" * 47)


def ler(corpo, raiz="comprovantes", declaracao="UTF-8", encoding="utf-8"):
    texto = f'<?xml version="1.0" encoding="{declaracao}"?>\n<{raiz}>\n{corpo}</{raiz}>\n'
    bruto = texto.encode(encoding)
    assert detectar_formato(bruto) == "xml"
    t, enc = decodificar(bruto)
    return ler_xml(t, arquivo="a.xml", caminho="comprovantes/xml/a.xml", encoding=enc)


def test_v1_completo():
    [r] = ler(V1)
    assert (r.layout, r.protocolo, r.data, r.valor, r.forma) == ("xml_v1", "PAG-2026-000001", dt.date(2026, 1, 7), 1234.56, "PIX")
    assert (r.favorecido, r.cnpj, r.cc, r.conta, r.via) == ("Alfa Teste Ltda", "99900001000100", "CC-MKT-01", "001/1234/56789-0", 1)
    assert r.flags == []


def test_v2_completo_com_boleto():
    [r] = ler(V2, raiz="Lote")
    assert (r.layout, r.protocolo, r.data, r.valor, r.forma, r.conta) == (
        "xml_v2", "PAG-2026-000002", dt.date(2026, 1, 8), 99.10, "BOLETO", "BOL:" + "1" * 47)


def test_arquivo_misto_preserva_ordem():
    regs = ler(V1 + V2 + V1.replace("000001", "000003"), raiz="lote")
    assert [r.layout for r in regs] == ["xml_v1", "xml_v2", "xml_v1"]
    assert [r.linha for r in regs] == [1, 2, 3]


def test_segunda_via_v1_como_primeiro_filho():
    corpo = V1.replace("<pagamento>\n", '<pagamento>\n    <segundaVia emitidoEm="10/01/2026"/>\n')
    [r] = ler(corpo)
    assert r.via == 2 and r.emitido == "10/01/2026"


def test_segunda_via_v2():
    [r] = ler(V2.replace('forma="Bol."', 'forma="Bol." via="2" emitido="17/01/2026"'), raiz="Lote")
    assert r.via == 2 and r.emitido == "17/01/2026"


def test_e_comercial_sem_escape_nao_derruba_o_arquivo():
    regs = ler(V1.replace("Alfa Teste Ltda", "Silva & Souza Ltda") + V2, raiz="lote")
    assert len(regs) == 2
    assert regs[0].favorecido == "Silva & Souza Ltda"
    assert "xml_e_comercial_sem_escape" in regs[0].flags


def test_e_comercial_escapado_e_decodificado_sem_flag():
    [r] = ler(V1.replace("Alfa Teste Ltda", "Silva &amp; Souza Ltda"))
    assert r.favorecido == "Silva & Souza Ltda" and r.flags == []


def test_cc_sem_fechamento():
    [r] = ler(V2.replace("<CC>CC-FIN-01</CC>", "<CC>CC-FIN-01"), raiz="Lote")
    assert r.cc == "CC-FIN-01" and "xml_sem_fechamento_CC" in r.flags


def test_cc_vazio_sem_fechamento_vira_ausente():
    [r] = ler(V2.replace("<CC>CC-FIN-01</CC>", "<CC>"), raiz="Lote")
    assert r.cc is None and "cc_ausente" in r.flags


def test_tipo_sem_fechamento():
    [r] = ler(V1.replace("<tipo>Transferência PIX</tipo>", "<tipo>Pix"))
    assert r.forma == "PIX" and r.favorecido == "Alfa Teste Ltda"
    assert "xml_sem_fechamento_tipo" in r.flags


def test_elemento_ausente_e_auto_fechado():
    corpo = V1.replace("    <centroCusto>CC-MKT-01</centroCusto>\n", "").replace("<cnpj>99.900.001/0001-00</cnpj>", "<cnpj/>")
    [r] = ler(corpo)
    assert r.cc is None and r.cnpj is None
    assert "cc_ausente" in r.flags and "cnpj_ausente" in r.flags
    assert not any(f.startswith("xml_sem_fechamento") for f in r.flags)


def test_arquivo_cortado_no_fim():
    texto = '<?xml version="1.0" encoding="UTF-8"?>\n<Lote>\n' + V2 + '  <Registro protocolo="PAG-'
    regs = ler_xml(texto, arquivo="a.xml", caminho="x", encoding="utf-8")
    assert len(regs) == 2
    assert regs[0].flags == [] and regs[0].protocolo == "PAG-2026-000002"
    assert regs[1].protocolo is None and "xml_registro_truncado" in regs[1].flags


def test_declaracao_iso_com_bytes_utf8_nao_gera_mojibake():
    [r] = ler(V1, declaracao="ISO-8859-1", encoding="utf-8")
    assert r.forma == "PIX" and r.encoding == "utf-8"


def test_arquivo_realmente_em_cp1252():
    [r] = ler(V1.replace("Alfa Teste Ltda", "Gama Exemplo Comunicação EPP"), declaracao="ISO-8859-1", encoding="cp1252")
    assert r.favorecido == "Gama Exemplo Comunicação EPP" and r.encoding == "cp1252"
