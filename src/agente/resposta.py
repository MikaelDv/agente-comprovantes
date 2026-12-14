"""Rascunho da resposta ao solicitante e validador da política (regra 4 e formato).

Modelos fixos, sem LLM. O validador roda sobre todo rascunho; se reprovar, o pedido vira
escalar com uma mensagem genérica (o erro fica registrado nas flags).

O que o validador exige:
- até 5 linhas, não vazio;
- nenhuma sequência de 5 ou mais dígitos fora o protocolo do envio (pega conta completa e
  código de barras); a conta, se aparecer, só pelos 4 últimos dígitos;
- em pedir_informacao e escalar: nenhum protocolo, nenhum valor em R$ e nenhuma data. O texto
  só diz o que falta (ou que o financeiro vai retornar), sem revelar candidatos;
- em enviar: cita fornecedor, data (ou que a data não está registrada) e valor do pagamento.
"""
from __future__ import annotations

import re

from processamento.cadastro import Cadastro

from .extracao import Extracao
from .regras import Decisao

GENERICA = ("Olá! Recebemos seu pedido de comprovante. O financeiro vai analisar e retornar "
            "em breve.")


def brl(v: float) -> str:
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def final_conta(conta: str | None) -> str | None:
    if not conta or conta.startswith("BOL:"):
        return None
    d = re.sub(r"\D", "", conta)
    return d[-4:] if len(d) >= 4 else None


def _o_que_falta(e: Extracao) -> str:
    if e.valor_tipo is None and e.data_tipo is None:
        return "a data ou o valor do pagamento"
    if e.valor_tipo is None:
        return "o valor do pagamento" if e.data_tipo == "dia" else "o dia ou o valor do pagamento"
    if e.data_tipo is None or e.data_tipo == "mes":
        return "a data do pagamento"
    return "a forma de pagamento (PIX, TED ou boleto) ou o número do protocolo"


def redigir(d: Decisao, e: Extracao, nome: str | None, cad: Cadastro) -> str:
    ola = f"Olá, {nome.split()[0]}!" if nome else "Olá!"
    if d.acao == "enviar":
        p = d.pagamento
        f = cad.por_cnpj.get(p.fornecedor_cnpj or "")
        forn = f.razao_social if f else (p.favorecido or "fornecedor")
        data = p.data.strftime("%d/%m/%Y") if p.data else "data não registrada no comprovante"
        valor = brl(p.valor) if p.valor is not None else "valor não registrado no comprovante"
        linhas = [f"{ola} Segue o comprovante do pagamento a {forn}.",
                  f"Data: {data}. Valor: {valor}. Protocolo: {p.protocolo}."]
        if p.forma == "BOLETO":
            linhas.append("Forma: boleto (o código de barras é omitido por segurança).")
        elif p.forma:
            fim = final_conta(p.conta)
            linhas.append(f"Forma: {p.forma}" + (f", conta de destino com final {fim}." if fim else "."))
        return "\n".join(linhas)
    if d.acao == "pedir_informacao":
        unico = cad.por_cnpj.get(e.fornecedores[0]) if len(e.fornecedores) == 1 else None
        nome_forn = unico.razao_social if unico else e.fornecedor_mencao
        mencao = "da folha de pagamento" if e.folha else (f"para {nome_forn}" if nome_forn else "citado")
        return (f"{ola} Encontrei mais de um pagamento que pode corresponder ao seu pedido {mencao}.\n"
                f"Para localizar o comprovante certo, pode me informar {_o_que_falta(e)}?")
    if d.motivo.startswith(("Nenhum", "Só há", "Único candidato")):
        return (f"{ola} Não localizei um comprovante que corresponda aos dados informados.\n"
                "O financeiro vai verificar e retornar para você.")
    return (f"{ola} Seu pedido precisa de uma validação do financeiro antes do envio.\n"
            "O financeiro vai analisar e retornar para você.")


RE_DATA = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b")
RE_VALOR = re.compile(r"R\$\s*\d|\b\d{1,3}(?:\.\d{3})*,\d{2}\b")
RE_PROT = re.compile(r"PAG-\d{4}-\d{6}")


def validar(texto: str, d: Decisao) -> list[str]:
    erros = []
    linhas = [l for l in texto.splitlines() if l.strip()]
    if not linhas:
        erros.append("vazia")
    if len(linhas) > 5:
        erros.append("mais_de_5_linhas")
    # tira o que pode ter dígitos legitimamente (protocolo do envio, datas, valores em R$) e junta
    # dígitos separados por . / - espaço: o que sobrar com 5+ dígitos é conta ou código de barras
    resto = RE_PROT.sub("", texto) if d.acao == "enviar" else texto
    resto = re.sub(r"R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}", "", RE_DATA.sub("", resto))
    if re.search(r"\d{5,}", re.sub(r"(?<=\d)[./ -](?=\d)", "", resto)):
        erros.append("sequencia_longa_de_digitos")
    p = d.pagamento
    if p is not None and p.conta and not p.conta.startswith("BOL:"):
        dig = re.sub(r"\D", "", p.conta)
        if len(dig) > 4 and dig[:-4] in re.sub(r"\D", "", texto):
            erros.append("conta_alem_dos_4_ultimos")
    if p is not None and p.conta and p.conta.startswith("BOL:") and p.conta[4:] in re.sub(r"\D", "", texto):
        erros.append("codigo_de_barras")
    if d.acao in ("pedir_informacao", "escalar"):
        if RE_PROT.search(texto):
            erros.append("protocolo_em_resposta_sem_envio")
        if RE_VALOR.search(texto):
            erros.append("valor_em_resposta_sem_envio")
        if RE_DATA.search(texto):
            erros.append("data_em_resposta_sem_envio")
    if d.acao == "enviar" and p is not None:
        if p.valor is not None and brl(p.valor) not in texto:
            erros.append("envio_sem_valor")
        if p.data is not None and p.data.strftime("%d/%m/%Y") not in texto:
            erros.append("envio_sem_data")
    return erros
