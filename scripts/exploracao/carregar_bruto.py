"""Carga EXPLORATÓRIA e tolerante de todos os comprovantes, sem normalizar valores.

Não é o parser final (esse vai em src/processamento, com testes). Serve para medir
defeitos sobre os 150.000 registros com os campos crus, como estão nos arquivos.

Uso: python scripts/exploracao/carregar_bruto.py [data/raw] [data/interim/registros_brutos.pkl]
"""
import html
import pickle
import re
import sys
from collections import Counter
from pathlib import Path

import openpyxl

RAIZ = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
SAIDA = Path(sys.argv[2] if len(sys.argv) > 2 else "data/interim/registros_brutos.pkl")

CAMPOS = ["protocolo", "data", "valor", "favorecido", "cnpj", "cc", "forma", "conta", "via"]


def decodificar(bruto: bytes):
    """UTF-8 se os bytes forem UTF-8 válidos; senão cp1252. Ignora a declaração do arquivo."""
    try:
        return bruto.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return bruto.decode("cp1252"), "cp1252"


# ---------------------------------------------------------------- XML
def _tag(trecho, nome):
    m = re.search(rf"<{nome}\b[^>]*>(.*?)</{nome}>", trecho, re.S)
    return html.unescape(m.group(1)) if m else None


def _attr(trecho, nome):
    m = re.search(rf'\b{nome}="([^"]*)"', trecho)
    return html.unescape(m.group(1)) if m else None


def ler_xml(arq):
    texto, enc = decodificar(arq.read_bytes())
    partes = re.split(r"(?=<pagamento>|<Registro\b)", texto)
    for i, p in enumerate(partes[1:], start=1):
        r = {"origem": "xml", "arquivo": arq.name, "aba": None, "pos": i, "enc": enc, "flags": []}
        if p.startswith("<pagamento>"):
            r["layout"] = "xml_v1"
            if "</pagamento>" not in p:
                r["flags"].append("registro_truncado")
            r["protocolo"] = _tag(p, "protocolo")
            r["data"] = _tag(p, "dataPagamento")
            r["valor"] = _tag(p, "valor")
            r["forma"] = _tag(p, "tipo")
            r["favorecido"] = _tag(p, "nome")
            r["cnpj"] = _tag(p, "cnpj")
            r["cc"] = _tag(p, "centroCusto")
            m = re.search(r"<contaDestino\b([^>]*)/?>", p)
            if m:
                a = m.group(1)
                r["conta"] = "/".join(_attr(a, k) or "" for k in ("banco", "agencia", "conta"))
            else:
                cb = _tag(p, "codigoBarras")
                r["conta"] = ("BOL:" + cb) if cb else None
            m = re.search(r"<segundaVia\b([^>]*)", p)
            r["via"] = "2" if m else "1"
            r["emitido"] = _attr(m.group(1), "emitidoEm") if m else None
            r["descricao"] = _tag(p, "descricao")
            r["autenticacao"] = _tag(p, "autenticacao")
        else:
            r["layout"] = "xml_v2"
            if "</Registro>" not in p:
                r["flags"].append("registro_truncado")
            cab = re.match(r"<Registro\b([^>]*)", p).group(1)
            r["protocolo"] = _attr(cab, "protocolo")
            r["data"] = _attr(cab, "data")
            r["valor"] = _attr(cab, "vlr")
            r["forma"] = _attr(cab, "forma")
            r["via"] = _attr(cab, "via") or "1"
            r["emitido"] = _attr(cab, "emitido")
            m = re.search(r'<Fav\b([^>]*)>(.*?)</Fav>', p, re.S)
            r["favorecido"] = html.unescape(m.group(2)) if m else None
            r["cnpj"] = _attr(m.group(1), "cnpj") if m else None
            m = re.search(r"<CC>([^<]*)", p)  # tolera </CC> ausente
            r["cc"] = html.unescape(m.group(1)) if m else None
            if m and "</CC>" not in p:
                r["flags"].append("cc_sem_fechamento")
            m = re.search(r"<Conta\b([^>]*)/?>", p)
            if m:
                a = m.group(1)
                r["conta"] = "/".join(_attr(a, k) or "" for k in ("b", "a", "c"))
            else:
                cb = _tag(p, "CodBarras")
                r["conta"] = ("BOL:" + cb) if cb else None
            r["descricao"] = _tag(p, "Obs")
        if re.search(r"&(?!amp;|lt;|gt;|quot;|apos;|#)", p):
            r["flags"].append("e_comercial_sem_escape")
        yield r


