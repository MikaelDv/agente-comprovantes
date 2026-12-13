"""Extração determinística do conteúdo de um pedido: fornecedor, valor, data, forma, folha.

Não decide nada: só lê o texto e devolve o que foi pedido, com o grau de certeza de cada
campo. A decisão (enviar, pedir informação, escalar) fica nas regras.

Ordem de leitura do texto:
1. protocolo, datas numéricas, valores exatos e aproximados ("uns R$ 2,7 mil"), datas por
   extenso ("16 de junho", "de abril"), data relativa ("ontem"), forma (pix/ted/boleto) e
   folha. Cada trecho reconhecido é trocado por um marcador, para não ser lido duas vezes.
2. fornecedor, nesta ordem e parando no primeiro que achar:
   a. razão social completa do cadastro no texto (a mais longa primeiro);
   b. razão social sem o sufixo societário (pode apontar para mais de um fornecedor);
   c. trecho que vem depois de "da", "do", "para a", "pra", "fornecedor" etc., resolvido como
      parte distinta de **um único** nome do cadastro ("NuvemBR"), como nome com erro de
      grafia (distância de edição pequena e sem empate) ou, se nada bater, como fornecedor
      citado que **não está no cadastro**.
O que sobra do texto (``residuo``) é guardado para medir cobertura: se ainda há número ou nome
próprio sem explicação, o pedido não foi lido por completo.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass, field

from processamento.cadastro import Cadastro
from processamento.normalizacao import normalizar_nome

MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
ANO_PADRAO = 2026
SUFIXOS = (" LTDA", " S.A.", " S/A", " ME", " EPP", " EIRELI")
# palavras que não identificam fornecedor sozinhas (setor, ligação)
GENERICAS = {"DE", "DA", "DO", "DOS", "DAS", "E", "&", "LTDA", "S.A.", "ME", "EPP", "SERVICOS",
             "CONSULTORIA", "COMERCIO", "SOLUCOES", "TECNOLOGIA", "SISTEMAS", "ENGENHARIA",
             "LOGISTICA", "MATERIAIS", "GRAFICA", "TELECOM", "PRODUCOES", "COMUNICACAO",
             "REPRESENTACOES", "TREINAMENTOS", "MANUTENCAO", "ASSESSORIA", "CONSTRUCOES",
             "SUPRIMENTOS", "PLANOS", "CORRETORA", "SUL", "NORTE", "BRASIL"}


@dataclass
class Extracao:
    fornecedor_tipo: str = "ausente"   # exato | sem_sufixo | parte_do_nome | grafia_aproximada |
    #                                    fora_cadastro | folha | ausente
    fornecedor_mencao: str | None = None
    fornecedores: list[str] = field(default_factory=list)   # CNPJs candidatos do cadastro
    folha: bool = False
    valor_tipo: str | None = None      # exato | aproximado
    valor_min: float | None = None
    valor_max: float | None = None
    data_tipo: str | None = None       # dia | mes | relativa
    data_min: dt.date | None = None
    data_max: dt.date | None = None
    forma: str | None = None           # PIX | TED | BOLETO
    protocolo: str | None = None
    residuo: str = ""
    flags: list[str] = field(default_factory=list)
    origem: str = "regras"

    @property
    def completa(self) -> bool:
        """Nada no texto ficou sem explicação (sem número solto e sem nome próprio solto)."""
        return "residuo_nao_explicado" not in self.flags


# ------------------------------------------------------------------ padrões
_MES = r"(?:janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)"
RE_PROTOCOLO = re.compile(r"\bPAG[-_ ]?(\d{4})[-_ ]?(\d{6})\b", re.I)
RE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
RE_DMA = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
RE_MA = re.compile(r"\b(\d{1,2})/(\d{4})\b")
RE_VALOR = re.compile(r"(?:R\$\s*)?(?<![\d.,])(\d{1,3}(?:\.\d{3})*|\d+),(\d{2})(?![\d,])")
RE_APROX = re.compile(r"(?:R\$\s*)?(?<![\d.,])(\d+)(?:,(\d+))?\s*mil\b", re.I)
RE_DM = re.compile(r"\b(\d{1,2})/(\d{1,2})\b")
RE_D_DE_MES = re.compile(r"\b(\d{1,2})º?\s+de\s+(" + _MES + r")\b", re.I)
RE_MES = re.compile(r"\b(" + _MES + r")\b", re.I)
RE_ONTEM = re.compile(r"\bontem\b", re.I)
RE_FORMA = re.compile(r"\b(pix|ted|boleto)\b", re.I)
RE_FOLHA = re.compile(r"\bfolha\b", re.I)
# trecho com o nome do fornecedor: depois de uma preposição/âncora, até a pontuação ou um marcador
RE_ANCORA = re.compile(
    r"(?:\bpra\b|\bpara\s+(?:a|o)\b|\bpara\b|\bda\b|\bdo\b|\bfornecedor\b)\s+"
    r"(?P<n>[A-ZÀ-Ý][^?,()⟦]*?)\s*(?=\?|,|\(|(?<![A-Z]\.[A-Z])\.(?:\s|$)|$|⟦|\s+(?:referente|paga|pago|que|de\s+⟦|do\s+⟦|em\s+⟦|no\s+valor))")
PALAVRAS_MOLDE = re.compile(
    r"\b(oi|ol[aá]|bom|boa|dia|tarde|noite|time|pessoal|tudo|bem|podem|pode|poderiam|me|enviar|"
    r"mandar|consegue|conseguem|preciso|precisamos|do|da|de|dos|das|o|a|os|as|comprovante|"
    r"pagamento|pagamentos|daquele|desse|deste|pra|para|que|saiu|feito|em|foi|valor|no|na|"
    r"referente|qual|é|e|urgente|presta[cç][aã]o|contas|fornecedor|cerca|uns|umas|paga|pago|"
    r"por|favor|obrigad[oa]|folha|um|uma|ao|à|com)\b", re.I)


def _data(a: int, m: int, d: int, flags: list[str]) -> dt.date | None:
    try:
        return dt.date(a, m, d)
    except ValueError:
        flags.append("data_impossivel_no_pedido")
        return None


def _mes(a: int, m: int) -> tuple[dt.date, dt.date]:
    return dt.date(a, m, 1), dt.date(a, m, calendar.monthrange(a, m)[1])


def _num(inteiro: str, frac: str | None) -> float:
    return float(inteiro.replace(".", "") + "." + (frac or "0"))


def distancia(a: str, b: str, limite: int = 3) -> int:
    """Distância de edição com transposição (Damerau restrita); para cedo acima do limite."""
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    ant2, ant = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(ant[j] + 1, cur[j - 1] + 1, ant[j - 1] + (ca != cb))
            if ant2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], ant2[j - 2] + 1)
        if min(cur) > limite:
            return limite + 1
        ant2, ant = ant, cur
    return ant[-1]


def _tirar_nome(t: str, nome_norm: str) -> str:
    """Troca no texto original a sequência de palavras cujo normalizado é ``nome_norm``."""
    alvo = nome_norm.split()
    pal = list(re.finditer(r"\S+", t))
    norm = [normalizar_nome(p.group()) or "" for p in pal]
    for i in range(len(pal) - len(alvo) + 1):
        janela = norm[i:i + len(alvo)]
        ultimo = janela[-1] if janela else ""
        if janela[:-1] == alvo[:-1] and ultimo.startswith(alvo[-1]):
            fim = pal[i + len(alvo) - 1].start() + len(pal[i + len(alvo) - 1].group()) \
                - (len(ultimo) - len(alvo[-1]))
            return t[: pal[i].start()] + " ⟦FORN⟧ " + t[fim:]
    return t


def sem_sufixo(nome_norm: str) -> str:
    for s in SUFIXOS:
        if nome_norm.endswith(s):
            return nome_norm[: -len(s)]
    return nome_norm


class Extrator:
    """Guarda os índices do cadastro; ``extrair`` é puro dado o texto e a data do pedido."""

    def __init__(self, cad: Cadastro):
        self.cad = cad
        forn = [f for f in cad.fornecedores if not f.nome_norm.startswith("FOLHA DE PAGAMENTO")]
        self.folha = next((f for f in cad.fornecedores if f.nome_norm.startswith("FOLHA DE PAGAMENTO")), None)
        self.nomes = sorted(((f.nome_norm, f.cnpj) for f in forn), key=lambda x: -len(x[0]))
        self.bases: dict[str, list[str]] = {}
        for n, c in self.nomes:
            self.bases.setdefault(sem_sufixo(n), []).append(c)
        self.bases_ordenadas = sorted(self.bases, key=len, reverse=True)
        self.tokens = {c: n.split() for n, c in self.nomes}
        self._cache: dict[str, tuple[str, list[str]]] = {}

    # -------------------------------------------------------------- campos simples
    def _ler_campos(self, texto: str, recebido: dt.datetime | None, e: Extracao) -> str:
        t = texto

        def troca(rx, fn, marca):
            nonlocal t
            t = rx.sub(lambda m: (fn(m), f" ⟦{marca}⟧ ")[1], t)

        def prot(m):
            p = f"PAG-{m.group(1)}-{m.group(2)}"
            if e.protocolo and e.protocolo != p:
                e.flags.append("varios_protocolos")
            e.protocolo = e.protocolo or p

        def dia(d: dt.date | None):
            if d is None:
                return
            if e.data_tipo == "dia" and e.data_min != d:
                e.flags.append("varias_datas")
                return
            e.data_tipo, e.data_min, e.data_max = "dia", d, d

        def mes(a, m):
            if e.data_tipo is None:
                e.data_tipo = "mes"
                e.data_min, e.data_max = _mes(a, m)

        def valor(lo, hi, tipo):
            if e.valor_tipo is not None and (e.valor_min, e.valor_max) != (lo, hi):
                e.flags.append("varios_valores")
                return
            e.valor_tipo, e.valor_min, e.valor_max = tipo, lo, hi

        def aprox(m):
            # "R$ 12,6 mil" = 12.550 a 12.650 (meia unidade da última casa dita)
            frac = m.group(2) or ""
            v = _num(m.group(1), frac or None) * 1000
            meio = 1000 / (10 ** len(frac)) / 2
            valor(round(v - meio, 2), round(v + meio, 2), "aproximado")

        troca(RE_PROTOCOLO, prot, "PROT")
        troca(RE_ISO, lambda m: dia(_data(int(m[1]), int(m[2]), int(m[3]), e.flags)), "DATA")
        troca(RE_DMA, lambda m: dia(_data(int(m[3]), int(m[2]), int(m[1]), e.flags)), "DATA")
        troca(RE_MA, lambda m: mes(int(m[2]), int(m[1])) if 1 <= int(m[1]) <= 12 else
              e.flags.append("data_impossivel_no_pedido"), "MES")
        troca(RE_APROX, aprox, "VALOR~")
        troca(RE_VALOR, lambda m: valor(_num(m[1], m[2]), _num(m[1], m[2]), "exato"), "VALOR")
        troca(RE_DM, lambda m: dia(_data(ANO_PADRAO, int(m[2]), int(m[1]), e.flags)), "DATA")
        troca(RE_D_DE_MES, lambda m: dia(_data(ANO_PADRAO, MESES[normalizar_nome(m[2]).lower()],
                                                int(m[1]), e.flags)), "DATA")
        troca(RE_MES, lambda m: mes(ANO_PADRAO, MESES[normalizar_nome(m[1]).lower()]), "MES")

        def ontem(_m):
            if recebido is None:
                e.flags.append("data_relativa_sem_data_do_pedido")
                return
            d = recebido.date() - dt.timedelta(days=1)
            if e.data_tipo is None:
                e.data_tipo, e.data_min, e.data_max = "relativa", d, d

        troca(RE_ONTEM, ontem, "ONTEM")
        troca(RE_FORMA, lambda m: setattr(e, "forma", m[1].upper()), "FORMA")
        if RE_FOLHA.search(t):
            e.folha = True
        return t

    # -------------------------------------------------------------- fornecedor
    def _por_nome_no_texto(self, t_norm: str) -> tuple[str, list[str], str] | None:
        # substring primeiro (rápido); a fronteira de palavra só é conferida nos que aparecem
        for n, c in self.nomes:
            if n in t_norm and re.search(r"(?<![A-Z0-9])" + re.escape(n) + r"(?![A-Z0-9])", t_norm):
                return "exato", [c], n
        for b in self.bases_ordenadas:
            if b in t_norm and re.search(r"(?<![A-Z0-9])" + re.escape(b) + r"(?![A-Z0-9&])", t_norm):
                return "sem_sufixo", sorted(self.bases[b]), b
        return None

    def _resolver_trecho(self, trecho: str) -> tuple[str, list[str]]:
        tn = normalizar_nome(trecho) or ""
        if tn not in self._cache:
            self._cache[tn] = self._resolver_norm(tn)
        return self._cache[tn]

    def _resolver_norm(self, tn: str) -> tuple[str, list[str]]:
        toks = tn.split()
        # parte distinta de um único nome do cadastro ("NuvemBR", "Café & Copa", "Horizonte")
        if toks and any(len(x) >= 4 and x not in GENERICAS for x in toks):
            achados = [c for c, nt in self.tokens.items()
                       if any(nt[i:i + len(toks)] == toks for i in range(len(nt) - len(toks) + 1))]
            if len(achados) == 1:
                return "parte_do_nome", achados
            if len(achados) > 1:
                return "parte_do_nome_ambigua", sorted(achados)
        # erro de grafia: só para razão social completa (com sufixo societário), porque nomes
        # curtos fora do cadastro ("Tufão Consultoria") ficam a 1-2 letras de nomes reais
        if not any(tn.endswith(x) for x in SUFIXOS):
            return "fora_cadastro", []
        # menor distância, sem empate, contra o nome completo
        limite = 1 if len(tn) < 12 else 2
        melhores: dict[int, set[str]] = {}
        for n, c in self.nomes:
            d = distancia(tn, n, limite)
            if d <= limite:
                melhores.setdefault(d, set()).add(c)
        if melhores:
            dmin = min(melhores)
            if len(melhores[dmin]) == 1:
                return "grafia_aproximada", sorted(melhores[dmin])
            return "grafia_aproximada_ambigua", sorted(melhores[dmin])
        return "fora_cadastro", []

    def extrair(self, texto: str, recebido: dt.datetime | None = None) -> Extracao:
        e = Extracao()
        t = self._ler_campos(texto or "", recebido, e)
        tn = normalizar_nome(t) or ""
        achado = self._por_nome_no_texto(tn)
        if achado:
            e.fornecedor_tipo, e.fornecedores, e.fornecedor_mencao = achado
            t = _tirar_nome(t, achado[2])
        else:
            m = RE_ANCORA.search(t)
            trecho = m.group("n").strip() if m else None
            if trecho and e.folha and RE_FOLHA.match(trecho):
                trecho = None
            if trecho:
                e.fornecedor_mencao = trecho
                e.fornecedor_tipo, e.fornecedores = self._resolver_trecho(trecho)
                t = t[: m.start("n")] + " ⟦FORN⟧ " + t[m.end("n"):]
        if e.folha and e.fornecedor_tipo == "ausente":
            e.fornecedor_tipo = "folha"
            e.fornecedores = [self.folha.cnpj] if self.folha else []
        elif e.folha:
            e.flags.append("folha_e_fornecedor_no_mesmo_pedido")
        # resíduo: tira marcadores e palavras de molde; sobra número ou nome próprio?
        r = re.sub(r"⟦[^⟧]*⟧", " ", t)
        r = PALAVRAS_MOLDE.sub(" ", r)
        r = re.sub(r"[^\wÀ-ÿ&]+", " ", r).strip()
        e.residuo = r
        if re.search(r"\d", r) or re.search(r"(?<!^)\b[A-ZÀ-Ý][a-zà-ÿ]{2,}", r):
            e.flags.append("residuo_nao_explicado")
        return e
