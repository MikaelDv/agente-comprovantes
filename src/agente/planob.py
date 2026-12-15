"""Plano B: leitura assistida por LLM para pedidos em redação livre.

Só entra quando a extração determinística deixa algo sem ler (ver ``precisa_llm``). O LLM não
decide nada: aponta trechos do texto (fornecedor, valor, data, forma, folha) e o valor que leu
em cada um. O código confere e decide:

1. **Trecho literal:** todo trecho apontado precisa existir, letra por letra, no texto do
   pedido. Se não existir, é falha.
2. **Falha vira escalar:** erro de rede, recusa, resposta fora do esquema, trecho inexistente
   ou valor que contradiz o próprio trecho -> o pedido é escalado (``Status.falha``).
3. **Conferência do valor lido:** números com dígitos têm de bater com os dígitos do trecho;
   números por extenso são relidos por um leitor de extenso em código. O que não dá para
   conferir fica marcado como não verificado, e um pedido com campo não verificado **não é
   enviado** (regra aplicada no agente).
4. **Fornecedor pelo cadastro:** o trecho do fornecedor é resolvido pelo mesmo resolvedor da
   extração determinística. O LLM nunca escolhe CNPJ.
5. **Determinístico prevalece:** o LLM só preenche campos que a extração não leu.

Configuração por variável de ambiente (ou ``.env`` na raiz, nunca versionado):
- ``LLM_PROVEDOR``: ``anthropic`` | ``simulado``. Vazio = plano B desligado.
- ``LLM_MODELO``: padrão ``claude-opus-5-5``.
- ``LLM_ESFORCO``: ``low`` | ``medium`` | ``high`` (padrão ``low``: extração curta).
- ``LLM_FALLBACKS``: ``default`` (padrão, nos modelos que aceitam) | ``off``.
- ``LLM_PRECO_ENTRADA_MTOK`` / ``LLM_PRECO_SAIDA_MTOK``: preço em US$ por milhão de tokens,
  se o modelo não estiver na tabela.
- Credencial do provedor ``anthropic``: ``ANTHROPIC_API_KEY`` (ou ``ant auth login``).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Protocol

from processamento.normalizacao import normalizar_nome

from .extracao import Extracao, Extrator

# US$ por milhão de tokens (entrada, saída); tabela de preços do provedor em 2026-11
PRECOS_MTOK = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
MODELOS_COM_FALLBACK = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2",
                        "claude-fable-5-1"}

SCHEMA = {
    "type": "object",
    "properties": {
        "fornecedor_trecho": {"type": "string"},
        "folha_trecho": {"type": "string"},
        "valor_trecho": {"type": "string"},
        "valor": {"type": "number"},
        "valor_aproximado": {"type": "boolean"},
        "data_trecho": {"type": "string"},
        "data_inicio": {"type": "string"},
        "data_fim": {"type": "string"},
        "forma_trecho": {"type": "string"},
        "forma": {"type": "string", "enum": ["", "PIX", "TED", "BOLETO"]},
    },
    "required": ["fornecedor_trecho", "folha_trecho", "valor_trecho", "valor", "valor_aproximado",
                 "data_trecho", "data_inicio", "data_fim", "forma_trecho", "forma"],
    "additionalProperties": False,
}

SISTEMA = """Você lê pedidos de comprovante de pagamento escritos por funcionários de uma empresa.
Sua tarefa é só localizar no texto os trechos que dizem qual pagamento a pessoa quer. Não decida
se o comprovante pode ser enviado.

Para cada campo, copie o trecho exatamente como está no texto (mesmas letras, acentos e
pontuação) e informe o valor lido. Se o campo não aparece, devolva trecho vazio.

- fornecedor_trecho: o nome da empresa que recebeu o pagamento, só o nome.
- folha_trecho: trecho que indica pagamento de folha/salários dos funcionários, se houver.
- valor_trecho e valor: o valor pago, em reais (número, ponto como separador decimal; 0 se não
  houver). valor_aproximado = true se a pessoa disse um valor aproximado ("uns", "cerca de",
  "por volta de").
- data_trecho, data_inicio e data_fim: quando foi pago, em AAAA-MM-DD. Dia exato: início = fim.
  Só o mês: primeiro e último dia do mês. Ano não dito: 2026. Datas relativas ("ontem") contam
  a partir da data de recebimento do pedido, informada abaixo do texto.
