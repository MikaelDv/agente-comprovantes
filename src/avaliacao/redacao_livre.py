"""Avaliação no conjunto de redação livre (``conjuntos/redacao_livre.csv``).

Para cada pedido reescrito, a referência é a extração determinística do texto **original**
(que bate com o gabarito em 100% do dev). Mede:
- quantos a extração determinística deixa de entender no texto reescrito, e em que campo;
- quantos desses o gatilho do plano B detecta (os não detectados são lidos errado em silêncio);
- ação final contra o gabarito e envios indevidos;
- com ``--com-llm``: quantos o LLM recupera, quantos piora, falhas (viram escalar), tokens e
  custo por mil pedidos.

Sem ``--com-llm`` nenhuma chamada é feita. Com ``--com-llm``, provedor e modelo vêm do ambiente
(``LLM_PROVEDOR``, ``LLM_MODELO``; ver ``agente.planob``); ``LLM_PROVEDOR=simulado`` roda o fluxo
com o cliente simulado, que não lê nada (serve só para testar o caminho).

Uso: cd src && python -m avaliacao.redacao_livre --base ../data/raw --interim ../data/interim \\
         --resultados ../resultados [--com-llm]
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from dataclasses import replace
from pathlib import Path

from agente.agente import Agente, carregar
from agente.planob import Config, PlanoB, carregar_env, criar_cliente, precisa_llm

from .particao import carregar as carregar_particao

RAIZ = Path(__file__).resolve().parents[2]
CAMPOS = ["fornecedor", "folha", "valor", "data", "forma"]


def campos(e) -> dict:
    return {"fornecedor": tuple(sorted(e.fornecedores)), "folha": e.folha,
            "valor": (e.valor_tipo, round(e.valor_min or 0, 2), round(e.valor_max or 0, 2)),
            "data": (e.data_min, e.data_max), "forma": e.forma}


def diferencas(ref, e) -> list[str]:
    a, b = campos(ref), campos(e)
    return [c for c in CAMPOS if a[c] != b[c]]


def avaliar_agente(ag: Agente, linhas, pedidos, gold) -> dict:
    out = {}
    for l in linhas:
        p = pedidos[l["id_pedido"]]
        r = ag.processar(replace(p, texto=l["texto_reescrito"]))
        out[l["id_pedido"]] = r
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="../data/raw")
    ap.add_argument("--interim", default="../data/interim")
    ap.add_argument("--resultados", default="../resultados")
    ap.add_argument("--conjunto", default=str(RAIZ / "conjuntos" / "redacao_livre.csv"))
    ap.add_argument("--com-llm", action="store_true")
    a = ap.parse_args()
    base = Path(a.base)
    dev, _ = carregar_particao(base / "treino" / "respostas_treino.csv")
    gold = {g["id_pedido"]: g for g in dev}
    with open(a.conjunto, encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert all(l["id_pedido"] in gold for l in linhas), "conjunto deve vir só do desenvolvimento"

    ag, todos = carregar(base, Path(a.interim))
    pedidos = {p.id_pedido: p for p in todos}
    ext = ag.extrator

    # gatilho do plano B nos 8.000 originais (sem chamada): fração de pedidos que chamariam o LLM
    gat8000 = Counter()
    n_gat8000 = 0
    for p in todos:
        m = precisa_llm(p.texto, ext.extrair(p.texto, p.recebido_em))
        n_gat8000 += bool(m)
        gat8000.update(m)

    ref = {i: ext.extrair(p.texto, p.recebido_em) for i, p in pedidos.items() if i in gold}
    det = {l["id_pedido"]: ext.extrair(l["texto_reescrito"], pedidos[l["id_pedido"]].recebido_em) for l in linhas}
    dif_det = {i: diferencas(ref[i], e) for i, e in det.items()}
    gat = {l["id_pedido"]: precisa_llm(l["texto_reescrito"], det[l["id_pedido"]]) for l in linhas}
    res_det = avaliar_agente(ag, linhas, pedidos, gold)

    res_llm, dif_llm, planob, cfg = None, None, None, None
    if a.com_llm:
        carregar_env(RAIZ / ".env")
        cfg = Config.do_ambiente()
        cliente = criar_cliente(cfg)
        if cliente is None:
            raise SystemExit("LLM_PROVEDOR vazio: defina anthropic ou simulado (ver agente/planob.py)")
        planob = PlanoB(cliente, ext)
        ag_llm = Agente(ag.cad, ag.indice, planob=planob)
        res_llm = avaliar_agente(ag_llm, linhas, pedidos, gold)
        dif_llm = {i: diferencas(ref[i], r.extracao) for i, r in res_llm.items()}

    def resumo_acoes(res):
        ok = sum(res[i].decisao.acao == gold[i]["acao"] for i in res)
        envios = [i for i in res if res[i].decisao.acao == "enviar"]
        indev = [i for i in envios if gold[i]["acao"] != "enviar" or res[i].decisao.protocolo != gold[i]["protocolo"]]
        return ok, len(envios), indev

    n = len(linhas)
    origem = Counter(l["origem"] for l in linhas)
    nao_entendeu = [i for i, d in dif_det.items() if d]
    silenciosos = [i for i in nao_entendeu if not gat[i]]
    L = ["# Conjunto de redação livre", "",
         f"Pedidos: {n} ({', '.join(f'{k}: {v}' for k, v in sorted(origem.items()))}), todos da parte de "
         "desenvolvimento. Referência: extração determinística do texto original.", "",
         "## Extração determinística no texto reescrito", "",
         f"- Entendeu tudo: **{n - len(nao_entendeu)}/{n}**; deixou de entender algum campo: **{len(nao_entendeu)}/{n}**.",
         f"- Desses, o gatilho do plano B detecta {len(nao_entendeu) - len(silenciosos)}; "
         f"**{len(silenciosos)} passariam sem aviso** (leitura errada em silêncio).",
         f"- Pedidos que chamariam o LLM no conjunto: {sum(bool(g) for g in gat.values())}/{n}.", "",
         "| campo | não entendido (determinístico) |", "| --- | --- |"]
    cont = Counter(c for d in dif_det.values() for c in d)
    L += [f"| {c} | {cont[c]} |" for c in CAMPOS]
    tr = Counter()
    tr_erro = Counter()
    for l in linhas:
        for t in filter(None, l["transformacoes"].split("|")):
            tr[t] += 1
            tr_erro[t] += bool(dif_det[l["id_pedido"]])
    if tr:
        L += ["", "| transformação (sintéticos) | pedidos | com algum campo não entendido |", "| --- | --- | --- |"]
        L += [f"| {t} | {tr[t]} | {tr_erro[t]} |" for t in sorted(tr)]
    ok, nenv, indev = resumo_acoes(res_det)
    L += ["", "### Ação final só com o determinístico", "",
          f"- Ação igual ao gabarito: **{ok}/{n}**; envios: {nenv}; **envios indevidos: {len(indev)}**"
          + (f" ({', '.join(indev)})" if indev else ""), "",
          "| pedido | origem | campos não entendidos | gatilho | gabarito | agente |", "| --- | --- | --- | --- | --- | --- |"]
    for l in linhas:
        i = l["id_pedido"]
        if dif_det[i] or res_det[i].decisao.acao != gold[i]["acao"]:
            L.append(f"| {i} | {l['origem']} | {', '.join(dif_det[i]) or '-'} | {', '.join(gat[i]) or '-'} | "
                     f"{gold[i]['acao']} | {res_det[i].decisao.acao} ({res_det[i].decisao.regra}) |")
    L += ["", "## Gatilho do plano B nos 8.000 pedidos originais (sem chamada)", "",
          f"Pedidos que chamariam o LLM: **{n_gat8000}/{len(todos)}** ({100 * n_gat8000 / len(todos):.2f}%). "
          f"Motivos: {dict(gat8000) or 'nenhum'}.", ""]

    if res_llm is None:
        L += ["## Plano B com LLM", "", "Não rodado nesta execução (sem `--com-llm`).", ""]
        nome = "redacao_livre.md"
    else:
        rec = [i for i in nao_entendeu if not dif_llm[i]]
        piorou = [i for i, d in dif_det.items() if not d and dif_llm[i]]
        falhas = [i for i, r in res_llm.items() if r.decisao.regra == "planob_falha"]
        nverif = [i for i, r in res_llm.items() if r.planob and r.planob.nao_verificados]
        ok2, nenv2, indev2 = resumo_acoes(res_llm)
        precos = cfg.precos()
        custo = planob.custo_usd(precos)
        L += [f"## Plano B com LLM (provedor `{cfg.provedor}`, modelo `{planob.cliente.modelo}`)", "",
              f"- Chamadas: {planob.chamadas}; tokens de entrada: {planob.tokens_entrada}; de saída: {planob.tokens_saida}.",
              f"- Recuperados pelo LLM (determinístico errava, agora bate com a referência): **{len(rec)}/{len(nao_entendeu)}**.",
              f"- Pioraram (determinístico acertava, agora não): {len(piorou)}" + (f" ({', '.join(piorou)})" if piorou else "") + ".",
              f"- Falhas do LLM, escaladas: {len(falhas)}; com campo não verificado: {len(nverif)}.",
              f"- Ação igual ao gabarito: **{ok2}/{n}**; envios: {nenv2}; **envios indevidos: {len(indev2)}**"
              + (f" ({', '.join(indev2)})" if indev2 else "") + "."]
        if custo is not None and planob.chamadas:
            por_chamada = custo / planob.chamadas
            L += [f"- Custo: US$ {custo:.4f} no conjunto; US$ {por_chamada:.5f} por chamada.",
                  f"- Custo por mil pedidos **em redação livre** (todos chamando): US$ {1000 * por_chamada:.2f}.",
                  f"- Custo por mil pedidos **no tráfego da base** ({100 * n_gat8000 / len(todos):.2f}% chamam): "
                  f"US$ {1000 * por_chamada * n_gat8000 / len(todos):.2f}."]
        else:
            L.append("- Custo: sem preço conhecido para o modelo (defina LLM_PRECO_ENTRADA_MTOK e LLM_PRECO_SAIDA_MTOK).")
        L += ["", "| pedido | determinístico | com LLM | situação do LLM | gabarito | agente |",
              "| --- | --- | --- | --- | --- | --- |"]
        for l in linhas:
            i = l["id_pedido"]
            r = res_llm[i]
            if dif_det[i] or dif_llm[i] or r.decisao.acao != gold[i]["acao"]:
                s = r.planob.situacao + (f": {r.planob.motivo}" if r.planob and r.planob.motivo else "") if r.planob else "-"
                L.append(f"| {i} | {', '.join(dif_det[i]) or 'ok'} | {', '.join(dif_llm[i]) or 'ok'} | {s} | "
                         f"{gold[i]['acao']} | {r.decisao.acao} ({r.decisao.regra}) |")
        nome = f"redacao_livre_llm_{cfg.provedor}.md"
    md = "\n".join(L) + "\n"
    Path(a.resultados, nome).write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
