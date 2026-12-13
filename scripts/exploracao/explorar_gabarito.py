"""Cruza a parte de DESENVOLVIMENTO do gabarito com os registros, para ver o que distingue cada ação.

Só olha a partição dev (src/avaliacao/particao.py). A conferência final (60) não é lida aqui.
Uso: python scripts/exploracao/explorar_gabarito.py
"""
import datetime as dt
import difflib
import pickle
import re
import sys
import unicodedata
from collections import Counter, defaultdict

import openpyxl

sys.path.insert(0, "src")
from avaliacao.particao import carregar  # noqa: E402

R = pickle.load(open("data/interim/registros_brutos_norm.pkl", "rb"))
P = {p["id"]: p for p in pickle.load(open("data/interim/pedidos_ext.pkl", "rb"))}
DEV, _ = carregar()


def norm(s):
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", s.upper()).strip()


wb = openpyxl.load_workbook("data/raw/centros_de_custo.xlsx", data_only=True)
CC = {r[0]: r[2] for r in list(wb["centros_de_custo"].iter_rows(values_only=True))[1:]}
FORN = list(wb["fornecedores"].iter_rows(values_only=True))[1:]
F_CNPJ = {re.sub(r"\D", "", f[1]): f for f in FORN}
F_NOME = {norm(f[0]): f for f in FORN}

POR_PROT = defaultdict(list)
for r in R:
    if r["_p"]:
        POR_PROT[r["_p"]].append(r)


def forn_do_registro(r):
    """CNPJ do cadastro pelo CNPJ do registro; senão pelo nome exato."""
    if r["_c"] in F_CNPJ:
        return r["_c"]
    if r["_n"] in F_NOME:
        return re.sub(r"\D", "", F_NOME[r["_n"]][1])
    return None


PAG = {}  # um pagamento por protocolo, consolidando as cópias
for p, g in POR_PROT.items():
    def primeiro(k):
        return next((r[k] for r in g if r[k] is not None), None)
    cn = next((forn_do_registro(r) for r in g if forn_do_registro(r)), None)
    PAG[p] = {"p": p, "forn": cn, "d": primeiro("_d"), "v": primeiro("_v"), "cc": primeiro("_cc"), "regs": g}
POR_FORN = defaultdict(list)
for pg in PAG.values():
    if pg["forn"]:
        POR_FORN[pg["forn"]].append(pg)

