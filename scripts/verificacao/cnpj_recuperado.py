"""Conta, por critério de recuperação de CNPJ, o que a regra de resolver_fornecedor decidiu.

Critérios: letra O no lugar de 0, espaço no meio, 13 dígitos (um dígito faltando).
Uso: PYTHONPATH=src python scripts/verificacao/cnpj_recuperado.py data/raw
Imprime só contagens, por registro (não por pagamento).
"""
import sys
from collections import Counter
from pathlib import Path

from processamento.cadastro import carregar_cadastro
from processamento.consolidacao import carregar_registros, resolver_fornecedor

base = Path(sys.argv[1])
cad = carregar_cadastro(base / "centros_de_custo.xlsx")
regs, _ = carregar_registros(base)

c = Counter()
pos = Counter()
for r in regs:
    crit = [f.removeprefix("cnpj_") for f in ("cnpj_letra_o", "cnpj_espaco", "cnpj_incompleto") if f in r.flags]
    if not crit:
        continue
    cnpj, ev = resolver_fornecedor(r, cad)
    c[("+".join(crit), ev[-1])] += 1
    if r.cnpj_parcial:  # onde estava o dígito faltante (último, se o que sobra é prefixo)
        cands = [f for f in cad.fornecedores
                 if any(f.cnpj[:i] + f.cnpj[i + 1:] == r.cnpj_parcial for i in range(14))]
        onde = "último" if any(f.cnpj[:13] == r.cnpj_parcial for f in cands) else "meio"
        pos[(onde, ev[-1])] += 1

for (crit, ev), v in sorted(c.items()):
    print(f"{v:6d}  {crit:10s} {ev}")
print("total", sum(c.values()))
print("13 dígitos, por posição do dígito faltante:")
for (onde, ev), v in sorted(pos.items()):
    print(f"{v:6d}  {onde:6s} {ev}")
