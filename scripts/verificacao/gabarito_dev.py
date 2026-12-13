"""Confere a consolidação contra a parte de DESENVOLVIMENTO do gabarito (140). Não lê a conferência.

1. Composição das linhas do gabarito que têm arquivo, e se o arquivo do pagamento consolidado
   (escolhido pela regra de vias) é o mesmo do gabarito. A comparação parte do protocolo do
   gabarito: NÃO é resultado de ponta a ponta (o agente ainda não existe).
2. Situação do centro de custo dos protocolos do gabarito (citados na coluna protocolo e nas
   listas de candidatos do motivo), para a decisão "CC fora do cadastro -> escalar".

Uso: PYTHONPATH=src python scripts/verificacao/gabarito_dev.py data/interim
Imprime contagens; ids de pedido só quando o caso é raro e precisa ser olhado.
"""
import csv
import re
import sys
from collections import Counter
from pathlib import Path

from avaliacao.particao import carregar

interim = Path(sys.argv[1])
dev, _ = carregar()
pags = {p["protocolo"]: p for p in csv.DictReader(open(interim / "pagamentos.csv", encoding="utf-8"))}


def situacao_cc(p):
    if p is None:
        return "protocolo_ausente_dos_pagamentos"
    if not p["cc"]:
        return "sem_cc"
    return "cc_no_cadastro" if p["cc_no_cadastro"] == "True" else "cc_fora_cadastro"


print("dev:", len(dev), dict(Counter(l["acao"] for l in dev)))
comp = Counter()
iguais = Counter()
for l in dev:
    comp[(l["acao"], "com_protocolo" if l["protocolo"] else "sem_protocolo",
          "com_arquivo" if l["arquivo"] else "sem_arquivo")] += 1
    if l["arquivo"]:
        p = pags.get(l["protocolo"])
        iguais[(l["acao"], p is not None and p["arquivo"] == l["arquivo"])] += 1
print("\ncomposição (acao, protocolo, arquivo):")
for k, v in sorted(comp.items()):
    print(f"  {v:3d}  {k}")
print("\narquivo do consolidado == arquivo do gabarito (acao, igual):")
for k, v in sorted(iguais.items()):
    print(f"  {v:3d}  {k}")

print("\nmotivos por ação:")
for k, v in sorted(Counter((l["acao"], re.sub(r"CC-\w+-\d+|área [^;.]+", "<x>", l["motivo"])[:90])
                           for l in dev).items()):
    print(f"  {v:3d}  {k}")

print("\ncentro de custo dos protocolos citados no gabarito (acao, origem, situação):")
cc = Counter()
fora = []
for l in dev:
    # em pedir_informacao a coluna protocolo traz a lista de candidatos "A | B | ..."
    citados = [("coluna", x) for x in re.findall(r"PAG-\d{4}-\d{6}", l["protocolo"])]
    citados += [("motivo", x) for x in re.findall(r"PAG-\d{4}-\d{6}", l["motivo"])]
    for origem, prot in citados:
        s = situacao_cc(pags.get(prot))
        cc[(l["acao"], origem, s)] += 1
        if s == "cc_fora_cadastro":
            fora.append((l["id_pedido"], l["acao"], origem))
for k, v in sorted(cc.items()):
    print(f"  {v:3d}  {k}")
print("\npedidos dev cujo protocolo citado tem CC fora do cadastro:", fora or "nenhum")
print("motivos que citam centro de custo:",
      Counter(l["acao"] for l in dev if re.search(r"centro de custo|CC-", l["motivo"], re.I)))
