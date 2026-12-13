"""Censo dos textos dos 8.000 pedidos: que informação trazem e em que formas.

Extração EXPLORATÓRIA por regex (não é o extrator final). Não usa o gabarito.
Uso: python scripts/exploracao/explorar_textos.py [data/interim/pedidos.pkl] [data/raw]
"""
import pickle
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import openpyxl

PKL = sys.argv[1] if len(sys.argv) > 1 else "data/interim/pedidos.pkl"
RAIZ = Path(sys.argv[2] if len(sys.argv) > 2 else "data/raw")
P = pickle.load(open(PKL, "rb"))


def sem_acento(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


def norm(s):
    return re.sub(r"\s+", " ", sem_acento(s).upper()).strip()


wb = openpyxl.load_workbook(RAIZ / "centros_de_custo.xlsx", data_only=True)
FORN = [r for r in list(wb["fornecedores"].iter_rows(values_only=True))[1:]]
NOMES = sorted({norm(f[0]) for f in FORN}, key=len, reverse=True)
SUFIXO = r"(?: LTDA| S\.A\.| ME| EPP)$"
SEM_SUFIXO = {}
for n in NOMES:
    SEM_SUFIXO.setdefault(re.sub(SUFIXO, "", n), []).append(n)
MESES = "janeiro fevereiro mar[cç]o abril maio junho julho agosto setembro outubro novembro dezembro".split()

RE_VALOR = re.compile(r"(?:R\$\s*)?\d{1,3}(?:\.\d{3})*,\d{2}(?!\d)")
RE_VAPROX = re.compile(r"(?:R\$\s*)?\d+(?:,\d+)?\s*mil\b", re.I)
RE_DATAS = [("AAAA-MM-DD", re.compile(r"\b\d{4}-\d{2}-\d{2}\b")),
            ("DD/MM/AAAA", re.compile(r"\b\d{2}/\d{2}/\d{4}\b")),
            ("MM/AAAA", re.compile(r"\b\d{2}/\d{4}\b")),
            ("DD/MM", re.compile(r"\b\d{2}/\d{2}\b")),
            ("D de mes", re.compile(r"\b\d{1,2}º? de (?:" + "|".join(MESES) + r")\b", re.I)),
            ("mes por extenso", re.compile(r"\b(?:" + "|".join(MESES) + r")\b", re.I))]
RE_REL = re.compile(r"\b(ontem|anteontem|hoje|semana passada|m[eê]s passado|[uú]ltim[oa] \w+|essa semana|esta semana|recente\w*)\b", re.I)
RE_PROT = re.compile(r"PAG[- ]?\d{4}[- ]?\d+", re.I)
RE_FORMA = re.compile(r"\b(pix|ted|boleto|transfer[eê]ncia)\b", re.I)
RE_FOLHA = re.compile(r"\bfolha\b", re.I)


def corpo(p):
    t = p["texto"]
    if p["canal"] == "email":
        linhas = [l.strip() for l in t.strip().split("\n") if l.strip()]
        linhas = linhas[1:-3] if len(linhas) >= 5 else linhas  # tira saudação e assinatura (3 linhas)
        t = " ".join(linhas)
    return t


def extrair(t):
    e = {"valor": [], "vaprox": [], "datas": [], "rel": [], "prot": [], "forma": [], "folha": False, "forn": None, "forn_tipo": "nenhum"}
    resto = t
    for m in RE_PROT.finditer(resto):
        e["prot"].append(m.group())
    resto = RE_PROT.sub("{PROT}", resto)
    for nome, rx in RE_DATAS[:3]:
        for m in rx.finditer(resto):
            e["datas"].append((nome, m.group()))
        resto = rx.sub("{D}", resto)
    for m in RE_VALOR.finditer(resto):
        e["valor"].append(m.group())
    resto = RE_VALOR.sub("{V}", resto)
    for m in RE_VAPROX.finditer(resto):
        e["vaprox"].append(m.group())
    resto = RE_VAPROX.sub("{V~}", resto)
    for nome, rx in RE_DATAS[3:5]:
        for m in rx.finditer(resto):
            e["datas"].append((nome, m.group()))
        resto = rx.sub("{D}", resto)
    # fornecedor: razão social completa do cadastro, depois sem o sufixo societário
    rn = norm(resto)
    for n in NOMES:
        if n in rn:
            e["forn"], e["forn_tipo"] = n, "razao completa"
            i = rn.index(n)
            resto = resto[:i] + "{F}" + resto[i + len(n):]
            break
    else:
        for base in sorted(SEM_SUFIXO, key=len, reverse=True):
            if re.search(r"(?<![A-Z0-9])" + re.escape(base) + r"(?![A-Z0-9])", rn):
                e["forn"] = base
                e["forn_tipo"] = "sem sufixo (unico)" if len(SEM_SUFIXO[base]) == 1 else "sem sufixo (AMBIGUO: %d razoes)" % len(SEM_SUFIXO[base])
                i = rn.index(base)
                resto = resto[:i] + "{F}" + resto[i + len(base):]
                break
    for nome, rx in RE_DATAS[5:]:
        for m in rx.finditer(resto):
            e["datas"].append((nome, m.group()))
        resto = rx.sub("{M}", resto)
    for m in RE_REL.finditer(resto):
        e["rel"].append(m.group().lower())
    e["forma"] = [m.group().lower() for m in RE_FORMA.finditer(resto)]
    e["folha"] = bool(RE_FOLHA.search(resto))
    e["esqueleto"] = resto
    return e


def main():
    c = Counter(); esq = Counter(); exs = {}
    prefixos = Counter()
    for p in P:
        t = corpo(p)
        e = extrair(t)
        p["ext"] = e
        tipos_data = tuple(sorted({d[0] for d in e["datas"]}))
        c["fornecedor: " + e["forn_tipo"]] += 1
        c["valor exato: %d" % len(e["valor"])] += 1
        c["valor aproximado ('mil'): %d" % len(e["vaprox"])] += 1
        c["data: " + ("+".join(tipos_data) or "nenhuma")] += 1
        if e["rel"]:
            c["data relativa: " + e["rel"][0]] += 1
        if e["prot"]:
            c["cita protocolo"] += 1
        if e["folha"]:
            c["cita folha"] += 1
        if e["forma"]:
            c["cita forma: " + e["forma"][0]] += 1
        # esqueleto sem prefixo de saudação
        s = e["esqueleto"]
        s2 = re.sub(r"^(?:(?:oi time!|bom dia,|pessoal,|oi,|ol[aá],?|oi!|bom dia!|boa tarde[,!]?)\s*)+", "", s, flags=re.I)
        s2 = re.sub(r"R\$\s*\{V", "{V", s2)
        s2 = s2[:1].lower() + s2[1:]
        esq[s2] += 1
        exs.setdefault(s2, (p["id"], t))
        # combinação de informação
        combo = (e["forn_tipo"].split(" (")[0] if e["forn"] else "sem fornecedor",
                 "folha" if e["folha"] else "",
                 "valor" if e["valor"] else ("valor~" if e["vaprox"] else ""),
                 "dia" if any(d[0] in ("AAAA-MM-DD", "DD/MM/AAAA", "DD/MM", "D de mes") for d in e["datas"]) else ("mes" if e["datas"] else ("relativa" if e["rel"] else "")))
        c["COMBO " + " | ".join(x for x in combo if x)] += 1
    print("pedidos:", len(P))
    for k, v in sorted(c.items(), key=lambda kv: (kv[0].split(":")[0], -kv[1])):
        print(f"  {v:5d}  {k}")
    print("\nesqueletos distintos:", len(esq))
    for s, n in esq.most_common(45):
        print(f"  {n:5d}  {s}    <- {exs[s][0]}")
    cauda = [(s, n) for s, n in esq.items() if n <= 3]
    print("esqueletos com <=3 ocorrencias:", len(cauda), "| pedidos neles:", sum(n for _, n in cauda))
    for s, n in cauda[:25]:
        print("     ", n, exs[s][0], "::", exs[s][1])
    pickle.dump(P, open(PKL.replace(".pkl", "_ext.pkl"), "wb"))


if __name__ == "__main__":
    main()