- forma_trecho e forma: PIX, TED (transferência) ou BOLETO (código de barras), se dita.

Responda só com o JSON do esquema."""


class FalhaLLM(Exception):
    pass


@dataclass
class RespostaLLM:
    texto: str
    tokens_entrada: int
    tokens_saida: int


class ClienteLLM(Protocol):
    modelo: str

    def chamar(self, sistema: str, usuario: str) -> RespostaLLM: ...


# ------------------------------------------------------------------ configuração
def carregar_env(caminho: str | Path = ".env") -> None:
    """Lê KEY=VALOR de um ``.env`` sem sobrescrever o ambiente. Nunca imprime valores."""
    p = Path(caminho)
    if not p.is_file():
        return
    for linha in p.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Config:
    provedor: str = ""
    modelo: str = "claude-opus-5-5"
    esforco: str = "low"
    fallbacks: bool = True
    preco_entrada: float | None = None
    preco_saida: float | None = None

    @classmethod
    def do_ambiente(cls) -> "Config":
        g = os.environ.get
        pe, ps = g("LLM_PRECO_ENTRADA_MTOK"), g("LLM_PRECO_SAIDA_MTOK")
        return cls(provedor=(g("LLM_PROVEDOR") or "").strip().lower(),
                   modelo=g("LLM_MODELO") or cls.modelo, esforco=g("LLM_ESFORCO") or cls.esforco,
                   fallbacks=(g("LLM_FALLBACKS") or "default").lower() != "off",
                   preco_entrada=float(pe) if pe else None, preco_saida=float(ps) if ps else None)

    def precos(self) -> tuple[float, float] | None:
        if self.preco_entrada is not None and self.preco_saida is not None:
            return self.preco_entrada, self.preco_saida
        return PRECOS_MTOK.get(self.modelo)


# ------------------------------------------------------------------ clientes
class ClienteSimulado:
    """Cliente de teste: devolve respostas prontas (dict) ou calculadas por uma função."""

    def __init__(self, resposta: dict | Callable[[str], dict] | None = None, falhar: str | None = None,
                 modelo: str = "simulado", tokens: tuple[int, int] = (600, 150)):
        self.resposta, self.falhar, self.modelo, self.tokens = resposta, falhar, modelo, tokens
        self.chamadas: list[str] = []

    def chamar(self, sistema: str, usuario: str) -> RespostaLLM:
        self.chamadas.append(usuario)
        if self.falhar == "excecao":
            raise FalhaLLM("simulada")
        if self.falhar == "json_invalido":
            return RespostaLLM("{nao e json", *self.tokens)
        r = self.resposta(usuario) if callable(self.resposta) else (self.resposta or {})
        base = {k: "" for k in SCHEMA["required"]} | {"valor": 0, "valor_aproximado": False}
        return RespostaLLM(json.dumps(base | r, ensure_ascii=False), *self.tokens)


class ClienteAnthropic:
    """Claude pela API da Anthropic, com saída estruturada (JSON no esquema ``SCHEMA``)."""

    def __init__(self, cfg: Config):
        try:
            import anthropic
        except ImportError as exc:  # dependência opcional: pip install anthropic
            raise RuntimeError("pacote 'anthropic' não instalado (pip install anthropic)") from exc
        self._anthropic = anthropic
        self._c = anthropic.Anthropic()
        self.modelo, self.cfg = cfg.modelo, cfg

    def chamar(self, sistema: str, usuario: str) -> RespostaLLM:
        a = self._anthropic
        kw = dict(model=self.modelo, max_tokens=4096, system=sistema,
                  messages=[{"role": "user", "content": usuario}],
                  output_config={"effort": self.cfg.esforco,
                                 "format": {"type": "json_schema", "schema": SCHEMA}})
        try:
            if self.cfg.fallbacks and self.modelo in MODELOS_COM_FALLBACK:
                r = self._c.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                 fallbacks="default", **kw)
            else:
                r = self._c.messages.create(**kw)
        except a.RateLimitError as exc:
            raise FalhaLLM("limite_de_taxa") from exc
        except a.APIStatusError as exc:
            raise FalhaLLM(f"http_{exc.status_code}") from exc
        except a.APIConnectionError as exc:
            raise FalhaLLM("conexao") from exc
        if r.stop_reason in ("refusal", "max_tokens"):
            raise FalhaLLM(f"parada_{r.stop_reason}")
        texto = next((b.text for b in r.content if b.type == "text"), None)
        if texto is None:
            raise FalhaLLM("sem_texto")
        return RespostaLLM(texto, r.usage.input_tokens, r.usage.output_tokens)


def criar_cliente(cfg: Config) -> ClienteLLM | None:
    if not cfg.provedor:
        return None
    if cfg.provedor == "anthropic":
        return ClienteAnthropic(cfg)
    if cfg.provedor == "simulado":
        return ClienteSimulado(modelo="simulado")
    raise ValueError(f"LLM_PROVEDOR desconhecido: {cfg.provedor!r} (use anthropic ou simulado)")


# ------------------------------------------------------------------ leitor de extenso
_NUM = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5,
        "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
        "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17,
        "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30, "quarenta": 40,
        "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100,
        "cento": 100, "duzentos": 200, "trezentos": 300, "quatrocentos": 400, "quinhentos": 500,
        "seiscentos": 600, "setecentos": 700, "oitocentos": 800, "novecentos": 900,
        "primeiro": 1}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def _inteiro_extenso(toks: list[str]) -> int | None:
    total, atual, viu = 0, 0, False
    for t in toks:
        if t == "e":
            continue
        if t in _NUM:
            atual += _NUM[t]
            viu = True
        elif t == "mil":
            total += (atual or 1) * 1000
            atual, viu = 0, True
        elif t in ("milhao", "milhoes"):
            total += (atual or 1) * 1_000_000
            atual, viu = 0, True
        else:
            return None
    return total + atual if viu else None


def ler_valor_extenso(trecho: str) -> float | None:
    """'doze mil e quatro reais e quarenta e um centavos' -> 12004.41. None se não conseguir."""
    t = re.sub(r"[^a-z ]", " ", _sem_acento(trecho))
    t = re.sub(r"\b(uns|umas|cerca|de|por|volta|aproximadamente|no|valor|r)\b", " ", t)
    toks = t.split()
    if not toks:
        return None
    if "centavos" in toks or "centavo" in toks:
        fim = next(i for i, x in enumerate(toks) if x.startswith("centavo"))
        corte = next((i for i, x in enumerate(toks[:fim]) if x in ("reais", "real")), None)
        reais = _inteiro_extenso(toks[:corte]) if corte is not None else 0
        cent = _inteiro_extenso([x for x in toks[(corte + 1 if corte is not None else 0):fim]])
        if reais is None or cent is None or cent >= 100:
            return None
        return reais + cent / 100
    toks = [x for x in toks if x not in ("reais", "real")]
    v = _inteiro_extenso(toks)
    return float(v) if v is not None else None


# ------------------------------------------------------------------ gatilho
RE_EXTENSO = re.compile(
    r"\b(dois|duas|tr[eê]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|[cq]u?atorze|quinze|"
    r"dezesseis|dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|sessenta|setenta|"
    r"oitenta|noventa|cem|cento|duzentos|trezentos|quatrocentos|quinhentos|seiscentos|setecentos|"
    r"oitocentos|novecentos|mil|milh[aã]o|milh[oõ]es|reais|real|centavos?|primeiro)\b", re.I)


def precisa_llm(texto: str, e: Extracao) -> list[str]:
    """Motivos para chamar o LLM; lista vazia = a extração determinística basta."""
    m = []
    if e.fornecedor_tipo == "ausente":
        m.append("fornecedor_ausente")
    if "residuo_nao_explicado" in e.flags:
        m.append("residuo_nao_explicado")
    if RE_EXTENSO.search(e.residuo or ""):
        m.append("numero_por_extenso")
    if re.search(r"transfer[eê]ncia|c[oó]digo de barras", texto or "", re.I) and not e.forma:
        m.append("pista_forma_nao_lida")
    if re.search(r"sal[aá]rio|funcion[aá]rio|remunera|holerite", texto or "", re.I) and not e.folha:
        m.append("pista_folha_nao_lida")
    return m


# ------------------------------------------------------------------ conferência e fusão
FORMA_PALAVRAS = {"PIX": r"pix", "TED": r"\bted\b|transfer", "BOLETO": r"boleto|c[oó]digo de barras"}
RE_FOLHA_PALAVRAS = re.compile(r"folha|sal[aá]rio|funcion[aá]rio|remunera|holerite", re.I)
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]


@dataclass
class Status:
    situacao: str                 # nao_precisou | ok | falha
    motivo: str = ""
    gatilhos: list[str] = field(default_factory=list)
    nao_verificados: list[str] = field(default_factory=list)
    tokens_entrada: int = 0
    tokens_saida: int = 0


def _digitos_batem(trecho: str, valor: float) -> bool:
    dt_ = re.sub(r"\D", "", trecho).rstrip("0")
    dv = f"{valor:.2f}".replace(".", "").rstrip("0")
    return bool(dt_) and dt_ == dv


def _faixa_aprox(v: float) -> tuple[float, float]:
    """Meia unidade da última casa diferente de zero (8200 -> 8150 a 8250), como na extração."""
    inteiro = int(round(v))
    casa = 1
    while inteiro and inteiro % (casa * 10) == 0:
        casa *= 10
    return round(v - casa / 2, 2), round(v + casa / 2, 2)


def _conferir_data(trecho: str, ini: dt.date, fim: dt.date, recebido: dt.datetime | None) -> str:
    """'ok', 'nao_verificada' ou 'contradiz'."""
    t = _sem_acento(trecho)
    if "ontem" in t:
        if recebido is None:
            return "nao_verificada"
        d = recebido.date() - dt.timedelta(days=1)
        return "ok" if ini == fim == d else "contradiz"
    nums = [int(x) for x in re.findall(r"\d+", t)]
    mes_nome = next((i + 1 for i, m in enumerate(MESES) if re.search(rf"\b{m}\b", t)), None)
    if mes_nome and mes_nome != ini.month:
        return "contradiz"
    if ini == fim:  # dia exato
        if nums:
            return "ok" if ini.day in nums and (mes_nome or ini.month in nums) else "contradiz"
        if mes_nome:
            antes = t.split(MESES[mes_nome - 1])[0]
            dia = _inteiro_extenso([x for x in re.sub(r"[^a-z ]", " ", antes).split()
                                    if x in _NUM or x == "e"][-4:] or ["x"])
            if dia is None:
                return "nao_verificada"
            return "ok" if dia == ini.day else "contradiz"
        return "nao_verificada"
    # faixa: aceita mês inteiro dito por nome ou número
    if mes_nome or (nums and ini.month in nums):
        return "ok"
    return "nao_verificada"


class PlanoB:
    def __init__(self, cliente: ClienteLLM, extrator: Extrator):
        self.cliente, self.extrator = cliente, extrator
        self.chamadas = 0
        self.tokens_entrada = 0
        self.tokens_saida = 0

    @staticmethod
    def _usuario(texto: str, recebido: dt.datetime | None) -> str:
        quando = recebido.date().isoformat() if recebido else "desconhecida"
        return f"<pedido>\n{texto}\n</pedido>\nData de recebimento do pedido: {quando}"

    def _resolver_fornecedor(self, trecho: str) -> tuple[str, list[str]]:
        tn = normalizar_nome(trecho) or ""
        for cand in (tn, tn.replace(" E ", " & ")):
            achado = self.extrator._por_nome_no_texto(cand)
            if achado:
                return achado[0], achado[1]
            tipo, cnpjs = self.extrator._resolver_trecho(cand)
            if cnpjs:
                return tipo, cnpjs
        return "fora_cadastro", []

    def completar(self, texto: str, recebido: dt.datetime | None, e: Extracao) -> tuple[Extracao, Status]:
        gatilhos = precisa_llm(texto, e)
        if not gatilhos:
            return e, Status("nao_precisou")
        st = Status("ok", gatilhos=gatilhos)
        try:
            r = self.cliente.chamar(SISTEMA, self._usuario(texto, recebido))
        except FalhaLLM as exc:
            st.situacao, st.motivo = "falha", f"chamada: {exc}"
            return e, st
        self.chamadas += 1
        self.tokens_entrada += r.tokens_entrada
        self.tokens_saida += r.tokens_saida
        st.tokens_entrada, st.tokens_saida = r.tokens_entrada, r.tokens_saida
        try:
            d = json.loads(r.texto)
            if set(SCHEMA["required"]) - set(d):
                raise ValueError("campos faltando")
        except (ValueError, TypeError) as exc:
            st.situacao, st.motivo = "falha", f"json: {exc}"
            return e, st
        for k in ("fornecedor_trecho", "folha_trecho", "valor_trecho", "data_trecho", "forma_trecho"):
            tr = d.get(k) or ""
            if tr and tr not in texto:
                st.situacao, st.motivo = "falha", f"trecho inexistente no texto: {k}"
                return e, st
        n = replace(e, fornecedores=list(e.fornecedores), flags=list(e.flags), origem="regras+llm")

        # fornecedor / folha
        if d["folha_trecho"] and not n.folha:
            if RE_FOLHA_PALAVRAS.search(d["folha_trecho"]):
                n.folha = True
            else:
                st.nao_verificados.append("folha")
        if n.fornecedor_tipo in ("ausente", "fora_cadastro") and d["fornecedor_trecho"] \
                and not (n.folha and RE_FOLHA_PALAVRAS.search(d["fornecedor_trecho"])):
            tipo, cnpjs = self._resolver_fornecedor(d["fornecedor_trecho"])
            if cnpjs or n.fornecedor_tipo == "ausente":
                n.fornecedor_tipo, n.fornecedores = f"llm_{tipo}", cnpjs
                n.fornecedor_mencao = d["fornecedor_trecho"]
        if n.folha and n.fornecedor_tipo in ("ausente", "llm_fora_cadastro") and self.extrator.folha:
            n.fornecedor_tipo, n.fornecedores = "folha", [self.extrator.folha.cnpj]

        # valor
        if n.valor_tipo is None and d["valor_trecho"]:
            v = float(d["valor"] or 0)
            tr = d["valor_trecho"]
            if v <= 0:
                st.situacao, st.motivo = "falha", "valor apontado sem número"
                return e, st
            if re.search(r"\d", tr):
                if not _digitos_batem(tr, v):
                    st.situacao, st.motivo = "falha", "valor contradiz o trecho"
                    return e, st
            else:
                lido = ler_valor_extenso(tr)
                if lido is None:
                    st.nao_verificados.append("valor")
                elif abs(lido - v) > 0.005:
                    st.situacao, st.motivo = "falha", "valor contradiz o trecho"
                    return e, st
            if d["valor_aproximado"]:
                n.valor_tipo, (n.valor_min, n.valor_max) = "aproximado", _faixa_aprox(v)
            else:
                n.valor_tipo, n.valor_min, n.valor_max = "exato", round(v, 2), round(v, 2)
            n.flags.append("valor_llm")

        # data
        if n.data_tipo is None and d["data_trecho"]:
            try:
                ini = dt.date.fromisoformat(d["data_inicio"])
                fim = dt.date.fromisoformat(d["data_fim"])
            except ValueError:
                st.situacao, st.motivo = "falha", "data fora do formato"
                return e, st
            if fim < ini or (fim - ini).days > 31 or ini.year != 2026:
                st.situacao, st.motivo = "falha", "data implausível"
                return e, st
            c = _conferir_data(d["data_trecho"], ini, fim, recebido)
            if c == "contradiz":
                st.situacao, st.motivo = "falha", "data contradiz o trecho"
                return e, st
            if c == "nao_verificada":
                st.nao_verificados.append("data")
            n.data_tipo = "dia" if ini == fim else "mes"
            n.data_min, n.data_max = ini, fim
            n.flags.append("data_llm")

        # forma
        if n.forma is None and d["forma"] and d["forma_trecho"]:
            if re.search(FORMA_PALAVRAS[d["forma"]], d["forma_trecho"], re.I):
                n.forma = d["forma"]
                n.flags.append("forma_llm")
            else:
                st.nao_verificados.append("forma")

        n.flags += [f"llm_nao_verificado_{x}" for x in st.nao_verificados]
        return n, st

    def custo_usd(self, precos: tuple[float, float] | None) -> float | None:
        if precos is None:
            return None
        return (self.tokens_entrada * precos[0] + self.tokens_saida * precos[1]) / 1e6
