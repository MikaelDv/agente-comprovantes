"""Mede defeitos campo a campo sobre a carga bruta (ver carregar_bruto.py).

Uso: python scripts/exploracao/explorar_defeitos.py [data/interim/registros_brutos.pkl] [data/raw]
"""
import datetime as dt
import pickle
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

PKL = sys.argv[1] if len(sys.argv) > 1 else "data/interim/registros_brutos.pkl"
RAIZ = Path(sys.argv[2] if len(sys.argv) > 2 else "data/raw")
R = pickle.load(open(PKL, "rb"))
N = len(R)


def forma(s):
    if s is None:
        return "<None>"
    if not isinstance(s, str):
        return f"<{type(s).__name__}>"
    if s.strip() == "":
        return "<vazio>"
    f = re.sub(r"[0-9]", "9", s)
    f = re.sub(r"[A-ZÀ-Ý]", "A", f)
    f = re.sub(r"[a-zà-ÿ]", "a", f)
    return f


def curta(s):
    f = forma(s)
    return f if f.startswith("<") else re.sub(r"([9Aa ])\1+", r"\1", f)


def tabela(titulo, chave, top=30, filtro=None, exato=False):
    c, ex = Counter(), {}
    for r in R:
        if filtro and not filtro(r):
            continue
        k = chave(r)
        c[k] += 1
        ex.setdefault(k, r)
    print(f"\n== {titulo} ({len(c)} classes)")
    for k, n in c.most_common(top):
        r = ex[k]
        print(f"  {n:7d}  {k!r:34}  ex: {r['arquivo']} | {r.get(titulo.split()[0])!r}")
    return c


def sem_acento(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


# ------------------------------------------------------------------ cadastros
wb = openpyxl.load_workbook(RAIZ / "centros_de_custo.xlsx", data_only=True)
CC = {r[0]: r[2] for r in list(wb["centros_de_custo"].iter_rows(values_only=True))[1:]}
FORN = list(wb["fornecedores"].iter_rows(values_only=True))[1:]
FORN_CNPJ = {re.sub(r"\D", "", f[1]): f for f in FORN}
FORN_NOME = {sem_acento(f[0]).upper().strip(): f for f in FORN}

print("registros:", N)
print("por layout x encoding:", Counter((r["layout"], r["enc"]) for r in R))

# ------------------------------------------------------------------ protocolo
tabela("protocolo formato", lambda r: forma(r["protocolo"]) if r["protocolo"] is None or not isinstance(r["protocolo"], str) else forma(r["protocolo"]), top=40)
tabela("protocolo formato por layout", lambda r: (r["layout"], forma(r["protocolo"])), top=60)


def norm_prot(p):
    if not isinstance(p, str):
        return None
    m = re.fullmatch(r"\s*PAG[-_ ]?(\d{4})[-_ ]?(\d{6})\s*", p, re.I)
    return f"PAG-{m.group(1)}-{m.group(2)}" if m else None


for r in R:
    r["_p"] = norm_prot(r["protocolo"])
semp = [r for r in R if r["_p"] is None]
print("\nprotocolo nao normalizavel p/ PAG-AAAA-NNNNNN:", len(semp), Counter(r["layout"] for r in semp))
print("  valores brutos (top):", Counter(repr(r["protocolo"]) for r in semp).most_common(12))
print("  ano no protocolo:", Counter(r["_p"][4:8] for r in R if r["_p"]))
nums = sorted(int(r["_p"][-6:]) for r in R if r["_p"])
print("  faixa numerica:", nums[0], nums[-1], "distintos:", len(set(nums)))

# ------------------------------------------------------------------ via
tabela("via", lambda r: (r["layout"], repr(r["via"])), top=40)


def norm_via(v):
    s = str(v).strip() if v is not None else ""
    if s.startswith("2"):
        return 2
    if s.startswith("1"):
        return 1
    return None


for r in R:
    r["_via"] = norm_via(r["via"])

# ------------------------------------------------------------------ data
MESES = {m: i + 1 for i, m in enumerate("jan fev mar abr mai jun jul ago set out nov dez".split())}


def norm_data(d):
    """Devolve (date|None, classe)."""
    if d is None:
        return None, "ausente"
    if isinstance(d, dt.datetime):
        return d.date(), "xlsx datetime"
    if isinstance(d, (int, float)):
        try:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=int(d))), "xlsx serial"
        except Exception:
            return None, "xlsx numero invalido"
    s = d.strip()
    if s == "":
        return None, "ausente"
    pads = [(r"(\d{4})-(\d{2})-(\d{2})", "AAAA-MM-DD", lambda g: (int(g[0]), int(g[1]), int(g[2]))),
            (r"(\d{2})/(\d{2})/(\d{4})", "DD/MM/AAAA", lambda g: (int(g[2]), int(g[1]), int(g[0]))),
            (r"(\d{2})/(\d{2})/(\d{2})", "DD/MM/AA", lambda g: (2000 + int(g[2]), int(g[1]), int(g[0]))),
            (r"(\d{2})-([a-z]{3})-(\d{4})", "DD-mmm-AAAA", lambda g: (int(g[2]), MESES.get(g[1], 0), int(g[0]))),
            (r"(\d{4})(\d{2})(\d{2})", "AAAAMMDD", lambda g: (int(g[0]), int(g[1]), int(g[2])))]
    for pad, nome, f in pads:
        m = re.fullmatch(pad, s)
        if m:
            try:
                return dt.date(*f(m.groups())), nome
            except ValueError:
                return None, nome + " (data impossivel)"
    return None, "formato desconhecido: " + curta(s)


