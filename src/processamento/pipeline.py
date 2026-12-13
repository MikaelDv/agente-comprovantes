"""Etapas 1 e 2: lê a base, consolida os pagamentos e grava os intermediários.

Uso: python -m processamento.pipeline --base data/raw --saida data/interim --resumo resultados/processamento_resumo.json

Os CSV em ``data/interim`` contêm dados da base e ficam fora do git. O resumo JSON em
``resultados/`` traz só contagens.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .cadastro import carregar_cadastro
from .consolidacao import Pagamento, carregar_registros, consolidar
from .pedidos import carregar_pedidos


def _gravar_csv(caminho: Path, linhas: list[dict]):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        if not linhas:
            return
        w = csv.DictWriter(f, fieldnames=list(linhas[0].keys()))
        w.writeheader()
        for l in linhas:
            w.writerow({k: ("|".join(v) if isinstance(v, list) else v) for k, v in l.items()})


def executar(base: Path, saida: Path | None = None, resumo: Path | None = None) -> dict:
    t0 = time.perf_counter()
    cad = carregar_cadastro(base / "centros_de_custo.xlsx")
    registros, descartes = carregar_registros(base)
    pagamentos, orfaos = consolidar(registros, cad)
    pedidos = carregar_pedidos(base, cad)
    dur = time.perf_counter() - t0

    def pag(p: Pagamento) -> dict:
        d = asdict(p)
        d["data"] = p.data.isoformat() if p.data else None
        return d

    if saida:
        _gravar_csv(saida / "registros.csv", [
            {**{k: v for k, v in asdict(r).items() if k != "bruto"},
             "data": r.data.isoformat() if r.data else None} for r in registros])
        _gravar_csv(saida / "pagamentos.csv", [pag(p) for p in pagamentos])
        _gravar_csv(saida / "orfaos.csv", [pag(p) for p in orfaos])
        _gravar_csv(saida / "pedidos.csv", [
            {**asdict(p), "recebido_em": p.recebido_em.isoformat() if p.recebido_em else None} for p in pedidos])

    flags_reg = Counter(f for r in registros for f in r.flags)
    flags_pag = Counter(f for p in pagamentos for f in p.flags)
    flags_orf = Counter(f for p in orfaos for f in p.flags)
    res = {
        "duracao_s": round(dur, 1),
        "arquivos_e_descartes": dict(sorted(descartes.items())),
        "registros": len(registros),
        "registros_por_origem": dict(Counter(r.origem for r in registros)),
        "registros_por_layout": dict(Counter(r.layout for r in registros)),
        "pagamentos_com_protocolo": len(pagamentos),
        "orfaos_sem_protocolo": len(orfaos),
        "pagamentos_por_n_registros": dict(Counter(p.n_registros for p in pagamentos)),
        "escolha_entre_copias": {
            "vias_1_e_2_escolheu_via_2": sum(1 for p in pagamentos if "vias_1_e_2" in p.flags and p.via == 2),
            "copias_1_1_mesmo_arquivo": sum(1 for p in pagamentos if "copias_vias_1_1" in p.flags and "copias_em_arquivos_diferentes" not in p.flags),
            "copias_1_1_arquivos_diferentes": sum(1 for p in pagamentos if "copias_vias_1_1" in p.flags and "copias_em_arquivos_diferentes" in p.flags),
        },
        "fornecedor": {
            "identificado": sum(1 for p in pagamentos + orfaos if p.fornecedor_cnpj),
            "nao_identificado": sum(1 for p in pagamentos + orfaos if not p.fornecedor_cnpj),
        },
        "flags_por_registro": dict(sorted(flags_reg.items())),
        "flags_por_pagamento": dict(sorted(flags_pag.items())),
        "flags_por_orfao": dict(sorted(flags_orf.items())),
        "pedidos": len(pedidos),
        "pedidos_por_canal": dict(Counter(p.canal for p in pedidos)),
        "pedidos_flags": dict(Counter(f for p in pedidos for f in p.flags)),
        "pedidos_sem_area": sum(1 for p in pedidos if not p.area),
    }
    if resumo:
        resumo.parent.mkdir(parents=True, exist_ok=True)
        resumo.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default="data/raw", type=Path)
    ap.add_argument("--saida", default="data/interim", type=Path)
    ap.add_argument("--resumo", default="resultados/processamento_resumo.json", type=Path)
    a = ap.parse_args()
    res = executar(a.base, a.saida, a.resumo)
    print(json.dumps({k: v for k, v in res.items() if not k.startswith("flags")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
