"""Reescrita por regra de pedidos do desenvolvimento, para o conjunto de redação livre.

Mantém os fatos do pedido original (fornecedor, data, valor, forma, folha) e muda a forma de
dizer: valor e dia por extenso, sinônimos para a forma de pagamento, "folha" dita de outro
jeito, nome sem âncora ("da", "para a") e frases que não seguem os modelos da base. Os fatos
vêm da extração determinística do texto original, que bate com o gabarito em 100% do dev.

As transformações aplicadas ficam registradas por pedido, para a análise dizer o que a
extração determinística não entende.
"""
from __future__ import annotations

import datetime as dt
import random

from agente.extracao import Extracao
from processamento.cadastro import Cadastro

_UNI = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez",
        "onze", "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito",
        "dezenove"]
_DEZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta",
        "noventa"]
_CEN = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos",
        "setecentos", "oitocentos", "novecentos"]
MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
              "setembro", "outubro", "novembro", "dezembro"]


def _ate_mil(n: int) -> str:
    if n < 20:
        return _UNI[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DEZ[d] + ("" if u == 0 else " e " + _UNI[u])
    if n == 100:
        return "cem"
    c, r = divmod(n, 100)
    return _CEN[c] + ("" if r == 0 else " e " + _ate_mil(r))


def inteiro_por_extenso(n: int) -> str:
    """Inteiro de 0 a 999.999.999 por extenso, em português do Brasil."""
    if not 0 <= n < 1_000_000_000:
        raise ValueError(n)
    if n < 1000:
        return _ate_mil(n)
    mi, resto = divmod(n, 1_000_000)
    mil, uni = divmod(resto, 1000)
    grupos = []  # (valor do grupo, texto)
    if mi:
        grupos.append((mi, "um milhão" if mi == 1 else _ate_mil(mi) + " milhões"))
    if mil:
        grupos.append((mil, "mil" if mil == 1 else _ate_mil(mil) + " mil"))
    if uni:
        grupos.append((uni, _ate_mil(uni)))
    # "e" antes do último grupo quando ele é menor que 100 ou centena redonda
    ultimo_val, ultimo = grupos[-1]
    if len(grupos) > 1 and (ultimo_val < 100 or ultimo_val % 100 == 0):
        return " ".join(t for _, t in grupos[:-1]) + " e " + ultimo
    return " ".join(t for _, t in grupos)


def reais_por_extenso(v: float) -> str:
    centavos = round(v * 100)
    r, c = divmod(centavos, 100)
    txt = []
    if r:
        txt.append(inteiro_por_extenso(r) + (" real" if r == 1 else
                                              (" de reais" if r % 1_000_000 == 0 else " reais")))
    if c:
        txt.append(inteiro_por_extenso(c) + (" centavo" if c == 1 else " centavos"))
    return " e ".join(txt) or "zero real"


def _aprox_por_extenso(lo: float, hi: float) -> str:
    centro = round((lo + hi) / 2)
    return "uns " + inteiro_por_extenso(centro) + " reais"


def _data_por_extenso(d: dt.date) -> str:
    return f"{inteiro_por_extenso(d.day) if d.day > 1 else 'primeiro'} de {MESES_NOME[d.month - 1]}"


FORMA_SINONIMO = {"PIX": "pela chave pix", "TED": "por transferência bancária",
                  "BOLETO": "pelo código de barras"}
FOLHA_SINONIMO = ["dos salários do pessoal", "do pagamento dos funcionários",
                  "da remuneração da equipe"]
MOLDES = [
    "{abre}{forn}: preciso do recibo{forma}{data}{valor}.",
    "Alguém consegue achar o papel que comprova o que pagamos a {forn}{data}{valor}{forma}?",
    "{abre}tenho que juntar na auditoria a prova do repasse a {forn}{valor}{data}{forma}.",
    "Me salva com uma coisa? É sobre {forn}{forma}{valor}{data}; preciso do documento.",
]
ABERTURAS = ["", "Pessoal, ", "Gente, ", "Olá, "]


def reescrever(e: Extracao, cad: Cadastro, rng: random.Random) -> tuple[str, list[str]]:
    """Texto novo com os mesmos fatos de ``e`` e a lista de transformações aplicadas."""
    tr = []
    if e.folha and e.fornecedor_tipo == "folha":
        forn = "a folha" if rng.random() < 0.3 else rng.choice(FOLHA_SINONIMO)
        tr.append("folha_mantida" if forn == "a folha" else "folha_sinonimo")
    elif len(e.fornecedores) == 1 and e.fornecedor_tipo in ("exato", "sem_sufixo", "parte_do_nome"):
        nome = cad.por_cnpj[e.fornecedores[0]].razao_social
        if rng.random() < 0.5:
            nome = nome.lower()
            tr.append("nome_minusculo")
        forn = nome
        tr.append("nome_sem_ancora")
    else:  # grafia aproximada, fora do cadastro, ambíguo: mantém a menção como estava
        forn = e.fornecedor_mencao or "o fornecedor"
        tr.append("mencao_original")
    if forn.startswith(("dos ", "do ", "da ")):
        forn_txt = forn.split(" ", 1)[1]
    else:
        forn_txt = forn

    valor = ""
    if e.valor_tipo == "exato":
        if rng.random() < 0.7:
            valor = ", no valor de " + reais_por_extenso(e.valor_min)
            tr.append("valor_por_extenso")
        else:
            num = f"{e.valor_min:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            valor = f", R$ {num}"
            tr.append("valor_numerico")
    elif e.valor_tipo == "aproximado":
        valor = ", " + _aprox_por_extenso(e.valor_min, e.valor_max)
        tr.append("valor_aproximado_por_extenso")

    data = ""
    if e.data_tipo == "dia":
        if rng.random() < 0.7:
            data = " no dia " + _data_por_extenso(e.data_min)
            tr.append("dia_por_extenso")
        else:
            data = f" em {e.data_min:%d/%m}"
            tr.append("dia_numerico")
    elif e.data_tipo == "mes":
        data = " lá em " + MESES_NOME[e.data_min.month - 1]
        tr.append("mes_mantido")
    elif e.data_tipo == "relativa":
        data = ", ontem"
        tr.append("ontem_mantido")

    forma = ""
    if e.forma:
        if rng.random() < 0.7:
            forma = " " + FORMA_SINONIMO[e.forma]
            tr.append("forma_sinonimo")
        else:
            forma = " via " + e.forma.lower()
            tr.append("forma_mantida")

    molde = rng.choice(MOLDES)
    abre = rng.choice(ABERTURAS)
    texto = molde.format(abre=abre, forn=forn_txt, forma=forma, data=data, valor=valor)
    texto = texto.replace(" ,", ",").replace(",,", ",").replace(":,", ":").replace("?,", "?")
    texto = texto[0].upper() + texto[1:]
    return texto, tr
