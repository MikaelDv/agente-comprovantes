"""Leitura dos três canais de pedido e identificação do solicitante pelo cadastro.

A área do solicitante vem **sempre do cadastro**, pela chave forte de cada canal (e-mail no
CSV e no e-mail; ``user`` = ``id_slack`` no Slack). A área declarada (CSV) ou assinada
(e-mail) é guardada só para conferência. A extração do conteúdo do texto (fornecedor, valor,
data) é feita depois, no agente.
"""
from __future__ import annotations

import csv
import datetime as dt
import email
import email.policy
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .cadastro import Cadastro
from .deteccao import decodificar

FUSO_BR = dt.timezone(dt.timedelta(hours=-3))


@dataclass
class Pedido:
    id_pedido: str
    canal: str                       # csv | slack | email
    texto: str                       # só o pedido (no e-mail, sem saudação e assinatura)
    recebido_em: dt.datetime | None
    chave_solicitante: str | None    # e-mail ou id do Slack
    nome_informado: str | None
    area_informada: str | None       # declarada (CSV) ou assinatura (e-mail)
    solicitante: str | None = None   # nome no cadastro
    area: str | None = None          # área no cadastro (a que vale para as regras)
    assunto: str | None = None
    flags: list[str] = field(default_factory=list)


def _identificar(p: Pedido, cad: Cadastro) -> Pedido:
    s = None
    if p.canal == "slack":
        s = cad.por_slack.get(p.chave_solicitante or "")
    elif p.chave_solicitante:
        s = cad.por_email.get(p.chave_solicitante.lower())
    if s is None:
        p.flags.append("solicitante_fora_cadastro")
        return p
    p.solicitante, p.area = s.nome, s.area
    if p.area_informada and p.area_informada != s.area:
        p.flags.append("area_informada_difere_cadastro")
    if p.nome_informado and p.nome_informado != s.nome:
        p.flags.append("nome_informado_difere_cadastro")
    return p


def ler_csv(bruto: bytes, cad: Cadastro) -> list[Pedido]:
    texto, _ = decodificar(bruto)
    saida = []
    for l in csv.DictReader(io.StringIO(texto)):
        quando = None
        try:
            quando = dt.datetime.strptime(l["data_hora"].strip(), "%Y-%m-%d %H:%M").replace(tzinfo=FUSO_BR)
        except (ValueError, AttributeError):
            pass
        saida.append(_identificar(Pedido(
            id_pedido=l["id_pedido"].strip(), canal="csv", texto=(l["texto"] or "").strip(),
            recebido_em=quando, chave_solicitante=(l["email"] or "").strip() or None,
            nome_informado=(l["solicitante"] or "").strip() or None,
            area_informada=(l["area"] or "").strip() or None), cad))
    return saida


def ler_slack(bruto: bytes, cad: Cadastro) -> list[Pedido]:
    texto, _ = decodificar(bruto)
    saida = []
    for m in json.loads(texto)["messages"]:
        quando = dt.datetime.fromtimestamp(float(m["ts"]), FUSO_BR) if m.get("ts") else None
        saida.append(_identificar(Pedido(
            id_pedido=m["pedido_id"], canal="slack", texto=(m.get("text") or "").strip(),
            recebido_em=quando, chave_solicitante=m.get("user"), nome_informado=m.get("user_name"),
            area_informada=None), cad))
    return saida


def separar_corpo_email(corpo: str, areas: set[str]) -> tuple[str, str | None]:
    """Tira a saudação (1ª linha terminada em vírgula) e a assinatura (despedida, nome, área)."""
    linhas = [l.strip() for l in corpo.strip().splitlines() if l.strip()]
    area = linhas[-1] if linhas and linhas[-1] in areas else None
    if area:
        linhas = linhas[:-1]
        # despedida + nome
        if len(linhas) >= 2 and re.match(r"^(obrigad[oa]|abs|att|atenciosamente|grat[oa])\b", linhas[-2], re.I):
            linhas = linhas[:-2]
    if linhas and linhas[0].endswith(","):
        linhas = linhas[1:]
    return " ".join(linhas), area


def ler_email(bruto: bytes, id_pedido: str, cad: Cadastro) -> Pedido:
    m = email.message_from_bytes(bruto, policy=email.policy.default)
    parte = m.get_body(preferencelist=("plain", "html"))
    corpo = parte.get_content() if parte else ""
    texto, area = separar_corpo_email(corpo, set(cad.centros.values()))
    de = m["From"].addresses[0] if m["From"] and m["From"].addresses else None
    nome = de.display_name if de else None
    flags = []
    if nome and re.search(r"[\udc80-\udcff]", nome):
        # cabeçalho com UTF-8 cru (sem RFC 2047): recupera os bytes
        nome = nome.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        flags.append("email_nome_sem_rfc2047")
    try:
        quando = m["Date"].datetime if m["Date"] else None
    except (TypeError, ValueError):
        quando = None
    p = Pedido(id_pedido=id_pedido, canal="email", texto=texto, recebido_em=quando,
               chave_solicitante=de.addr_spec if de else None, nome_informado=nome,
               area_informada=area, assunto=str(m["Subject"]) if m["Subject"] else None, flags=flags)
    return _identificar(p, cad)


def carregar_pedidos(raiz: str | Path, cad: Cadastro) -> list[Pedido]:
    base = Path(raiz) / "pedidos"
    pedidos = ler_csv((base / "pedidos.csv").read_bytes(), cad)
    pedidos += ler_slack((base / "slack_export.json").read_bytes(), cad)
    for arq in sorted((base / "emails").glob("*.eml")):
        m = re.search(r"<(ped-\d+)@", arq.read_text(encoding="utf-8", errors="replace"), re.I)
        id_pedido = m.group(1).upper() if m else arq.stem
        pedidos.append(ler_email(arq.read_bytes(), id_pedido, cad))
    return sorted(pedidos, key=lambda p: p.id_pedido)
