"""Regras de decisão da política, em código testável.

Entrada: a extração do pedido, os candidatos da busca, a área do solicitante (sempre do
cadastro) e o cadastro. Saída: ação, protocolo, arquivo, motivo e o pagamento escolhido.

Ordem padrão (``ordem="ambiguidade_primeiro"``):
1. Pedido sem fornecedor do cadastro, ou sem nenhum candidato -> escalar (regra 5).
2. Só candidatos incertos (sem protocolo ou sem fornecedor identificado) -> escalar: não há o
   que enviar, e perguntar não resolveria.
3. Mais de um candidato (firmes + incertos) -> pedir_informacao (regras 3 e 6).
4. Um único candidato firme que só é compatível porque o valor/data que o pedido cita não está
   registrado no pagamento -> escalar (nada foi confirmado; enviar seria aproximar, regra 5).
5. Um único candidato firme: permissão.
   a. centro de custo do pagamento, ou o padrão do fornecedor se faltar (regra 2);
      sem CC nenhum, ou CC fora do cadastro -> escalar (decisão 1);
   b. CC restrito (folha, CC-RH-02): só RH e Finanças (regra 1);
   c. senão, só a área dona do CC (regra 2).
A ordem alternativa ``permissao_primeiro`` escala já no passo 3 quando **nenhum** dos
candidatos firmes poderia ser enviado ao solicitante. Ela existe para a medição pedida.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from processamento.cadastro import Cadastro

from .busca import Candidato
from .extracao import Extracao

AREAS_FOLHA = {"RH", "Finanças"}
MAX_LISTA = 6

M_NENHUM = "Nenhum comprovante correspondente nos arquivos; escalar para o financeiro."
M_INCERTO = ("Só há registro incerto (sem protocolo ou sem fornecedor identificado); "
             "escalar para o financeiro.")
M_SO_FORN = "Pedido só cita o fornecedor, que tem vários pagamentos; perguntar data ou valor."
M_VARIOS = "Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor."
M_SEM_CC = "Pagamento sem centro de custo e fornecedor sem padrão; escalar para o financeiro."
M_CC_FORA = "Centro de custo {cc} não está no cadastro; escalar para o financeiro."
M_SO_DESCONHECIDO = ("Único candidato só é compatível porque {campos} não está registrado no comprovante; "
                     "escalar para o financeiro.")
M_FOLHA_OK = "Folha: solicitante é de RH ou Finanças, áreas autorizadas."
M_FOLHA_NAO = "Folha: solicitante não é de RH ou Finanças."
M_AREA_NAO = "Solicitante da área {area}; o centro de custo {cc} pertence a {dona}."
M_VIAS = "Há duas vias do mesmo pagamento; vale a mais recente (2ª via)."
M_GRAFIA = ("Pagamento identificado apesar de erro de grafia ou valor aproximado; "
            "solicitante é da área dona do centro de custo.")
M_UNICO = "Pagamento único identificado; solicitante é da área dona do centro de custo."


@dataclass
class Decisao:
    acao: str
    motivo: str
    protocolo: str = ""
    arquivo: str = ""
    pagamento: Candidato | None = None
    cc: str | None = None
    n_firmes: int = 0
    n_incertos: int = 0
    regra: str = ""
    flags: list[str] = field(default_factory=list)


def centro_de_custo(c: Candidato, cad: Cadastro) -> tuple[str | None, bool]:
    """CC do pagamento; se ausente, o padrão do fornecedor. Devolve ``(cc, veio_do_padrao)``."""
    if c.cc:
        return c.cc, False
    f = cad.por_cnpj.get(c.fornecedor_cnpj or "")
    return (f.cc_padrao, True) if f and f.cc_padrao else (None, False)


def permissao(c: Candidato, area: str | None, cad: Cadastro) -> tuple[bool, str, str | None]:
    """``(pode_enviar, motivo_se_nao, cc)`` para um pagamento e a área do solicitante."""
    cc, _ = centro_de_custo(c, cad)
    if cc is None:
        return False, M_SEM_CC, None
    if cc not in cad.centros:
        return False, M_CC_FORA.format(cc=cc), cc
    if cad.restritos.get(cc, "").lower().startswith("sim"):
        return (area in AREAS_FOLHA), M_FOLHA_NAO, cc
    dona = cad.centros[cc]
    return (area == dona), M_AREA_NAO.format(area=area, cc=cc, dona=dona), cc


def lista_protocolos(cands: list[Candidato]) -> str:
    prots = sorted({c.protocolo for c in cands if c.protocolo})
    return " | ".join(prots[:MAX_LISTA] + (["..."] if len(prots) > MAX_LISTA else []))


def decidir(e: Extracao, firmes: list[Candidato], incertos: list[Candidato], area: str | None,
            cad: Cadastro, ordem: str = "ambiguidade_primeiro") -> Decisao:
    nf, ni = len(firmes), len(incertos)
    base = dict(n_firmes=nf, n_incertos=ni)
    if area is None:
        return Decisao("escalar", "Solicitante fora do cadastro; escalar para o financeiro.",
                       regra="solicitante_desconhecido", **base)
    if not e.fornecedores or nf + ni == 0:
        return Decisao("escalar", M_NENHUM, regra="5_sem_comprovante", **base)
    if nf == 0:
        return Decisao("escalar", M_INCERTO, regra="5_so_incertos", **base)
    if nf + ni > 1:
        if ordem == "permissao_primeiro" and not any(permissao(c, area, cad)[0] for c in firmes):
            return Decisao("escalar", permissao(firmes[0], area, cad)[1],
                           regra="2_nenhum_candidato_permitido", **base)
        so_fornecedor = e.valor_tipo is None and e.data_tipo is None
        return Decisao("pedir_informacao", M_SO_FORN if so_fornecedor else M_VARIOS,
                       protocolo="" if so_fornecedor else lista_protocolos(firmes + incertos),
                       regra="3_6_ambiguo", **base)
    p = firmes[0]
    ditos = [c for c, t in (("valor", e.valor_tipo), ("data", e.data_tipo)) if t]
    if ditos and all(c in p.desconhecidos for c in ditos):
        # nada do que o pedido diz foi confirmado por um valor registrado: não envia
        return Decisao("escalar", M_SO_DESCONHECIDO.format(campos=" e ".join(ditos)),
                       protocolo=p.protocolo, arquivo=p.arquivo, pagamento=p,
                       regra="5_so_campo_desconhecido", **base)
    ok, motivo, cc = permissao(p, area, cad)
    comum = dict(protocolo=p.protocolo, arquivo=p.arquivo, pagamento=p, cc=cc, **base)
    flags = [f"desconhecido_{d}" for d in p.desconhecidos]
    if not ok:
        regra = "1_folha" if motivo == M_FOLHA_NAO else ("decisao1_cc" if cc is None or cc not in cad.centros
                                                          else "2_area_nao_dona")
        return Decisao("escalar", motivo, regra=regra, flags=flags, **comum)
    if cad.restritos.get(cc, "").lower().startswith("sim"):
        motivo = M_FOLHA_OK
    elif "vias_1_e_2" in p.flags:
        motivo = M_VIAS
    elif e.fornecedor_tipo.startswith("grafia") or e.valor_tipo == "aproximado":
        motivo = M_GRAFIA
    else:
        motivo = M_UNICO
    return Decisao("enviar", motivo, regra="enviar", flags=flags, **comum)