for r in R:
    r["_d"], r["_dc"] = norm_data(r["data"])
tabela("data classe", lambda r: (r["layout"], r["_dc"]), top=60)
print("\nano da data:", sorted(Counter(r["_d"].year for r in R if r["_d"]).items()))
print("mes da data (ano 2026):", sorted(Counter(r["_d"].month for r in R if r["_d"] and r["_d"].year == 2026).items()))
fora = [r for r in R if r["_d"] and r["_d"].year != 2026]
print("datas fora de 2026:", len(fora), "ex:", [(r["arquivo"], r["data"], r["_p"]) for r in fora[:6]])
imp = [r for r in R if r["_d"] is None and r["_dc"] != "ausente"]
print("datas nao interpretaveis:", len(imp), "ex:", [(r["arquivo"], r["data"]) for r in imp[:8]])
# ambiguidade dia/mes: formatos DD/MM com dia<=12 — conferir contra a ordem do arquivo
amb = sum(1 for r in R if r["_dc"] in ("DD/MM/AAAA", "DD/MM/AA") and r["_d"] and r["_d"].day <= 12)
gt12 = sum(1 for r in R if r["_dc"] in ("DD/MM/AAAA", "DD/MM/AA") and r["_d"] and r["_d"].day > 12)
print(f"datas com barra: dia<=12 (ambiguas se fosse MM/DD): {amb} | dia>12 (provam DD/MM): {gt12}")
mmdd = sum(1 for r in R if isinstance(r["data"], str) and re.fullmatch(r"(\d{2})/(\d{2})/(\d{2,4})", r["data"].strip()) and int(r["data"][3:5]) > 12)
print("datas com barra cujo 2o campo > 12 (seriam MM/DD):", mmdd)

# ------------------------------------------------------------------ valor
tabela("valor formato", lambda r: (r["layout"], curta(r["valor"]) if isinstance(r["valor"], str) or r["valor"] is None else f"<{type(r['valor']).__name__}>"), top=70)


def norm_valor(v, layout):
    if v is None:
        return None, "ausente"
    if isinstance(v, (int, float)):
        return round(float(v), 2), "numero"
    s = v.strip()
    if s == "":
        return None, "ausente"
    if layout == "txt_fixo":
        if re.fullmatch(r"-?\d{12,13}", s):
            return int(s) / 100, "centavos"
        return None, "fixo invalido"
    s2 = re.sub(r"^R\$\s*", "", s)
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d{2}", s2) or re.fullmatch(r"-?\d+,\d{2}", s2):
        return float(s2.replace(".", "").replace(",", ".")), "pt-BR"
    if re.fullmatch(r"-?\d+\.\d{2}", s2):
        return float(s2), "ponto decimal"
    return None, "formato desconhecido: " + curta(s)


for r in R:
    r["_v"], r["_vc"] = norm_valor(r["valor"], r["layout"])
