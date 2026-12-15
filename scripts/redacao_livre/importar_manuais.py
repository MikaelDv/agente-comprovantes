"""Importa as reescritas manuais da planilha para ``conjuntos/redacao_livre.csv``.

Leva só o id e o texto reescrito (nunca o original). Linhas com a coluna vazia são ignoradas;
reimportar substitui as manuais anteriores.

Uso: PYTHONPATH=src python scripts/redacao_livre/importar_manuais.py data/redacao_livre/para_reescrever.xlsx
"""
import csv
import sys
from pathlib import Path

from openpyxl import load_workbook

raiz = Path(__file__).resolve().parents[2]
destino = raiz / "conjuntos" / "redacao_livre.csv"
ws = load_workbook(sys.argv[1], read_only=True)["reescrever"]
linhas = list(ws.iter_rows(values_only=True))
cab = list(linhas[0])
iid, itx = cab.index("id_pedido"), cab.index("texto_reescrito")
novos = [(l[iid], str(l[itx]).strip()) for l in linhas[1:] if l[itx] and str(l[itx]).strip()]

with open(destino, encoding="utf-8", newline="") as f:
    atuais = [l for l in csv.DictReader(f) if l["origem"] != "manual"]
with open(destino, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id_pedido", "origem", "transformacoes", "texto_reescrito"])
    for l in atuais:
        w.writerow([l["id_pedido"], l["origem"], l["transformacoes"], l["texto_reescrito"]])
    for i, t in novos:
        w.writerow([i, "manual", "", t])
print(f"{len(novos)} reescritas manuais importadas -> {destino.relative_to(raiz)}")
