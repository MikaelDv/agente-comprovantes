import json

from processamento.pedidos import ler_csv, ler_email, ler_slack, separar_corpo_email


def test_csv_area_vem_do_cadastro(cadastro):
    bruto = ("id_pedido,data_hora,solicitante,email,area,texto\n"
             'PED-0001,2026-11-02 08:05,Pessoa Um,pessoa.um@exemplo.example,Tech,"Oi, preciso do comprovante."\n').encode()
    [p] = ler_csv(bruto, cadastro)
    assert (p.id_pedido, p.canal, p.area, p.area_informada) == ("PED-0001", "csv", "Marketing", "Tech")
    assert "area_informada_difere_cadastro" in p.flags


def test_slack_pelo_id(cadastro):
    bruto = json.dumps({"channel": "#x", "messages": [
        {"pedido_id": "PED-0002", "ts": "1794859380.0", "user": "U002TESTE", "user_name": "Pessoa Dois", "text": "oi"},
        {"pedido_id": "PED-0003", "ts": "1794859380.0", "user": "U999", "user_name": "Pessoa Dois", "text": "oi"},
    ]}).encode()
    a, b = ler_slack(bruto, cadastro)
    assert (a.area, a.solicitante) == ("Tech", "Pessoa Dois")
    # nome bate, id não: não confia no nome
    assert b.area is None and "solicitante_fora_cadastro" in b.flags


def test_email_corpo_assinatura_e_nome_sem_rfc2047(cadastro):
    corpo = "Olá, time financeiro,\n\nPodem me mandar o comprovante da Alfa Teste Ltda?\n\nObrigado,\nPessoa Um\nMarketing\n"
    cab = "From: Pessóa Um <pessoa.um@exemplo.example>\nTo: financeiro@exemplo.example\nSubject: Pedido\n" \
          "Date: Mon, 09 Nov 2026 15:56:00 -0300\nMessage-ID: <ped-0004@exemplo.example>\nMIME-Version: 1.0\n" \
          "Content-Type: text/plain; charset=UTF-8\n\n"
    p = ler_email((cab + corpo).encode("utf-8"), "PED-0004", cadastro)
    assert p.texto == "Podem me mandar o comprovante da Alfa Teste Ltda?"
    assert (p.area, p.area_informada) == ("Marketing", "Marketing")
    assert p.nome_informado == "Pessóa Um" and "email_nome_sem_rfc2047" in p.flags


def test_separar_corpo_sem_assinatura():
    assert separar_corpo_email("Preciso do comprovante X.", {"RH"}) == ("Preciso do comprovante X.", None)
