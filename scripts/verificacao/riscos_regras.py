"""Riscos de duas escolhas das regras, medidos nos 8.000 pedidos. Não lê a conferência final.

1. Regra "valor exato confirmado prevalece sobre valor desconhecido":
   - pares de pagamentos distintos (protocolos diferentes) do mesmo fornecedor com o mesmo valor
     ao centavo;
   - nos envios que a regra cria (pedidos que seriam pedir_informacao sem ela e viram enviar),
     quantos são de fornecedor com algum par assim;
   - estimativa de envios errados esperados. Se o pedido traz o valor certo, o envio só erra
     quando o pagamento verdadeiro é um dos d candidatos sem valor registrado e o pagamento que
     bateu é coincidência. Com q = chance de dois pagamentos do mesmo fornecedor terem o mesmo
     valor ao centavo, P(erro) = d*q / (1 + d*q). A soma sobre os envios dá o número esperado.

2. Limitação conhecida (sem regra): pedidos que viram pedir_informacao apenas porque há
   candidato de data desconhecida, quando exatamente um outro pagamento bate com o dia citado.

Uso: PYTHONPATH=src python scripts/verificacao/riscos_regras.py data/raw data/interim [saida.json]
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from agente.agente import Agente, carregar
from agente.busca import Indice, buscar
from agente.regras import decidir
from avaliacao.particao import carregar as carregar_particao

base, interim = Path(sys.argv[1]), Path(sys.argv[2])
saida = Path(sys.argv[3]) if len(sys.argv) > 3 else None
dev, _ = carregar_particao(base / "treino" / "respostas_treino.csv")
gold_dev = {g["id_pedido"]: g for g in dev}

ag, pedidos = carregar(base, interim)
ind = ag.indice
ind_sem = Indice.de_csv(interim, ag.cad)  # índice separado: Candidato guarda estado da busca

# --- 1a. pares de mesmo valor por fornecedor -------------------------------------------------
pares_total = pares_mesmo_valor = 0
forn_com_par = set()
valores_repetidos = Counter()  # quantas vezes o mesmo valor aparece (2, 3, ...)
for cnpj, pags in ind.por_forn.items():
    vals = [round(p.valor * 100) for p in pags if p.valor is not None]
    n = len(vals)
    pares_total += n * (n - 1) // 2
    for v, k in Counter(vals).items():
        if k >= 2:
            pares_mesmo_valor += k * (k - 1) // 2
            forn_com_par.add(cnpj)
            valores_repetidos[k] += 1
q_global = pares_mesmo_valor / pares_total


def q_forn(cnpj):
    vals = [round(p.valor * 100) for p in ind.por_forn[cnpj] if p.valor is not None]
    n = len(vals)
    tot = n * (n - 1) // 2
    return sum(k * (k - 1) // 2 for k in Counter(vals).values()) / tot if tot else 0.0


# --- por pedido: padrão x sem a regra do valor exato -----------------------------------------
novos_envios = []  # (id, cnpj, d)
lim = Counter()
lim_dev = Counter()
lim_n_desc = Counter()
lim_permitido = Counter()
for p in pedidos:
    e = ag.extrator.extrair(p.texto, p.recebido_em)
    f1, i1 = buscar(e, ind)
    d1 = decidir(e, f1, i1, p.area, ag.cad)
    # 2. limitação: só o candidato de data desconhecida impede o envio
    if d1.regra == "3_6_ambiguo" and e.data_tipo == "dia":
        todos = f1 + i1
        confirmados = [c for c in todos if "data" not in c.desconhecidos]
        if len(confirmados) == 1 and not confirmados[0].incerto:
            lim["pedidos"] += 1
            lim_n_desc[len(todos) - 1] += 1
            ok = decidir(e, confirmados, [], p.area, ag.cad).acao
            lim_permitido[ok] += 1
            if p.id_pedido in gold_dev:
                lim_dev[gold_dev[p.id_pedido]["acao"]] += 1
    # 1b. envios criados pela regra do valor exato
    if d1.acao == "enviar":
        d_desc = 0
        f0, i0 = buscar(e, ind_sem, valor_exato_prevalece=False)
        d0 = decidir(e, f0, i0, p.area, ag.cad)
        if d0.acao == "pedir_informacao":
            d_desc = sum("valor" in c.desconhecidos for c in f0 + i0)
            novos_envios.append((p.id_pedido, d1.pagamento.fornecedor_cnpj, d_desc))

com_par = [x for x in novos_envios if x[1] in forn_com_par]
esperado_global = sum(d * q_global / (1 + d * q_global) for _, _, d in novos_envios)
esperado_forn = sum(d * q_forn(c) / (1 + d * q_forn(c)) for _, c, d in novos_envios)

res = {
    "valor_exato": {
        "fornecedores_com_pagamento": len(ind.por_forn),
        "pares_de_pagamentos_do_mesmo_fornecedor_com_valor": pares_total,
        "pares_com_mesmo_valor_ao_centavo": pares_mesmo_valor,
        "q_global": q_global,
        "fornecedores_com_algum_par": len(forn_com_par),
        "valores_repetidos_por_multiplicidade": dict(sorted(valores_repetidos.items())),
        "envios_criados_pela_regra": len(novos_envios),
        "envios_criados_de_fornecedor_com_par": len(com_par),
        "candidatos_sem_valor_descartados_por_envio": dict(sorted(Counter(d for _, _, d in novos_envios).items())),
        "envios_errados_esperados_q_global": round(esperado_global, 3),
        "envios_errados_esperados_q_por_fornecedor": round(esperado_forn, 3),
    },
    "limitacao_data_desconhecida": {
        "pedidos_8000": lim["pedidos"],
        "por_numero_de_candidatos_de_data_desconhecida": dict(sorted(lim_n_desc.items())),
        "acao_se_o_candidato_confirmado_fosse_o_unico": dict(lim_permitido),
        "na_parte_dev_acao_do_gabarito": dict(lim_dev),
    },
}
txt = json.dumps(res, ensure_ascii=False, indent=2)
print(txt)
if saida:
    saida.write_text(txt + "\n", encoding="utf-8")
