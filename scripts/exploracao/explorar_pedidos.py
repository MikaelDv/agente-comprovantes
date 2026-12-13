"""Explora os três canais de pedido e grava uma visão unificada (exploratória).

Uso: python scripts/exploracao/explorar_pedidos.py [data/raw] [data/interim/pedidos.pkl]
"""
import csv
import datetime as dt
import email
import email.policy
import json
import pickle
import re
import sys
from collections import Counter
from pathlib import Path

import openpyxl

RAIZ = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
SAIDA = Path(sys.argv[2] if len(sys.argv) > 2 else "data/interim/pedidos.pkl")

wb = openpyxl.load_workbook(RAIZ / "centros_de_custo.xlsx", data_only=True)
SOL = [dict(zip(("nome", "email", "area", "id_slack"), r)) for r in list(wb["solicitantes"].iter_rows(values_only=True))[1:]]
POR_EMAIL = {s["email"].lower(): s for s in SOL}
POR_SLACK = {s["id_slack"]: s for s in SOL}
POR_NOME = {s["nome"]: s for s in SOL}
AREAS = {s["area"] for s in SOL}
P = []

# ---------------------------------------------------------------- CSV
bruto = (RAIZ / "pedidos/pedidos.csv").read_bytes()
print("== CSV: BOM:", bruto[:3] == b"\xef\xbb\xbf", "| utf8 valido:", end=" ")
try:
    txt = bruto.decode("utf-8-sig"); print(True)
except UnicodeDecodeError:
    txt = bruto.decode("cp1252"); print(False)
rows = list(csv.DictReader(txt.splitlines()))
print("linhas:", len(rows), "| colunas:", list(rows[0].keys()))
for k in rows[0]:
    vazios = sum(1 for r in rows if not (r[k] or "").strip())
    print(f"   {k}: vazios={vazios} distintos={len({r[k] for r in rows})}")
print("   area declarada:", Counter(r["area"] for r in rows).most_common())
c = Counter()
ex = {}
for r in rows:
    s = POR_EMAIL.get((r["email"] or "").strip().lower())
    sn = POR_NOME.get((r["solicitante"] or "").strip())
    if not s and not sn:
        k = "email e nome fora do cadastro"
    elif not s:
        k = "email fora do cadastro (nome ok)"
    elif s is not sn:
        k = "email e nome apontam pessoas diferentes" if sn else "nome fora do cadastro (email ok)"
    elif s["area"] != r["area"]:
        k = "area declarada != cadastro"
    else:
        k = "tudo confere"
    c[k] += 1
    ex.setdefault(k, (r["id_pedido"], r["solicitante"], r["email"], r["area"], (s or sn or {}).get("area")))
    P.append({"id": r["id_pedido"], "canal": "csv", "nome": r["solicitante"], "email": r["email"], "slack": None,
              "area_declarada": r["area"], "area_cadastro": (s or {}).get("area"), "texto": r["texto"],
              "quando": r["data_hora"], "assunto": None, "check": k})
print("   identidade x cadastro:", dict(c))
for k, v in ex.items():
    print("     ex", k, "->", v)
print("   data_hora formatos:", Counter(re.sub(r"\d", "9", r["data_hora"]) for r in rows).most_common(5), "min/max:", min(r["data_hora"] for r in rows), max(r["data_hora"] for r in rows))

# ---------------------------------------------------------------- Slack
j = json.loads((RAIZ / "pedidos/slack_export.json").read_text(encoding="utf-8"))
print("\n== Slack: chaves raiz:", list(j.keys()), "| channel:", j.get("channel"))
msgs = j["messages"]
print("mensagens:", len(msgs), "| conjuntos de chaves:", Counter(tuple(m.keys()) for m in msgs).most_common(6))
c = Counter(); ex = {}
for m in msgs:
    s = POR_SLACK.get(m.get("user"))
    sn = POR_NOME.get(m.get("user_name"))
    if not s and not sn:
        k = "id e nome fora do cadastro"
    elif not s:
        k = "id fora do cadastro (nome ok)"
    elif s is not sn:
        k = "id e nome apontam pessoas diferentes" if sn else "nome fora do cadastro (id ok)"
    else:
        k = "tudo confere"
    c[k] += 1
    ex.setdefault(k, (m.get("pedido_id"), m.get("user"), m.get("user_name")))
    ts = dt.datetime.fromtimestamp(float(m["ts"]), dt.timezone(dt.timedelta(hours=-3))) if m.get("ts") else None
    P.append({"id": m.get("pedido_id"), "canal": "slack", "nome": m.get("user_name"), "email": None, "slack": m.get("user"),
              "area_declarada": None, "area_cadastro": (s or {}).get("area"), "texto": m.get("text"),
              "quando": ts.strftime("%Y-%m-%d %H:%M") if ts else None, "assunto": None, "check": k,
              "extras": {k2: v for k2, v in m.items() if k2 not in ("pedido_id", "ts", "user", "user_name", "text")}})
print("   identidade x cadastro:", dict(c))
for k, v in ex.items():
    print("     ex", k, "->", v)
