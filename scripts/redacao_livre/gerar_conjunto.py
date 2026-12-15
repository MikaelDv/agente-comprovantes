"""Gera o conjunto de redação livre a partir da parte de DESENVOLVIMENTO do gabarito.

- 20 pedidos para reescrita manual, cobrindo as três ações e os três canais (2 por combinação
  ação x canal, mais 2 de enviar): planilha em ``data/redacao_livre/para_reescrever.xlsx``, com o
  texto original e uma coluna vazia. Fica fora do git, porque tem o texto original.
- 40 outros pedidos do dev reescritos por regra (``avaliacao.reescrita``), marcados como
  sintéticos: ``conjuntos/redacao_livre.csv``, só com id, origem, transformações e texto
  reescrito. Este arquivo entra no repositório.

A escolha é determinística (hash do id com sal próprio) e não usa a conferência final.

Uso: PYTHONPATH=src python scripts/redacao_livre/gerar_conjunto.py data/raw
"""
import csv
import hashlib
import random
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from agente.extracao import Extrator
from avaliacao.particao import carregar as carregar_particao
from avaliacao.reescrita import reescrever
from processamento.cadastro import carregar_cadastro
from processamento.pedidos import carregar_pedidos

SAL = "agente-comprovantes/redacao-livre-v1"
ACOES = ["enviar", "pedir_informacao", "escalar"]
CANAIS = ["csv", "slack", "email"]

base = Path(sys.argv[1])
raiz = Path(__file__).resolve().parents[2]
dev, _ = carregar_particao(base / "treino" / "respostas_treino.csv")
acao = {g["id_pedido"]: g["acao"] for g in dev}
cad = carregar_cadastro(base / "centros_de_custo.xlsx")
pedidos = {p.id_pedido: p for p in carregar_pedidos(base, cad) if p.id_pedido in acao}
ext = Extrator(cad)


def chave(i):
    return hashlib.sha256(f"{SAL}|{i}".encode()).hexdigest()


celulas = defaultdict(list)
for i, p in pedidos.items():
    celulas[(acao[i], p.canal)].append(i)
for k in celulas:
    celulas[k].sort(key=chave)

# 20 manuais: 2 por célula (18) + 2 de enviar (csv e slack, as células maiores)
manuais = []
for a in ACOES:
    for c in CANAIS:
        manuais += celulas[(a, c)][:2]
manuais += [celulas[("enviar", "csv")][2], celulas[("enviar", "slack")][2]]
usados = set(manuais)

# 40 sintéticos: rodízio pelas 9 células, com os que sobraram
sinteticos, pos = [], defaultdict(int)
while len(sinteticos) < 40:
    for a in ACOES:
        for c in CANAIS:
            fila = [i for i in celulas[(a, c)] if i not in usados]
            if pos[(a, c)] < len(fila) and len(sinteticos) < 40:
                sinteticos.append(fila[pos[(a, c)]])
                pos[(a, c)] += 1


def fatos(e):
    f = []
    if e.folha:
        f.append("folha")
    elif e.fornecedor_mencao:
        f.append(f"fornecedor: {e.fornecedor_mencao}")
    if e.valor_tipo:
        f.append(f"valor {e.valor_tipo}: {e.valor_min:.2f}" + (f" a {e.valor_max:.2f}" if e.valor_tipo != "exato" else ""))
    if e.data_tipo:
        f.append(f"data ({e.data_tipo}): {e.data_min}" + (f" a {e.data_max}" if e.data_max != e.data_min else ""))
    if e.forma:
        f.append(f"forma: {e.forma}")
    return "; ".join(f) or "(nenhum)"


# planilha para reescrita manual (fora do git)
saida_xlsx = base.parent / "redacao_livre" / "para_reescrever.xlsx"
saida_xlsx.parent.mkdir(parents=True, exist_ok=True)
wb = Workbook()
ws = wb.active
ws.title = "reescrever"
ws.append(["id_pedido", "canal", "acao_gabarito", "texto_original", "fatos_a_manter", "texto_reescrito"])
for i in sorted(manuais, key=lambda x: (ACOES.index(acao[x]), pedidos[x].canal, x)):
    p = pedidos[i]
    ws.append([i, p.canal, acao[i], p.texto, fatos(ext.extrair(p.texto, p.recebido_em)), ""])
for col, larg in zip("ABCDEF", (12, 8, 18, 70, 50, 70)):
    ws.column_dimensions[col].width = larg
for cel in ws[1]:
    cel.font = Font(bold=True)
for linha in ws.iter_rows(min_row=2):
    for cel in linha:
        cel.alignment = Alignment(wrap_text=True, vertical="top")
ws2 = wb.create_sheet("instrucoes")
for t in ["Reescreva cada pedido na coluna texto_reescrito com outras palavras.",
          "Mantenha os fatos da coluna fatos_a_manter: fornecedor, data, valor e forma.",
          "Não acrescente nem tire fatos. O canal e o remetente continuam os mesmos.",
          "Depois rode: PYTHONPATH=src python scripts/redacao_livre/importar_manuais.py data/redacao_livre/para_reescrever.xlsx"]:
    ws2.append([t])
wb.save(saida_xlsx)

# sintéticos (vão para o repositório: só id, origem, transformações e texto reescrito)
saida_csv = raiz / "conjuntos" / "redacao_livre.csv"
saida_csv.parent.mkdir(exist_ok=True)
manuais_existentes = []
if saida_csv.exists():
    with open(saida_csv, encoding="utf-8", newline="") as f:
        manuais_existentes = [l for l in csv.DictReader(f) if l["origem"] == "manual"]
with open(saida_csv, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id_pedido", "origem", "transformacoes", "texto_reescrito"])
    for i in sinteticos:
        p = pedidos[i]
        rng = random.Random(chave(i))
        texto, tr = reescrever(ext.extrair(p.texto, p.recebido_em), cad, rng)
        w.writerow([i, "sintetico", "|".join(tr), texto])
    for l in manuais_existentes:
        w.writerow([l["id_pedido"], "manual", l["transformacoes"], l["texto_reescrito"]])

cont = defaultdict(int)
for i in sinteticos:
    cont[(acao[i], pedidos[i].canal)] += 1
print(f"manuais: {len(manuais)} -> {saida_xlsx}")
print(f"sintéticos: {len(sinteticos)} -> {saida_csv.relative_to(raiz)}")
print("sintéticos por ação x canal:", dict(sorted(cont.items())))
