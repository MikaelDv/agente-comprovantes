"""Exploração dos XML de comprovantes: estrutura real frente ao dicionário.

Uso: python scripts/exploracao/explorar_xml.py [data/raw]
Só lê; não altera nada. Imprime contagens e exemplos.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

RAIZ = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
PASTA = RAIZ / "comprovantes" / "xml"


def forma(s: str) -> str:
    """Reduz um valor ao seu 'formato': dígito->9, letra->A (minúscula->a)."""
    if s is None:
        return "<None>"
    s = re.sub(r"[0-9]", "9", s)
    s = re.sub(r"[A-ZÀ-Ý]", "A", s)
    s = re.sub(r"[a-zà-ÿ]", "a", s)
    return s


def forma_curta(s):
    """Formato com repetições colapsadas (9+ -> 9, a+ -> a)."""
    return re.sub(r"(.)\1+", r"\1", forma(s)) if s is not None else "<None>"


def main():
    arquivos = sorted(PASTA.glob("*"))
    print(f"arquivos: {len(arquivos)}")
    enc_decl = Counter()
    utf8_ok = Counter()
    bom = Counter()
    raiz_tags = Counter()
    raiz_attrs = Counter()
    por_arquivo = {}
    erros_parse = []
    filhos_v1 = Counter()
    attrs_v1 = Counter()
    filhos_v2 = Counter()
    attrs_v2 = Counter()
    outros_tags = Counter()
    fmt = defaultdict(Counter)
    ex = defaultdict(dict)
    total = Counter()

    def reg(campo, valor):
        f = forma_curta(valor.strip() if valor else valor)
        fmt[campo][f] += 1
        ex[campo].setdefault(f, valor)

    for arq in arquivos:
        bruto = arq.read_bytes()
        bom[bruto[:3] == b"\xef\xbb\xbf"] += 1
        m = re.match(rb'\s*<\?xml[^>]*encoding="([^"]+)"', bruto[:200])
        enc_decl[m.group(1).decode() if m else "<sem declaracao>"] += 1
        try:
            bruto.decode("utf-8")
            utf8_ok["utf8 valido"] += 1
        except UnicodeDecodeError:
            utf8_ok["NAO utf8"] += 1
        try:
            root = ET.fromstring(bruto)
        except ET.ParseError as e:
            erros_parse.append((arq.name, str(e)))
            continue
        raiz_tags[root.tag] += 1
        raiz_attrs[tuple(sorted(root.attrib))] += 1
        n1 = n2 = 0
        for el in root.iter():
            if el is root:
                continue
            if el.tag == "pagamento":
                n1 += 1
                filhos_v1[tuple(c.tag for c in el)] += 1
                attrs_v1[tuple(sorted(el.attrib))] += 1
                for c in el:
                    if c.tag in ("favorecido",):
                        for g in c:
                            reg(f"v1.favorecido.{g.tag}" if g.tag == "cnpj" else f"v1.fav.{g.tag}.len", g.text if g.tag == "cnpj" else str(len(g.text or "")))
                    elif c.tag == "contaDestino":
                        attrs_v1[("contaDestino",) + tuple(sorted(c.attrib))] += 1
                        for k, v in c.attrib.items():
                            reg(f"v1.contaDestino@{k}", v)
                        if c.text and c.text.strip():
                            reg("v1.contaDestino.text", c.text)
                    elif c.tag == "segundaVia":
                        attrs_v1[("segundaVia",) + tuple(sorted(c.attrib))] += 1
                        reg("v1.segundaVia.text", c.text or "")
                        for k, v in c.attrib.items():
                            reg(f"v1.segundaVia@{k}", v)
                    elif c.tag == "valor":
                        reg("v1.valor", c.text)
                        for k, v in c.attrib.items():
                            reg(f"v1.valor@{k}", v)
                    elif c.tag in ("descricao", "autenticacao"):
                        reg(f"v1.{c.tag}", c.text if c.tag == "autenticacao" else "x")
                    else:
                        reg(f"v1.{c.tag}", c.text)
            elif el.tag == "Registro":
                n2 += 1
                filhos_v2[tuple(c.tag for c in el)] += 1
                attrs_v2[tuple(sorted(el.attrib))] += 1
                for k, v in el.attrib.items():
                    reg(f"v2@{k}", v)
                for c in el:
                    if c.attrib:
                        attrs_v2[(c.tag,) + tuple(sorted(c.attrib))] += 1
                    for k, v in c.attrib.items():
                        reg(f"v2.{c.tag}@{k}", v if c.tag != "Fav" or k != "nome" else "x")
                    if c.tag == "Obs":
                        reg("v2.Obs", "x" if (c.text or "").strip() else "")
                    elif c.text and c.text.strip():
                        reg(f"v2.{c.tag}.text", c.text if c.tag != "Fav" else "x")
            else:
                # tags fora de pagamento/Registro que sejam filhos diretos da raiz
                pass
        for c in root:
            if c.tag not in ("pagamento", "Registro"):
                outros_tags[c.tag] += 1
        por_arquivo[arq.name] = (n1, n2)
        total["v1"] += n1
        total["v2"] += n2

    print("BOM:", dict(bom))
    print("encoding declarado:", dict(enc_decl))
    print("bytes:", dict(utf8_ok))
    print("erros de parse:", len(erros_parse), erros_parse[:5])
    print("tag raiz:", dict(raiz_tags), "attrs raiz:", dict(raiz_attrs))
    print("filhos diretos da raiz fora de pagamento/Registro:", dict(outros_tags))
    print("total registros:", dict(total), "soma", sum(total.values()))
    so1 = sum(1 for a, b in por_arquivo.values() if a and not b)
    so2 = sum(1 for a, b in por_arquivo.values() if b and not a)
    mis = sum(1 for a, b in por_arquivo.values() if a and b)
    print(f"arquivos so v1: {so1} | so v2: {so2} | mistos: {mis}")
    tam = [a + b for a, b in por_arquivo.values()]
    print("registros/arquivo min/max:", min(tam), max(tam))
    print("\n== v1: sequencias de filhos ==")
    for k, v in filhos_v1.most_common(20):
        print(f"  {v:6d} {k}")
    print("== v1: atributos ==")
    for k, v in attrs_v1.most_common(20):
        print(f"  {v:6d} {k}")
    print("\n== v2: sequencias de filhos ==")
    for k, v in filhos_v2.most_common(20):
        print(f"  {v:6d} {k}")
    print("== v2: atributos ==")
    for k, v in attrs_v2.most_common(20):
        print(f"  {v:6d} {k}")
    print("\n== formatos por campo (top 25) ==")
    for campo in sorted(fmt):
        print(f"-- {campo}  ({len(fmt[campo])} formatos)")
        for f, n in fmt[campo].most_common(25):
            print(f"  {n:6d}  {f!r:40}  ex: {ex[campo][f]!r}")


if __name__ == "__main__":
    main()
