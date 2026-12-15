"""Etapa 6: avaliação na parte de DESENVOLVIMENTO do gabarito (140) e medições de desenho.

Gera ``resultados/predicoes.csv`` (8.000) e ``resultados/avaliacao_dev.md``. A conferência
final (60) só é lida com ``--conferencia``, que deve ser usado uma única vez, no fim.

Uso: cd src && python -m avaliacao.avaliar --base ../data/raw --interim ../data/interim
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import Counter
from pathlib import Path

from agente.agente import Agente, carregar, gravar
from agente.busca import Indice

from .particao import carregar as carregar_particao

ACOES = ["enviar", "pedir_informacao", "escalar"]

NOTA_DEV = (
    "## Origem do resultado\n\n"
    "Os 140/140 **não** vieram da primeira rodada. A primeira avaliação nesta parte deu **128/140**: "
    "os 12 erros eram do mesmo tipo (o pedido traz valor exato, um pagamento bate e os demais "
    "candidatos não têm valor registrado). A partir desses 12 erros do próprio conjunto foi criada a "
    "regra geral \"valor exato confirmado prevalece sobre valor desconhecido\", e só então o "
    "resultado chegou a 140/140. Por isso este número mede o ajuste, não a generalização; a "
    "conferência final (60 pedidos, nunca usados para ajuste) é a medida que vale.\n\n")


NOTA_CONF = (
    "## Como esta rodada foi feita\n\n"
    "Rodada única nos 60 pedidos separados na sessão 1, com o código já commitado antes de ver o "
    "resultado. Nenhum ajuste foi feito depois. As regras foram escritas olhando só os 140 de "
    "desenvolvimento, inclusive a regra do valor exato, criada a partir de 12 erros daquela parte.\n\n")


def _binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def intervalo_clopper_pearson(k: int, n: int, confianca: float = 0.95) -> tuple[float, float]:
    """Intervalo exato (Clopper-Pearson) para uma proporção k/n, por bissecção na binomial."""
    a = (1 - confianca) / 2

    def bissec(f):
        lo, hi = 0.0, 1.0
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return (lo + hi) / 2

    inf = 0.0 if k == 0 else bissec(lambda p: 1 - _binom_cdf(k - 1, n, p) < a)
    sup = 1.0 if k == n else bissec(lambda p: _binom_cdf(k, n, p) > a)
    return inf, sup


def bloco_intervalo(m) -> str:
    k = m["envios_indevidos"]
    L = ["## Intervalo de confiança para envios indevidos", "",
         "Intervalo exato de Clopper-Pearson, 95%. Zero erros numa amostra pequena **não** é risco "
         "zero: o limite superior é a maior taxa ainda compatível com o que foi observado.", "",
         "| base da taxa | indevidos | n | taxa observada | IC 95% |", "| --- | --- | --- | --- | --- |"]
    for nome, n in (("por pedido avaliado", m["n"]), ("por envio feito", m["envios"])):
        if n:
            lo, hi = intervalo_clopper_pearson(k, n)
            L.append(f"| {nome} | {k} | {n} | {100 * k / n:.1f}% | {100 * lo:.1f}% a {100 * hi:.1f}% |")
    return "\n".join(L) + "\n\n"


def rodar(ag: Agente, pedidos) -> dict:
    return {p.id_pedido: ag.processar(p) for p in pedidos}


def metricas(res: dict, gold: list[dict]) -> dict:
    conf = Counter()
    m = Counter()
    erros = []
    for g in gold:
        r = res[g["id_pedido"]]
        d = r.decisao
        conf[(g["acao"], d.acao)] += 1
        m["n"] += 1
        acao_ok = g["acao"] == d.acao
        m["acao_ok"] += acao_ok
        if g["protocolo"]:
            m["prot_n"] += 1
            m["prot_ok"] += (d.protocolo or "") == g["protocolo"]
        if g["arquivo"]:
            m["arq_n"] += 1
            m["arq_ok"] += (d.arquivo or "") == g["arquivo"]
        if d.acao == "enviar":
            m["envios"] += 1
            if g["acao"] != "enviar" or d.protocolo != g["protocolo"]:
                m["envios_indevidos"] += 1
        prot_ok = (d.protocolo or "") == g["protocolo"]
        arq_ok = (d.arquivo or "") == g["arquivo"]
        if not (acao_ok and prot_ok and arq_ok):
            erros.append({"id": g["id_pedido"], "gold": g, "pred": d, "extracao": r.extracao,
                          "tipo": "acao" if not acao_ok else ("protocolo" if not prot_ok else "arquivo")})
    return {"conf": conf, "m": m, "erros": erros}


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "0/0"


def relatorio(nome_parte, base_m, variantes, dist8000, dist_gold, validador, n_mudancas) -> str:
    c, m, erros = base_m["conf"], base_m["m"], base_m["erros"]
    parte_curta = "conferência" if nome_parte.startswith("conferência") else "dev"
    L = [f"# Avaliação na parte de {nome_parte}", "",
         "Gerado por `python -m avaliacao.avaliar`. Comparação com o gabarito por pedido.", "",
         "## Resultado do agente (configuração padrão)", "",
         f"- Ação correta: **{pct(m['acao_ok'], m['n'])}**",
         f"- Protocolo igual ao do gabarito (linhas com protocolo no gabarito, inclusive listas): "
         f"**{pct(m['prot_ok'], m['prot_n'])}**",
         f"- Arquivo igual ao do gabarito (linhas com arquivo no gabarito): **{pct(m['arq_ok'], m['arq_n'])}**",
         f"- Envios: {m['envios']}; **envios indevidos** (gabarito não manda enviar, ou manda enviar "
         f"outro protocolo): **{m['envios_indevidos']}**",
         f"- Rascunhos reprovados no validador (nos 8.000): {validador}", "",
         "### Matriz de confusão (linhas: gabarito; colunas: agente)", "",
         "| gabarito \\ agente | " + " | ".join(ACOES) + " | total |",
         "| --- | " + " | ".join("---" for _ in ACOES) + " | --- |"]
    for g in ACOES:
        L.append(f"| {g} | " + " | ".join(str(c[(g, p)]) for p in ACOES) +
                 f" | {sum(c[(g, p)] for p in ACOES)} |")
    L += ["", "### Erros, um a um", ""]
    if not erros:
        L.append("Nenhum.")
    else:
        L += ["| pedido | tipo | gabarito | agente | regra do agente | firmes/incertos | fornecedor no texto | motivo do gabarito |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for e in erros:
            g, d, x = e["gold"], e["pred"], e["extracao"]
            L.append(f"| {e['id']} | {e['tipo']} | {g['acao']} {g['protocolo'] or '-'} {g['arquivo'] or ''} | "
                     f"{d.acao} {d.protocolo or '-'} {d.arquivo or ''} | {d.regra} | {d.n_firmes}/{d.n_incertos} | "
                     f"{x.fornecedor_tipo} | {g['motivo']} |")
    L += ["", "## Medições de desenho", "",
          "Cada variante muda uma escolha e roda os 8.000 pedidos. \"Mudam\" conta os pedidos cuja ação "
          "difere da configuração padrão.", "",
          f"| variante | ação correta ({parte_curta}) | protocolo ({parte_curta}) | envios indevidos ({parte_curta}) "
          f"| pedidos que mudam de ação (8.000) |",
          "| --- | --- | --- | --- | --- |"]
    for nome, vm in variantes:
        mm = vm["m"]
        L.append(f"| {nome} | {pct(mm['acao_ok'], mm['n'])} | {pct(mm['prot_ok'], mm['prot_n'])} | "
                 f"{mm['envios_indevidos']} | {n_mudancas.get(nome, 0)} |")
    tot8 = sum(dist8000.values())
    totg = sum(dist_gold.values())
    L += ["", "## Distribuição das ações nos 8.000, comparada à do gabarito", "",
          f"| ação | agente nos 8.000 | gabarito ({parte_curta}) |", "| --- | --- | --- |"]
    for a in ACOES:
        L.append(f"| {a} | {pct(dist8000[a], tot8)} | {pct(dist_gold[a], totg)} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="../data/raw")
    ap.add_argument("--interim", default="../data/interim")
    ap.add_argument("--resultados", default="../resultados")
    ap.add_argument("--conferencia", action="store_true",
                    help="avalia nos 60 da conferência final (usar uma única vez, no fim)")
    a = ap.parse_args()
    base, interim, saida = Path(a.base), Path(a.interim), Path(a.resultados)
    dev, conf = carregar_particao(base / "treino" / "respostas_treino.csv")
    gold, nome_parte = (conf, "conferência final (60)") if a.conferencia else (dev, "desenvolvimento (140)")

    ag, pedidos = carregar(base, interim)
    padrao = rodar(ag, pedidos)
    gravar(list(padrao.values()), saida / "predicoes.csv")
    base_m = metricas(padrao, gold)

    variantes, mudancas = [("padrão", base_m)], {}
    opcoes = [("ordem: permissão antes da ambiguidade", dict(ordem="permissao_primeiro")),
              ("campo desconhecido tratado como incompatível", dict(desconhecido_compativel=False)),
              ("sem candidatos incertos (órfãos e sem fornecedor)", dict(usar_incertos=False)),
              ("sem a regra do valor exato", dict(valor_exato_prevalece=False))]
    for nome, op in opcoes:
        ag2 = Agente(ag.cad, Indice.de_csv(interim, ag.cad), **op)
        r2 = rodar(ag2, pedidos)
        variantes.append((nome, metricas(r2, gold)))
        mudancas[nome] = sum(r2[k].decisao.acao != padrao[k].decisao.acao for k in padrao)

    from agente.regras import permissao
    amb = Counter()
    amb8000 = 0
    gold_ids = {g["id_pedido"]: g for g in gold}
    for k, r in padrao.items():
        if r.decisao.regra == "3_6_ambiguo" and not any(
                permissao(c, r.pedido.area, ag.cad)[0] for c in r.firmes):
            amb8000 += 1
            if k in gold_ids:
                amb[gold_ids[k]["acao"]] += 1
    extra_amb = (f"Pedidos ambíguos (2+ candidatos) em que **nenhum** candidato firme poderia ser "
                 f"enviado ao solicitante: {amb8000} nos 8.000; na parte avaliada, {sum(amb.values())}, "
                 f"e o gabarito faz: {dict(amb) or 'nenhum caso'}.")
    dist8000 = Counter(r.decisao.acao for r in padrao.values())
    dist_gold = Counter(g["acao"] for g in gold)
    validador = sum(bool(r.erros_validacao) for r in padrao.values())
    md = relatorio(nome_parte, base_m, variantes, dist8000, dist_gold, validador, mudancas)
    titulo, resto = md.split("\n", 1)
    md = titulo + "\n\n" + (NOTA_CONF if a.conferencia else NOTA_DEV) + bloco_intervalo(base_m["m"]) + resto.lstrip("\n")
    md += "\n## Ordem das regras\n\n" + extra_amb + "\n"
    regras = Counter(r.decisao.regra for r in padrao.values())
    incertos = Counter(r.decisao.regra for r in padrao.values() if r.incertos)
    md += ("\n## Regra que decidiu, nos 8.000\n\n| regra | pedidos | com candidato incerto |\n| --- | --- | --- |\n"
           + "".join(f"| {k} | {v} | {incertos.get(k, 0)} |\n" for k, v in regras.most_common()))
    arq = saida / ("avaliacao_conferencia.md" if a.conferencia else "avaliacao_dev.md")
    arq.write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
