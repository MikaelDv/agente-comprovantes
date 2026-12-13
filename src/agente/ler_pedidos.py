"""Etapa 3: extrai o conteúdo dos 8.000 pedidos e mede a cobertura.

Grava ``data/interim/extracoes.csv`` (fora do git) e um resumo só com contagens em
``resultados/extracao_cobertura.json``.

Uso: cd src && python -m agente.ler_pedidos --base ../data/raw --saida ../data/interim \
         --resumo ../resultados/extracao_cobertura.json
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from pathlib import Path

from processamento.cadastro import carregar_cadastro
from processamento.pedidos import carregar_pedidos

from .extracao import Extrator

CAMPOS = ["id_pedido", "canal", "fornecedor_tipo", "fornecedor_mencao", "fornecedores", "folha",
          "valor_tipo", "valor_min", "valor_max", "data_tipo", "data_min", "data_max", "forma",
          "protocolo", "completa", "residuo", "flags", "origem"]


def extrair_todos(base: Path):
    cad = carregar_cadastro(base / "centros_de_custo.xlsx")
    pedidos = carregar_pedidos(base, cad)
    x = Extrator(cad)
    return cad, pedidos, [(p, x.extrair(p.texto, p.recebido_em)) for p in pedidos]


def resumir(pares) -> dict:
    c = {k: Counter() for k in ("fornecedor", "valor", "data", "forma", "combinacao", "flags")}
    completas = 0
    for p, e in pares:
        c["fornecedor"][e.fornecedor_tipo] += 1
        c["valor"][e.valor_tipo or "ausente"] += 1
        c["data"][e.data_tipo or "ausente"] += 1
        c["forma"][e.forma or "ausente"] += 1
        identifica = e.fornecedor_tipo not in ("ausente", "fora_cadastro")
        c["combinacao"][" + ".join(
            [("fornecedor" if identifica else f"fornecedor:{e.fornecedor_tipo}")]
            + (["valor"] if e.valor_tipo else []) + ([f"data:{e.data_tipo}"] if e.data_tipo else []))] += 1
        for f in e.flags:
            c["flags"][f] += 1
        completas += e.completa
    n = len(pares)
    return {
        "pedidos": n,
        "lidos_por_completo": completas,
        "com_residuo_nao_explicado": n - completas,
        "fornecedor_do_cadastro_identificado": sum(
            v for k, v in c["fornecedor"].items() if k not in ("ausente", "fora_cadastro")),
        **{k: dict(v.most_common()) for k, v in c.items()},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="../data/raw")
    ap.add_argument("--saida", default="../data/interim")
    ap.add_argument("--resumo", default="../resultados/extracao_cobertura.json")
    a = ap.parse_args()
    t0 = time.time()
    _, _, pares = extrair_todos(Path(a.base))
    Path(a.saida).mkdir(parents=True, exist_ok=True)
    with open(Path(a.saida) / "extracoes.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, CAMPOS)
        w.writeheader()
        for p, e in pares:
            d = {k: getattr(e, k, None) for k in CAMPOS if k not in ("id_pedido", "canal")}
            d.update(id_pedido=p.id_pedido, canal=p.canal, fornecedores="|".join(e.fornecedores),
                     flags="|".join(e.flags), completa=e.completa)
            w.writerow(d)
    r = {"duracao_s": round(time.time() - t0, 1), **resumir(pares)}
    Path(a.resumo).write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
