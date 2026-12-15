"""Agente de ponta a ponta: pedido -> extração -> busca -> regras -> resposta validada.

Uso: cd src && python -m agente.agente --base ../data/raw --interim ../data/interim \
         --saida ../resultados/predicoes.csv
Pré-requisito: ``python -m processamento.pipeline`` (gera data/interim/pagamentos.csv e orfaos.csv).
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path

from processamento.cadastro import Cadastro, carregar_cadastro
from processamento.pedidos import Pedido, carregar_pedidos

from .busca import Indice, buscar
from .extracao import Extracao, Extrator
from .planob import PlanoB, Status
from .regras import Decisao, decidir
from .resposta import GENERICA, redigir, validar

# Nomes do README da base; a página do case usa Id_pedido/Protocolo/Arquivo/Justificativa
# (pendência registrada no README do projeto).
COLUNAS = ["id_pedido", "acao", "protocolo", "arquivo", "justificativa", "resposta_rascunho"]


@dataclass
class Resultado:
    pedido: Pedido
    extracao: Extracao
    decisao: Decisao
    resposta: str
    erros_validacao: list[str]
    firmes: list = None
    incertos: list = None
    planob: Status | None = None


M_PLANOB_FALHA = "Leitura assistida do texto falhou; escalar para o financeiro."
M_PLANOB_NAO_VERIFICADO = ("Campo lido pelo LLM sem conferência em código ({campos}); "
                           "escalar para o financeiro.")


class Agente:
    def __init__(self, cad: Cadastro, indice: Indice, ordem: str = "ambiguidade_primeiro",
                 desconhecido_compativel: bool = True, usar_incertos: bool = True,
                 valor_exato_prevalece: bool = True, planob: PlanoB | None = None):
        self.cad, self.indice = cad, indice
        self.planob = planob
        self.extrator = Extrator(cad)
        self.ordem = ordem
        self.desconhecido_compativel = desconhecido_compativel
        self.usar_incertos = usar_incertos
        self.valor_exato_prevalece = valor_exato_prevalece

    def processar(self, p: Pedido) -> Resultado:
        e = self.extrator.extrair(p.texto, p.recebido_em)
        st = None
        if self.planob is not None:
            e, st = self.planob.completar(p.texto, p.recebido_em, e)
            if st.situacao == "falha":  # falha do LLM vira escalar
                d = Decisao("escalar", M_PLANOB_FALHA, regra="planob_falha", flags=[st.motivo])
                texto = redigir(d, e, p.solicitante, self.cad)
                return Resultado(p, e, d, texto, validar(texto, d), [], [], st)
        firmes, incertos = buscar(e, self.indice, self.desconhecido_compativel, self.usar_incertos,
                                  self.valor_exato_prevalece)
        d = decidir(e, firmes, incertos, p.area, self.cad, self.ordem)
        if st is not None and st.nao_verificados and d.acao == "enviar":
            # campo lido pelo LLM que o código não conseguiu conferir: não envia
            d = Decisao("escalar", M_PLANOB_NAO_VERIFICADO.format(campos=", ".join(st.nao_verificados)),
                        protocolo=d.protocolo, arquivo=d.arquivo, pagamento=d.pagamento, cc=d.cc,
                        n_firmes=d.n_firmes, n_incertos=d.n_incertos, regra="planob_nao_verificado",
                        flags=d.flags)
        texto = redigir(d, e, p.solicitante, self.cad)
        erros = validar(texto, d)
        if erros:  # nunca sai rascunho que fere a política: vira escalar genérico
            d = Decisao("escalar", "Rascunho reprovado no validador; escalar para o financeiro.",
                        regra="validador", flags=d.flags + [f"validador_{x}" for x in erros])
            texto = GENERICA
        return Resultado(p, e, d, texto, erros, firmes, incertos, st)


def carregar(base: Path, interim: Path, **opcoes) -> tuple[Agente, list[Pedido]]:
    cad = carregar_cadastro(base / "centros_de_custo.xlsx")
    return Agente(cad, Indice.de_csv(interim, cad), **opcoes), carregar_pedidos(base, cad)


def gravar(resultados: list[Resultado], caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUNAS)
        for r in resultados:
            w.writerow([r.pedido.id_pedido, r.decisao.acao, r.decisao.protocolo or "",
                        r.decisao.arquivo or "", r.decisao.motivo, r.resposta])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="../data/raw")
    ap.add_argument("--interim", default="../data/interim")
    ap.add_argument("--saida", default="../resultados/predicoes.csv")
    a = ap.parse_args()
    ag, pedidos = carregar(Path(a.base), Path(a.interim))
    gravar([ag.processar(p) for p in pedidos], Path(a.saida))
    print(f"{len(pedidos)} pedidos -> {a.saida}")


if __name__ == "__main__":
    main()