print("\nvalor classe:", Counter(r["_vc"] for r in R).most_common())
vs = sorted(r["_v"] for r in R if r["_v"] is not None)
print("valor: min", vs[0], "p1", vs[len(vs) // 100], "mediana", vs[len(vs) // 2], "p99", vs[len(vs) * 99 // 100], "p99.9", vs[len(vs) * 999 // 1000], "max", vs[-1])
neg = [r for r in R if r["_v"] is not None and r["_v"] < 0]
zero = [r for r in R if r["_v"] == 0]
gr = [r for r in R if r["_v"] is not None and r["_v"] >= 200000]
print("negativos:", len(neg), Counter(r["layout"] for r in neg), "ex:", [(r["arquivo"], r["valor"]) for r in neg[:4]])
print("zero:", len(zero))
print("valor >= 200 mil:", len(gr), Counter(r["layout"] for r in gr), "ex:", [(r["arquivo"], r["valor"], r["_p"]) for r in gr[:8]])
print("  desses, terminam em ,00:", sum(1 for r in gr if abs(r["_v"] - round(r["_v"])) < 1e-9))
print("faixas:", Counter(("<0" if v < 0 else "<1k" if v < 1e3 else "<10k" if v < 1e4 else "<100k" if v < 1e5 else "<200k" if v < 2e5 else ">=200k") for v in vs))

# ------------------------------------------------------------------ cnpj
tabela("cnpj formato", lambda r: (forma(r["cnpj"])), top=30)
tabela("cnpj formato por layout", lambda r: (r["layout"], forma(r["cnpj"])), top=40)


def norm_cnpj(c):
    if not isinstance(c, str):
        return None
    d = re.sub(r"[\s./-]", "", c.replace("O", "0").replace("o", "0"))
    return d if re.fullmatch(r"\d{14}", d) else None


for r in R:
    r["_c"] = norm_cnpj(r["cnpj"])
print("\ncnpj normalizavel:", sum(1 for r in R if r["_c"]), "| nao:", sum(1 for r in R if not r["_c"]))
print("cnpj distintos:", len({r["_c"] for r in R if r["_c"]}), "| no cadastro:", len({r["_c"] for r in R if r["_c"]} & set(FORN_CNPJ)), "| cadastro tem", len(FORN_CNPJ))
foracad = Counter(r["_c"] for r in R if r["_c"] and r["_c"] not in FORN_CNPJ)
print("registros com cnpj fora do cadastro:", sum(foracad.values()), "cnpjs:", len(foracad), foracad.most_common(5))
print("prefixos de cnpj:", Counter(r["_c"][:4] for r in R if r["_c"]).most_common(8))
print("sufixo filial/DV:", Counter(r["_c"][8:] for r in R if r["_c"]).most_common(5))

# ------------------------------------------------------------------ favorecido
def norm_nome(s):
    if not isinstance(s, str):
        return None
    return re.sub(r"\s+", " ", sem_acento(s).upper()).strip()


for r in R:
    r["_n"] = norm_nome(r["favorecido"])
print("\nfavorecido ausente:", sum(1 for r in R if not r["_n"]), Counter(r["layout"] for r in R if not r["_n"]))
print("favorecido com espacos nas bordas/duplos:", sum(1 for r in R if isinstance(r["favorecido"], str) and r["layout"] != "txt_fixo" and (r["favorecido"] != r["favorecido"].strip() or "  " in r["favorecido"])))
print("favorecido com mojibake (Ã/Â seguido de simbolo):", sum(1 for r in R if isinstance(r["favorecido"], str) and re.search(r"Ã[^a-zA-Z ]|Â[^a-zA-Z ]", r["favorecido"])))
print("  ex:", [(r["arquivo"], r["favorecido"]) for r in R if isinstance(r["favorecido"], str) and re.search(r"Ã[^a-zA-Z ]|Â[^a-zA-Z ]", r["favorecido"])][:4])
nomes = Counter(r["_n"] for r in R if r["_n"])
nocad = {n for n in nomes if n in FORN_NOME}
# no fixo o nome é truncado em 40: comparar por prefixo
FORN40 = {k[:40].strip(): v for k, v in FORN_NOME.items()}
nao = Counter()
for r in R:
    if r["_n"] and r["_n"] not in FORN_NOME and not (r["layout"] == "txt_fixo" and r["_n"] in FORN40):
        nao[(r["_n"])] += 1
print("nomes distintos (normalizados):", len(nomes), "| batem com o cadastro:", len(nocad))
print("registros cujo nome NAO bate com o cadastro:", sum(nao.values()), "| nomes distintos:", len(nao))
print("  ex:", nao.most_common(12))
print("nomes do cadastro com mais de 40 caracteres:", sum(1 for k in FORN_NOME if len(k) > 40))
# nome x cnpj coerentes?
inc = 0
exi = []
for r in R:
    if r["_c"] in FORN_CNPJ and r["_n"]:
        esperado = norm_nome(FORN_CNPJ[r["_c"]][0])
        if r["_n"] != esperado and not (r["layout"] == "txt_fixo" and esperado.startswith(r["_n"])):
            inc += 1
            if len(exi) < 8:
                exi.append((r["arquivo"], r["favorecido"], FORN_CNPJ[r["_c"]][0]))
print("registros com cnpj do cadastro e nome diferente do cadastro:", inc, exi)
# nomes de fornecedores quase iguais no cadastro (risco de confusão)
radicais = Counter(" ".join(k.split()[:-1]) for k in FORN_NOME)
print("cadastro: razoes que so diferem no sufixo (Ltda/ME/EPP/S.A.):", sum(1 for v in radicais.values() if v > 1), "radicais;", sum(v for v in radicais.values() if v > 1), "fornecedores")

# ------------------------------------------------------------------ centro de custo
tabela("cc formato", lambda r: forma(r["cc"]) if not isinstance(r["cc"], str) else curta(r["cc"].strip()), top=30)


def norm_cc(c):
    if not isinstance(c, str):
        return None
    s = re.sub(r"[^A-Z0-9]", "", c.upper())
    m = re.fullmatch(r"(?:CC)?([A-Z]{2,3})(\d{1,2})", s)
    return f"CC-{m.group(1)}-{int(m.group(2)):02d}" if m else None


for r in R:
    r["_cc"] = norm_cc(r["cc"])
print("\ncc ausente/nao normalizavel:", sum(1 for r in R if not r["_cc"]), Counter(r["layout"] for r in R if not r["_cc"]))
print("  valores brutos dos nao normalizaveis:", Counter(repr(r["cc"]) for r in R if not r["_cc"]).most_common(8))
print("cc normalizado fora do cadastro:", Counter(r["_cc"] for r in R if r["_cc"] and r["_cc"] not in CC).most_common(10))
print("cc escrito fora do padrao mas normalizavel:", sum(1 for r in R if r["_cc"] and isinstance(r["cc"], str) and r["cc"].strip() != r["_cc"]))
dif = sum(1 for r in R if r["_cc"] and r["_c"] in FORN_CNPJ and FORN_CNPJ[r["_c"]][2] != r["_cc"])
ig = sum(1 for r in R if r["_cc"] and r["_c"] in FORN_CNPJ and FORN_CNPJ[r["_c"]][2] == r["_cc"])
print(f"cc do registro == cc padrao do fornecedor: {ig} | diferente: {dif}")
semcc = [r for r in R if not r["_cc"]]
print("sem cc: com cnpj no cadastro:", sum(1 for r in semcc if r["_c"] in FORN_CNPJ), "| sem cnpj mas nome no cadastro:", sum(1 for r in semcc if r["_c"] not in FORN_CNPJ and r["_n"] in FORN_NOME), "| sem nenhum dos dois:", sum(1 for r in semcc if r["_c"] not in FORN_CNPJ and r["_n"] not in FORN_NOME))
print("registros CC-RH-02 (folha):", sum(1 for r in R if r["_cc"] == "CC-RH-02"), "| fornecedores com padrao CC-RH-02:", sum(1 for f in FORN if f[2] == "CC-RH-02"))
print("registros por area dona:", Counter(CC.get(r["_cc"], "?") for r in R).most_common())

# ------------------------------------------------------------------ forma e conta
tabela("forma", lambda r: repr(r["forma"]) if not isinstance(r["forma"], str) else r["forma"].strip(), top=30)
tabela("conta formato", lambda r: (r["layout"], curta(r["conta"]) if isinstance(r["conta"], str) else forma(r["conta"])), top=40)

# ------------------------------------------------------------------ duplicatas e vias
G = defaultdict(list)
for r in R:
    if r["_p"]:
        G[r["_p"]].append(r)
print("\n== duplicatas por protocolo normalizado")
print("protocolos distintos:", len(G), "| registros com protocolo:", sum(len(g) for g in G.values()))
print("tamanho dos grupos:", sorted(Counter(len(g) for g in G.values()).items()))
dup = {p: g for p, g in G.items() if len(g) > 1}
print("grupos com >1 registro:", len(dup), "| registros neles:", sum(len(g) for g in dup.values()))
print("combinacao de vias no grupo:", Counter(tuple(sorted(str(r["_via"]) for r in g)) for g in dup.values()).most_common())
print("grupo: mesmo arquivo x arquivos diferentes:", Counter("mesmo arquivo" if len({r["arquivo"] for r in g}) == 1 else "arquivos diferentes" for g in dup.values()))
print("grupo: origens:", Counter(tuple(sorted({r["origem"] for r in g})) for g in dup.values()).most_common())
print("grupo: mesmo arquivo, abas:", Counter("mesma aba" if len({r["aba"] for r in g}) == 1 else "abas diferentes" for g in dup.values() if len({r["arquivo"] for r in g}) == 1 and g[0]["origem"] == "xlsx"))


def conc(g, k, tol=None):
    vals = [r[k] for r in g if r[k] is not None]
    if len(vals) < 2:
        return "incompleto"
    if tol is not None:
        return "igual" if max(vals) - min(vals) <= tol else "DIVERGE"
    return "igual" if len(set(vals)) == 1 else "DIVERGE"


for k, tol in (("_v", 0.005), ("_d", None), ("_c", None), ("_cc", None), ("_n", None)):
    print(f"  concordancia de {k} dentro do grupo:", Counter(conc(g, k, tol) for g in dup.values()))
exd = [(p, [(r["arquivo"], r["_via"], r["data"], r["valor"], r["cc"]) for r in g]) for p, g in dup.items() if conc(g, "_v", 0.005) == "DIVERGE" or conc(g, "_d") == "DIVERGE"][:5]
for e in exd:
    print("   diverge:", e)
v2 = [r for r in R if r["_via"] == 2]
print("registros via=2:", len(v2), Counter(r["layout"] for r in v2), "| sem via 1 correspondente:", sum(1 for r in v2 if r["_p"] and not any(o["_via"] == 1 for o in G[r["_p"]])), "| via2 sem protocolo:", sum(1 for r in v2 if not r["_p"]))
print("via ausente/invalida:", sum(1 for r in R if r["_via"] is None), Counter(repr(r["via"]) for r in R if r["_via"] is None).most_common(8))
print("grupos com duas ou mais 2as vias:", sum(1 for g in dup.values() if sum(1 for r in g if r["_via"] == 2) > 1))
print("emitido (2a via) preenchido:", sum(1 for r in R if r.get("emitido")), "de", len(v2))

# linhas identicas (mesmo conteudo) sem protocolo
semprot = [r for r in R if not r["_p"]]
print("\nregistros sem protocolo utilizavel:", len(semprot), "| com data+valor+cnpj:", sum(1 for r in semprot if r["_d"] and r["_v"] is not None and r["_c"]))

# ------------------------------------------------------------------ pagamentos "parecidos" (regra 3)
PG = {}
for p, g in G.items():
    r = sorted(g, key=lambda r: (r["_via"] or 0))[-1]
    PG[p] = r
porforn = Counter(r["_c"] or r["_n"] for r in PG.values())
qs = sorted(porforn.values())
print("\npagamentos distintos (por protocolo):", len(PG))
print("pagamentos por fornecedor: min", qs[0], "mediana", qs[len(qs) // 2], "max", qs[-1], "| fornecedores com 1 so pagamento:", sum(1 for q in qs if q == 1))
k1 = Counter((r["_c"] or r["_n"], r["_d"]) for r in PG.values() if r["_d"])
k2 = Counter((r["_c"] or r["_n"], r["_v"]) for r in PG.values() if r["_v"] is not None)
k3 = Counter((r["_c"] or r["_n"], r["_d"], r["_v"]) for r in PG.values() if r["_d"] and r["_v"] is not None)
print("chaves (fornecedor,data) com >1 pagamento:", sum(1 for v in k1.values() if v > 1), "de", len(k1))
print("chaves (fornecedor,valor) com >1 pagamento:", sum(1 for v in k2.values() if v > 1), "de", len(k2))
print("chaves (fornecedor,data,valor) com >1 pagamento:", sum(1 for v in k3.values() if v > 1), "de", len(k3))

pickle.dump(R, open(PKL.replace(".pkl", "_norm.pkl"), "wb"))