MESES = {m: i + 1 for i, m in enumerate("janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split())}


def valor_num(s):
    return float(re.sub(r"[R$\s.]", "", s).replace(",", "."))


def datas_do_pedido(e):
    dia, mes = None, None
    for tipo, s in e["datas"]:
        s = norm(s).lower()
        if tipo == "AAAA-MM-DD":
            dia = dt.date(*map(int, s.split("-")))
        elif tipo == "DD/MM/AAAA":
            d, m, a = map(int, s.split("/")); dia = dt.date(a, m, d)
        elif tipo == "DD/MM":
            d, m = map(int, s.split("/")); dia = dt.date(2026, m, d)
        elif tipo == "D de mes":
            m = re.match(r"(\d+).? de (\w+)", s); dia = dt.date(2026, MESES[m.group(2)], int(m.group(1)))
        elif tipo == "MM/AAAA":
            mes = int(s.split("/")[0])
        elif tipo == "mes por extenso":
            mes = MESES[s]
    return dia, mes


print("== dev:", len(DEV), Counter(l["acao"] for l in DEV))

# ---------------------------------------------------------------- 1. o registro do gabarito
print("\n== 1. protocolo/arquivo do gabarito frente aos registros (enviar + escalar por permissao)")
c = Counter(); exs = defaultdict(list)
for l in DEV:
    if not l["arquivo"]:
        continue
    g = POR_PROT.get(l["protocolo"], [])
    arqs = [r["arquivo"] for r in g]
    vias = tuple(sorted(r["_via"] or 0 for r in g))
    k = f"n_registros={len(g)} vias={vias}"
    if l["arquivo"] not in arqs:
        k += " | ARQUIVO DO GABARITO NAO CONTEM O PROTOCOLO"
    elif len(g) > 1:
        escolhido = [r for r in g if r["arquivo"] == l["arquivo"]]
        k += " | gabarito aponta via " + "/".join(str(r["_via"]) for r in escolhido)
        if vias == (1, 1):
            ordem = sorted(arqs)
            k += " | " + ("mesmo arquivo" if arqs[0] == arqs[1] else ("1o em ordem alfabetica" if l["arquivo"] == ordem[0] else "2o em ordem alfabetica"))
            k += " | origem escolhida=" + escolhido[0]["origem"] + " dentre " + "+".join(sorted(r["origem"] for r in g))
            k += " | escolhido e o 1o na ordem de leitura" if g[0]["arquivo"] == l["arquivo"] else " | escolhido e o 2o na ordem de leitura"
    c[k] += 1
    exs[k].append((l["id_pedido"], l["protocolo"], l["arquivo"], arqs))
for k, n in c.most_common():
    print(f"  {n:3d}  {k}   ex: {exs[k][0]}")

# ---------------------------------------------------------------- 2. por motivo
def motivo_classe(m):
    if m.startswith("Solicitante da área"):
        return "escalar: area nao dona"
    return m.split(";")[0][:60]


print("\n== 2. por motivo: informacao do pedido x o que existe nos dados")
tab = defaultdict(Counter); exs = defaultdict(list)
for l in DEV:
    p = P[l["id_pedido"]]; e = p["ext"]
    mc = motivo_classe(l["motivo"])
    dia, mes = datas_do_pedido(e)
    v = valor_num(e["valor"][0]) if e["valor"] else None
    info = "+".join(x for x in ["forn" if e["forn"] else "", "folha" if e["folha"] else "", "valor" if v is not None else ("valor~" if e["vaprox"] else ""), "dia" if dia else ("mes" if mes else ("relativa" if e["rel"] else ""))] if x)
    tab[mc]["INFO " + info] += 1
    # fornecedor do pedido -> cadastro
    cn = None
    if e["forn"] and e["forn_tipo"] == "razao completa":
        cn = re.sub(r"\D", "", F_NOME[e["forn"]][1])
    if cn:
        cands = POR_FORN.get(cn, [])
        tab[mc]["pagamentos do fornecedor: " + ("0" if not cands else "1" if len(cands) == 1 else "2+")] += 1
        f = cands
        if v is not None:
            f = [x for x in f if x["v"] is not None and abs(x["v"] - v) < 0.005]
        if dia:
            f = [x for x in f if x["d"] == dia]
        elif mes:
            f = [x for x in f if x["d"] and x["d"].month == mes]
        tab[mc]["candidatos apos filtrar por valor/data do pedido: " + ("0" if not f else "1" if len(f) == 1 else "2+")] += 1
        if l["protocolo"] and "|" not in l["protocolo"]:
            alvo = PAG.get(l["protocolo"])
            ok = alvo is not None and any(x["p"] == l["protocolo"] for x in f)
            tab[mc]["protocolo do gabarito esta entre os candidatos filtrados: " + str(ok)] += 1
            if not ok:
                exs[mc].append((l["id_pedido"], p["ext"]["esqueleto"][:60], v, dia, mes, l["protocolo"], alvo and (alvo["v"], alvo["d"], [(r["arquivo"], r["valor"], r["data"]) for r in alvo["regs"]])))
        if "|" in (l["protocolo"] or ""):
            lista = [x.strip() for x in l["protocolo"].split("|") if x.strip().startswith("PAG")]
            meus = sorted(x["p"] for x in f)
            trunc = "..." in l["protocolo"]
            tab[mc]["lista do gabarito == meus candidatos (prefixo de 6 se truncada): " + str(meus[:6] == lista if trunc else meus == lista)] += 1
            if not (meus[:6] == lista if trunc else meus == lista):
                exs[mc].append((l["id_pedido"], "gab:", lista, "meus:", meus[:8]))
    else:
        tab[mc]["fornecedor nao resolvido por nome exato (%s)" % e["forn_tipo"]] += 1
    # permissao
    if l["protocolo"] and "|" not in l["protocolo"] and l["protocolo"] in PAG:
        pg = PAG[l["protocolo"]]
        cc = pg["cc"] or (F_CNPJ[pg["forn"]][2] if pg["forn"] else None)
        dona = CC.get(cc)
        area = p["area_cadastro"]
        tab[mc]["cc do registro: " + ("presente" if pg["cc"] else "AUSENTE -> padrao do fornecedor")] += 1
        if pg["cc"] and pg["forn"] and F_CNPJ[pg["forn"]][2] != pg["cc"]:
            tab[mc]["cc do registro DIFERE do padrao do fornecedor"] += 1
        if cc == "CC-RH-02":
            tab[mc]["folha: area do solicitante = " + area] += 1
        else:
            tab[mc]["area do solicitante == area dona: " + str(area == dona)] += 1
        r0 = pg["regs"]
        defeitos = [x for x in ["data fora de 2026" if pg["d"] and pg["d"].year != 2026 else "", "valor negativo" if pg["v"] is not None and pg["v"] < 0 else "", "valor>=200k" if pg["v"] and pg["v"] >= 200000 else "", "sem data" if not pg["d"] else "", "sem valor" if pg["v"] is None else "", "cnpj defeituoso" if any(not r["_c"] for r in r0) else "", "cc fora do padrao" if any(isinstance(r["cc"], str) and r["cc"].strip() != r["_cc"] for r in r0) else "", "xml quebrado/linha irregular" if any(r["flags"] for r in r0) else ""] if x]
        for d in defeitos:
            tab[mc]["registro-alvo com defeito: " + d] += 1
for mc in tab:
    print(f"\n-- {mc}  (n={sum(v for k, v in tab[mc].items() if k.startswith('INFO'))})")
    for k, n in sorted(tab[mc].items()):
        print(f"   {n:3d}  {k}")
    for x in exs[mc][:6]:
        print("      ex:", x)

# ---------------------------------------------------------------- 3. casos sem nome exato
print("\n== 3. dev: pedidos cujo fornecedor nao bate por nome exato")
nomes = list(F_NOME)
for l in DEV:
    p = P[l["id_pedido"]]; e = p["ext"]
    if e["forn_tipo"] == "razao completa" or e["folha"]:
        continue
    t = p["texto"] if p["canal"] != "email" else " ".join(x.strip() for x in p["texto"].strip().split("\n")[1:-3] if x.strip())
    alvo = PAG.get(l["protocolo"]) if l["protocolo"] and "|" not in l["protocolo"] else None
    real = F_CNPJ[alvo["forn"]][0] if alvo and alvo["forn"] else None
    m = re.search(r"(?:comprovante (?:do pagamento )?(?:da|para a|do fornecedor)|pra|para a) (.+?)(?:,| paga| de (?:janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro)|\?| referente| que saiu|$)", t)
    citado = m.group(1) if m else None
    prox = difflib.get_close_matches(norm(citado), nomes, n=3, cutoff=0.8) if citado else []
    print(f"  {l['id_pedido']} {l['acao']:16} citado={citado!r} | real={real!r} | difflib>=0.8: {prox} | {l['motivo'][:50]}")
    if alvo:
        print(f"        alvo: valor={alvo['v']} data={alvo['d']} | pedido: {e['vaprox']} {e['datas']}")
