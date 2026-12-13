"""Partição fixa do gabarito (200 pedidos) em desenvolvimento e conferência final.

A partição é determinística (hash do id com sal fixo), estratificada por ação, e foi
congelada na sessão 1, antes de qualquer regra de decisão ser escrita. A parte de
conferência (30%) só deve ser usada para medir, nunca para ajustar regra.
"""
import csv
import hashlib
from collections import defaultdict
from pathlib import Path

SAL = "agente-comprovantes/particao-v1"
FRACAO_CONFERENCIA = 0.30


def _chave(id_pedido: str) -> str:
    return hashlib.sha256(f"{SAL}|{id_pedido}".encode()).hexdigest()


def particionar(linhas):
    """Recebe as linhas do gabarito (dicts com id_pedido e acao); devolve (dev, conferencia)."""
    por_acao = defaultdict(list)
    for linha in linhas:
        por_acao[linha["acao"]].append(linha)
    dev, conf = [], []
    for acao in sorted(por_acao):
        ordenadas = sorted(por_acao[acao], key=lambda l: _chave(l["id_pedido"]))
        n = round(len(ordenadas) * FRACAO_CONFERENCIA)
        conf.extend(ordenadas[:n])
        dev.extend(ordenadas[n:])
    return dev, conf


def carregar(caminho="data/raw/treino/respostas_treino.csv"):
    with open(Path(caminho), encoding="utf-8", newline="") as f:
        return particionar(list(csv.DictReader(f)))


if __name__ == "__main__":
    from collections import Counter
    d, c = carregar()
    print("dev:", len(d), dict(Counter(l["acao"] for l in d)))
    print("conferencia:", len(c), dict(Counter(l["acao"] for l in c)))
