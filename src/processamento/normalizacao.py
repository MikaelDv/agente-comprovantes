"""Normalização de campos dos comprovantes.

Cada função recebe o valor cru (str, número, datetime ou None) e devolve ``(valor, flags)``:
o valor canônico ou ``None`` quando não é possível confiar nele, e a lista de defeitos
encontrados. Nenhuma função "adivinha": o que não for interpretável sem ambiguidade vira
``None`` e é sinalizado, para que as etapas seguintes tratem como desconhecido.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

ANO_ESPERADO = 2026
MESES_ABREV = {m: i + 1 for i, m in enumerate("jan fev mar abr mai jun jul ago set out nov dez".split())}
_EXCEL_EPOCA = dt.date(1899, 12, 30)


def _vazio(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


# ------------------------------------------------------------------ texto
def sem_acento(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


def normalizar_nome(s: str | None) -> str | None:
    """Chave de comparação de nomes: maiúsculas, sem acento, espaços colapsados."""
    if _vazio(s) or not isinstance(s, str):
        return None
    return re.sub(r"\s+", " ", sem_acento(s).upper()).strip()


def limpar_favorecido(v) -> tuple[str | None, list[str]]:
    if _vazio(v):
        return None, ["favorecido_ausente"]
    if not isinstance(v, str):
        return None, ["favorecido_tipo_invalido"]
    limpo = re.sub(r"\s+", " ", v).strip()
    return limpo, (["favorecido_espacos"] if limpo != v else [])


# ------------------------------------------------------------------ protocolo
_RE_PROT = re.compile(r"PAG[-_ ]?(\d{4})[-_ ]?(\d{6})", re.I)


def normalizar_protocolo(v) -> tuple[str | None, list[str]]:
    if _vazio(v):
        return None, ["protocolo_ausente"]
    if not isinstance(v, str):
        return None, ["protocolo_invalido"]
    s = v.strip()
    m = _RE_PROT.fullmatch(s)
    if not m:
        return None, ["protocolo_invalido"]
    flags = [] if "-" in s else ["protocolo_sem_hifen"]
    return f"PAG-{m.group(1)}-{m.group(2)}", flags


# ------------------------------------------------------------------ data
_PADROES_DATA = [
    (re.compile(r"(\d{4})-(\d{2})-(\d{2})"), lambda g: (g[0], g[1], g[2])),
    (re.compile(r"(\d{2})/(\d{2})/(\d{4})"), lambda g: (g[2], g[1], g[0])),
    (re.compile(r"(\d{2})/(\d{2})/(\d{2})"), lambda g: ("20" + g[2], g[1], g[0])),
    (re.compile(r"(\d{2})-([a-zA-Z]{3})-(\d{4})"), lambda g: (g[2], g[1], g[0])),
    (re.compile(r"(\d{4})(\d{2})(\d{2})"), lambda g: (g[0], g[1], g[2])),
]


def _montar_data(ano, mes, dia) -> tuple[dt.date | None, list[str]]:
    try:
        mes_n = MESES_ABREV.get(mes.lower()) if isinstance(mes, str) and mes.isalpha() else int(mes)
        if mes_n is None:
            return None, ["data_impossivel"]
        d = dt.date(int(ano), mes_n, int(dia))
    except ValueError:
        return None, ["data_impossivel"]
    if d.year != ANO_ESPERADO:
        # decisão aprovada (sessão 2): ano trocado = data desconhecida, sinalizada
        return None, ["data_ano_suspeito"]
    return d, []


def normalizar_data(v) -> tuple[dt.date | None, list[str]]:
    """Aceita os 8 formatos medidos. Barra é sempre DD/MM (nenhum registro é compatível só com MM/DD)."""
    if _vazio(v):
        return None, ["data_ausente"]
    if isinstance(v, dt.datetime):
        return _montar_data(v.year, v.month, v.day)
    if isinstance(v, dt.date):
        return _montar_data(v.year, v.month, v.day)
    if isinstance(v, bool):
        return None, ["data_formato_desconhecido"]
    if isinstance(v, (int, float)):
        if float(v) != int(v) or not 30000 <= int(v) <= 60000:
            return None, ["data_formato_desconhecido"]
        d = _EXCEL_EPOCA + dt.timedelta(days=int(v))
        return _montar_data(d.year, d.month, d.day)
    if not isinstance(v, str):
        return None, ["data_formato_desconhecido"]
    s = v.strip()
    for rx, ordem in _PADROES_DATA:
        m = rx.fullmatch(s)
        if m:
            return _montar_data(*ordem(m.groups()))
    return None, ["data_formato_desconhecido"]


# ------------------------------------------------------------------ valor
_RE_BR_MILHAR = re.compile(r"-?\d{1,3}(?:\.\d{3})+,\d{2}")
_RE_BR_SIMPLES = re.compile(r"-?\d+,\d{2}")
_RE_PONTO = re.compile(r"-?\d+\.\d{2}")
_RE_CENTAVOS = re.compile(r"-?\d{12,13}")
LIMITE_VALOR_ALTO = 200_000.0


def _flags_valor(x: float) -> list[str]:
    flags = []
    if x < 0:
        flags.append("valor_negativo")
    elif x == 0:
        flags.append("valor_zero")
    if x >= LIMITE_VALOR_ALTO and x == round(x):
        flags.append("valor_alto_redondo")
    return flags


def normalizar_valor(v, centavos: bool = False) -> tuple[float | None, list[str]]:
    """Valores suspeitos (negativo, zero, alto e redondo) são mantidos e sinalizados."""
    if _vazio(v):
        return None, ["valor_ausente"]
    if isinstance(v, bool):
        return None, ["valor_formato_desconhecido"]
    if isinstance(v, (int, float)):
        x = round(float(v), 2)
        return x, _flags_valor(x)
    if not isinstance(v, str):
        return None, ["valor_formato_desconhecido"]
    s = v.strip()
    if centavos:
        if not _RE_CENTAVOS.fullmatch(s):
            return None, ["valor_formato_desconhecido"]
        x = int(s) / 100
        return x, _flags_valor(x)
    s = re.sub(r"^R\$\s*", "", s)
    if _RE_BR_MILHAR.fullmatch(s) or _RE_BR_SIMPLES.fullmatch(s):
        x = float(s.replace(".", "").replace(",", "."))
    elif _RE_PONTO.fullmatch(s):
        x = float(s)
    else:
        return None, ["valor_formato_desconhecido"]
    return x, _flags_valor(x)


# ------------------------------------------------------------------ CNPJ
def normalizar_cnpj(v) -> tuple[str | None, str | None, list[str]]:
    """Devolve ``(cnpj_14_digitos, cnpj_parcial, flags)``.

    ``cnpj_parcial`` só é preenchido quando faltam dígitos no fim; completar exige
    confirmação pelo nome do fornecedor (feita na consolidação, com o cadastro).
    """
    if _vazio(v):
        return None, None, ["cnpj_ausente"]
    if not isinstance(v, str):
        return None, None, ["cnpj_invalido"]
    flags = []
    s = v.strip()
    if re.search(r"[Oo]", s):
        flags.append("cnpj_letra_o")
        s = re.sub(r"[Oo]", "0", s)
    if re.search(r"\s", s):
        flags.append("cnpj_espaco")
    d = re.sub(r"[\s./-]", "", s)
    if not d.isdigit():
        return None, None, flags + ["cnpj_invalido"]
    if len(d) == 14:
        return d, None, flags
    if len(d) == 13:
        return None, d, flags + ["cnpj_incompleto"]
    return None, None, flags + ["cnpj_invalido"]


# ------------------------------------------------------------------ centro de custo
_RE_CC = re.compile(r"(?:CC)?([A-Z]{2,3})(\d{2})")


def normalizar_cc(v) -> tuple[str | None, list[str]]:
    """Código no padrão ``CC-XXX-NN``. Se está no cadastro é verificado na consolidação."""
    if _vazio(v):
        return None, ["cc_ausente"]
    if not isinstance(v, str):
        return None, ["cc_invalido"]
    s = v.strip()
    m = _RE_CC.fullmatch(re.sub(r"[^A-Z0-9]", "", s.upper()))
    if not m:
        return None, ["cc_truncado"]
    cc = f"CC-{m.group(1)}-{m.group(2)}"
    return cc, ([] if s == cc else ["cc_fora_do_padrao"])


# ------------------------------------------------------------------ forma, via, conta
def normalizar_forma(v) -> tuple[str | None, list[str]]:
    if _vazio(v) or not isinstance(v, str):
        return None, ["forma_ausente"]
    s = sem_acento(v).lower()
    if "pix" in s:
        return "PIX", []
    if "ted" in s:
        return "TED", []
    if "bol" in s:
        return "BOLETO", []
    return None, ["forma_desconhecida"]


def normalizar_via(v) -> tuple[int, list[str]]:
    """Via ausente vale 1 (original), com sinalização."""
    if _vazio(v):
        return 1, ["via_ausente"]
    s = str(v).strip()
    if isinstance(v, float) and v not in (1.0, 2.0):
        return 1, ["via_invalida"]
    if s in ("2", "2.0") or s.startswith("2ª") or s.startswith("2a"):
        return 2, []
    if s in ("1", "1.0") or s.startswith("1ª") or s.startswith("1a"):
        return 1, []
    return 1, ["via_invalida"]


_RE_CONTA = re.compile(r"\d{3}/\d{4}/\d{4,6}-\d")
_RE_BOLETO = re.compile(r"BOL:\d{44,48}")


def normalizar_conta(v) -> tuple[str | None, list[str]]:
    """Conta ``banco/agência/conta-dv`` ou ``BOL:<código de barras>``. Nunca exibir crua."""
    if _vazio(v):
        return None, ["conta_ausente"]
    if not isinstance(v, str):
        return None, ["conta_invalida"]
    s = v.strip()
    if _RE_CONTA.fullmatch(s) or _RE_BOLETO.fullmatch(s):
        return s, []
    return None, ["conta_invalida"]