# ---------------------------------------------------------------- TXT
ORDEM_PV = ["protocolo", "data", "valor", "favorecido", "cnpj", "cc", "forma", "conta", "via"]
ORDEM_PIPE = ["data", "favorecido", "cnpj", "valor", "forma", "cc", "protocolo", "via", "conta"]
FIXO = [("data", 8), ("valor", 13), ("cnpj", 14), ("favorecido", 40), ("cc", 10), ("protocolo", 14), ("forma", 3), ("via", 1)]


def ler_txt(arq):
    texto, enc = decodificar(arq.read_bytes())
    for i, linha in enumerate(texto.replace("\r\n", "\n").split("\n"), start=1):
        if not linha.strip():
            continue
        base = {"origem": "txt", "arquivo": arq.name, "aba": None, "pos": i, "enc": enc, "flags": [], "bruto": linha}
        if linha.startswith("protocolo;") or "TOTAL" in linha[:14]:
            continue  # cabeçalho (inclusive repetido) e trailer: contados em explorar_txt
        npv, npi = linha.count(";"), linha.count("|")
        if npv >= 5 and npv > npi:
            base["layout"] = "txt_pv"
            c = linha.split(";")
            if len(c) != 9:
                base["flags"].append(f"n_campos_{len(c)}")
                yield {**base, **{k: None for k in CAMPOS}}
                continue
            yield {**base, **dict(zip(ORDEM_PV, c))}
        elif npi >= 5:
            base["layout"] = "txt_pipe"
            c = linha.split("|")
            if len(c) != 9:
                base["flags"].append(f"n_campos_{len(c)}")
                yield {**base, **{k: None for k in CAMPOS}}
                continue
            yield {**base, **dict(zip(ORDEM_PIPE, c))}
        else:
            base["layout"] = "txt_fixo"
            if len(linha) != 103:
                base["flags"].append("linha_truncada")
            r, p = {}, 0
            for nome, n in FIXO:
                r[nome] = linha[p:p + n] if len(linha) >= p + n else (linha[p:] or None)
                p += n
            r["conta"] = None
            yield {**base, **r}


# ---------------------------------------------------------------- Excel
VOCAB = {
    "protocolo": {"protocolo", "id"},
    "data": {"data", "data_pgto", "dt. pagamento"},
    "valor": {"valor", "vlr", "valor (r$)"},
    "favorecido": {"favorecido", "razao_social", "fornecedor"},
    "cnpj": {"cnpj", "cnpj/cpf"},
    "cc": {"centro de custo", "cc", "c. custo"},
    "forma": {"forma", "tipo", "meio de pagamento"},
    "conta": {"conta destino", "destino", "dados bancários"},
    "via": {"via", "emissão"},
}
INV = {v: k for k, vs in VOCAB.items() for v in vs}


def ler_xlsx(arq):
    wb = openpyxl.load_workbook(arq, data_only=True)
    for ws in wb:
        linhas = list(ws.iter_rows(values_only=True))
        cab = None
        for i, l in enumerate(linhas[:30]):
            nomes = [str(c).strip().lower() if c is not None else None for c in l]
            if sum(1 for n in nomes if n in INV) >= 6:
                cab = i
                break
        if cab is None:
            continue  # aba auxiliar (contada em explorar_excel)
        mapa = {j: INV[str(c).strip().lower()] for j, c in enumerate(linhas[cab]) if c is not None and str(c).strip().lower() in INV}
        for i, l in enumerate(linhas[cab + 1:], start=cab + 2):
            if not any(c is not None and str(c).strip() != "" for c in l):
                continue
            r = {"origem": "xlsx", "arquivo": arq.name, "aba": ws.title, "pos": i, "enc": None, "flags": [],
                 "layout": "xlsx", "estado_aba": ws.sheet_state}
            r.update({k: None for k in CAMPOS})
            for j, c in enumerate(l):
                if j in mapa:
                    r[mapa[j]] = c
            r["tipos"] = {mapa[j]: type(c).__name__ for j, c in enumerate(l) if j in mapa}
            yield r


def main():
    regs = []
    for arq in sorted((RAIZ / "comprovantes/xml").glob("*")):
        regs.extend(ler_xml(arq))
    for arq in sorted((RAIZ / "comprovantes/txt").glob("*")):
        regs.extend(ler_txt(arq))
    for arq in sorted((RAIZ / "comprovantes/excel").glob("*")):
        regs.extend(ler_xlsx(arq))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with open(SAIDA, "wb") as f:
        pickle.dump(regs, f)
    print("registros:", len(regs))
    print("por origem:", Counter(r["origem"] for r in regs))
    print("por layout:", Counter(r["layout"] for r in regs))
    print("flags:", Counter(f for r in regs for f in r["flags"]))


if __name__ == "__main__":
    main()