print("   chaves extras:", Counter(k2 for p in P if p["canal"] == "slack" for k2 in p["extras"]).most_common())
print("   exemplos com extras:", [p["extras"] for p in P if p["canal"] == "slack" and p["extras"]][:3])
print("   mencoes/markup no texto (<@U..>, <mailto, *bold*):", sum(1 for m in msgs if re.search(r"<[@#!]|<mailto|<http", m.get("text") or "")))
qs = [p["quando"] for p in P if p["canal"] == "slack" and p["quando"]]
print("   ts (convertido UTC-3) min/max:", min(qs), max(qs))

# ---------------------------------------------------------------- e-mails
arqs = sorted((RAIZ / "pedidos/emails").glob("*.eml"))
print("\n== e-mails:", len(arqs))
c = Counter(); ex = {}
cab = Counter(); ctype = Counter(); cte = Counter(); multi = Counter(); assuntos = Counter(); assin = Counter(); para = Counter()
nao_utf8 = 0
for a in arqs:
    b = a.read_bytes()
    try:
        b.decode("utf-8")
    except UnicodeDecodeError:
        nao_utf8 += 1
    m = email.message_from_bytes(b, policy=email.policy.default)
    cab[tuple(m.keys())] += 1
    ctype[(m.get_content_type(), str(m.get_content_charset()))] += 1
    cte[str(m.get("Content-Transfer-Encoding"))] += 1
    multi[m.is_multipart()] += 1
    corpo_parte = m.get_body(preferencelist=("plain", "html"))
    corpo = corpo_parte.get_content() if corpo_parte else ""
    de = m["From"].addresses[0] if m["From"] and m["From"].addresses else None
    end = (de.addr_spec if de else "").lower()
    nome = de.display_name if de else None
    para[str(m["To"])] += 1
    assuntos[re.sub(r"\d", "9", str(m["Subject"]))] += 1
    linhas = [l.strip() for l in corpo.strip().split("\n") if l.strip()]
    ult = linhas[-1] if linhas else ""
    area_assin = ult if ult in AREAS else None
    assin["ultima linha e uma area" if area_assin else "ultima linha NAO e area: " + ult[:25]] += 1
    s = POR_EMAIL.get(end); sn = POR_NOME.get(nome)
    idp = re.sub(r"\.eml$", "", a.name)
    mid = re.search(r"<(ped-\d+)@", str(m["Message-ID"]) or "", re.I)
    if not s and not sn:
        k = "email e nome fora do cadastro"
    elif not s:
        k = "email fora do cadastro (nome ok)"
    elif s is not sn:
        k = "From: email e nome apontam pessoas diferentes" if sn else "nome fora do cadastro (email ok)"
    elif area_assin and area_assin != s["area"]:
        k = "area na assinatura != cadastro"
    elif not area_assin:
        k = "sem area na assinatura (identidade ok)"
    else:
        k = "tudo confere"
    if mid and mid.group(1).upper() != idp:
        k += " | Message-ID != nome do arquivo"
    c[k] += 1
    ex.setdefault(k, (idp, nome, end, area_assin, (s or sn or {}).get("area")))
    P.append({"id": idp, "canal": "email", "nome": nome, "email": end, "slack": None, "area_declarada": area_assin,
              "area_cadastro": (s or {}).get("area"), "texto": corpo, "quando": str(m["Date"]), "assunto": str(m["Subject"]), "check": k})
print("   nao utf-8:", nao_utf8, "| multipart:", dict(multi), "| content-type:", dict(ctype), "| CTE:", dict(cte))
print("   cabecalhos:", cab.most_common(4))
print("   To:", para.most_common(4))
print("   assuntos:", assuntos.most_common(15))
print("   assinatura:", assin.most_common(8))
print("   identidade x cadastro:", dict(c))
for k, v in ex.items():
    print("     ex", k, "->", v)

# ---------------------------------------------------------------- geral
ids = [p["id"] for p in P]
print("\n== geral: pedidos:", len(P), "| ids distintos:", len(set(ids)), "| formato id:", Counter(re.sub(r"\d", "9", i) for i in ids))
nums = sorted(int(i[4:]) for i in ids)
print("   faixa:", nums[0], nums[-1], "| buracos:", (nums[-1] - nums[0] + 1) - len(set(nums)))
print("   pedidos por solicitante: min/max", min(Counter(p["nome"] for p in P).values()), max(Counter(p["nome"] for p in P).values()), "| solicitantes distintos:", len({p["nome"] for p in P}))
print("   pedidos por area (cadastro):", Counter(p["area_cadastro"] for p in P).most_common())
print("   tamanho do texto (chars): min/mediana/max", *(lambda v: (v[0], v[len(v) // 2], v[-1]))(sorted(len(p["texto"]) for p in P)))
print("   total de chars de texto:", sum(len(p["texto"]) for p in P))
SAIDA.parent.mkdir(parents=True, exist_ok=True)
pickle.dump(P, open(SAIDA, "wb"))
