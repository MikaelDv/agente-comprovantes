"""Acerto da extração na parte de DESENVOLVIMENTO do gabarito (140). Não lê a conferência.

Para os pedidos cujo gabarito aponta um pagamento (enviar e escalar por área não dona) ou uma
lista de candidatos (pedir_informacao), confere se o que foi extraído do texto é compatível com o
pagamento: fornecedor entre os candidatos, valor dentro do intervalo, data dentro do intervalo,
forma igual. Também refaz a verificação da decisão 1: algum pedido dev tem candidato compatível
com centro de custo fora do cadastro?

Uso: PYTHONPATH=src python scripts/verificacao/extracao_dev.py data/raw data/interim
"""
import csv
import datetime as dt
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from agente.ler_pedidos import extrair_todos
from avaliacao.particao import carregar

base, interim = Path(sys.argv[1]), Path(sys.argv[2])
dev, _ = carregar(base / "treino" / "respostas_treino.csv")
_, _, pares = extrair_todos(base)
ext = {p.id_pedido: e for p, e in pares}
pags = list(csv.DictReader(open(interim / "pagamentos.csv", encoding="utf-8")))
por_prot = {p["protocolo"]: p for p in pags}
por_forn = defaultdict(list)
for p in pags:
    por_forn[p["fornecedor_cnpj"]].append(p)


def compat(e, p):
    """Situação de cada campo do pedido frente ao pagamento: ok | diverge | desconhecido | nao_pedido."""
    s = {"fornecedor": "ok" if p["fornecedor_cnpj"] in e.fornecedores else
         ("nao_pedido" if not e.fornecedores else "diverge")}
    if e.valor_tipo is None:
        s["valor"] = "nao_pedido"
    elif not p["valor"]:
        s["valor"] = "desconhecido"
    else:
        s["valor"] = "ok" if e.valor_min - 0.005 <= float(p["valor"]) <= e.valor_max + 0.005 else "diverge"
    if e.data_tipo is None:
        s["data"] = "nao_pedido"
    elif not p["data"]:
        s["data"] = "desconhecido"
    else:
        s["data"] = "ok" if e.data_min <= dt.date.fromisoformat(p["data"]) <= e.data_max else "diverge"
    s["forma"] = "nao_pedido" if not e.forma else ("ok" if e.forma == p["forma"] else "diverge")
    return s


c = Counter()
divergentes = []
for l in dev:
    e = ext[l["id_pedido"]]
    c[("tipo_fornecedor", l["acao"], e.fornecedor_tipo)] += 1
    prots = re.findall(r"PAG-\d{4}-\d{6}", l["protocolo"])
    for prot in prots:
        p = por_prot.get(prot)
        if p is None:
            c[("protocolo_sem_pagamento", l["acao"])] += 1
            continue
        for campo, sit in compat(e, p).items():
            c[(campo, l["acao"], sit)] += 1
            if sit == "diverge":
                divergentes.append((l["id_pedido"], l["acao"], campo, e.fornecedor_tipo, e.data_tipo, e.valor_tipo))

print("Tipo de fornecedor extraído, por ação do gabarito:")
for k, v in sorted(c.items()):
    if k[0] == "tipo_fornecedor":
        print(f"  {v:3d}  {k[1]:17s} {k[2]}")
print("\nCompatibilidade extração x pagamento(s) do gabarito (por protocolo citado):")
for campo in ("fornecedor", "valor", "data", "forma"):
    print(f"  {campo}:", {f"{k[1]}/{k[2]}": v for k, v in sorted(c.items(), key=str)
                          if len(k) == 3 and k[0] == campo})
print("  protocolos do gabarito sem pagamento:", {k[1]: v for k, v in c.items()
                                                  if k[0] == "protocolo_sem_pagamento"})
print("\nDivergências (id, ação, campo, tipo fornecedor, tipo data, tipo valor):")
for d in divergentes:
    print("  ", d)

# decisão 1: candidatos compatíveis com CC fora do cadastro
print("\nDecisão 1 - pedidos dev com algum candidato compatível de CC fora do cadastro:")
achou = Counter()
for l in dev:
    e = ext[l["id_pedido"]]
    cands = [p for f in e.fornecedores for p in por_forn.get(f, [])]
    compat_ = [p for p in cands if all(v in ("ok", "desconhecido", "nao_pedido")
                                       for k, v in compat(e, p).items())]
    fora = [p for p in compat_ if p["cc"] and p["cc_no_cadastro"] == "False"]
    if fora:
        achou[l["acao"]] += 1
        print("  ", l["id_pedido"], l["acao"], f"compatíveis={len(compat_)}", f"cc_fora={len(fora)}",
              "| motivo:", re.sub(r"CC-\w+-\d+", "CC-x", l["motivo"])[:70])
print("  total por ação:", dict(achou) or "nenhum")
