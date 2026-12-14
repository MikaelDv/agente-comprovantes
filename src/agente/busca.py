"""Busca de candidatos: que pagamentos são compatíveis com o que o pedido diz.

Dois grupos de candidatos:
- **firmes**: pagamento com protocolo e fornecedor identificado entre os fornecedores que o
  pedido cita (todos eles, quando o nome é compatível com mais de um);
- **incertos**: registros sem protocolo (órfãos) e pagamentos sem fornecedor identificado cujo
  nome do favorecido é compatível com um dos fornecedores citados. Entram na conta da dúvida
  (podem tornar o pedido ambíguo), mas **nunca são enviados**.

Compatibilidade campo a campo (valor, data, forma): o campo dito no pedido precisa bater com o
do pagamento. Se o pagamento não tem o campo (data ilegível, valor ausente), o padrão é tratá-lo
como compatível (``desconhecido_compativel=True``), porque descartar o candidato poderia fazer
um pedido ambíguo parecer único. O parâmetro existe para medir o efeito dessa escolha.
"""
from __future__ import annotations

import csv
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from processamento.cadastro import Cadastro
from processamento.normalizacao import normalizar_nome

from .extracao import Extracao, distancia


@dataclass
class Candidato:
    protocolo: str | None
    arquivo: str
    data: dt.date | None
    valor: float | None
    favorecido: str | None
    fornecedor_cnpj: str | None
    cc: str | None
    forma: str | None
    conta: str | None
    via: int
    flags: list[str]
    incerto: bool = False
    desconhecidos: list[str] = field(default_factory=list)  # campos tratados como compatíveis


def _ler(caminho: Path) -> list[Candidato]:
    saida = []
    with open(caminho, encoding="utf-8", newline="") as f:
        for l in csv.DictReader(f):
            saida.append(Candidato(
                protocolo=l["protocolo"] or None, arquivo=l["arquivo"],
                data=dt.date.fromisoformat(l["data"]) if l["data"] else None,
                valor=float(l["valor"]) if l["valor"] else None, favorecido=l["favorecido"] or None,
                fornecedor_cnpj=l["fornecedor_cnpj"] or None, cc=l["cc"] or None,
                forma=l["forma"] or None, conta=l["conta"] or None, via=int(l["via"] or 1),
                flags=[x for x in l["flags"].split("|") if x]))
    return saida


class Indice:
    def __init__(self, pagamentos: list[Candidato], orfaos: list[Candidato], cad: Cadastro):
        self.cad = cad
        self.por_forn: dict[str, list[Candidato]] = defaultdict(list)
        self.incertos: list[Candidato] = []
        self._cache_nome: dict[tuple, bool] = {}
        for p in pagamentos:
            if p.fornecedor_cnpj:
                self.por_forn[p.fornecedor_cnpj].append(p)
            else:
                p.incerto = True
                self.incertos.append(p)
        for o in orfaos:
            o.incerto = True
            self.incertos.append(o)

    @classmethod
    def de_csv(cls, interim: str | Path, cad: Cadastro) -> "Indice":
        interim = Path(interim)
        return cls(_ler(interim / "pagamentos.csv"), _ler(interim / "orfaos.csv"), cad)

    def _nome_compativel(self, favorecido: str | None, cnpjs: list[str]) -> bool:
        chave = (favorecido, tuple(cnpjs))
        if chave not in self._cache_nome:
            self._cache_nome[chave] = self._nome_compativel_calc(favorecido, cnpjs)
        return self._cache_nome[chave]

    def _nome_compativel_calc(self, favorecido: str | None, cnpjs: list[str]) -> bool:
        n = normalizar_nome(favorecido)
        if not n:
            return False
        for c in cnpjs:
            f = self.cad.por_cnpj.get(c)
            if f is None:
                continue
            if n == f.nome_norm or (len(n) >= 10 and f.nome_norm.startswith(n)):
                return True
            if distancia(n, f.nome_norm, 2) <= 2:
                return True
        return False


def _compativel(e: Extracao, c: Candidato, desconhecido_compativel: bool) -> bool:
    desc = []
    if e.valor_tipo:
        if c.valor is None:
            desc.append("valor")
        elif not (e.valor_min - 0.005 <= c.valor <= e.valor_max + 0.005):
            return False
    if e.data_tipo:
        if c.data is None:
            desc.append("data")
        elif not (e.data_min <= c.data <= e.data_max):
            return False
    if e.forma:
        if c.forma is None:
            desc.append("forma")
        elif c.forma != e.forma:
            return False
    if desc and not desconhecido_compativel:
        return False
    c.desconhecidos = desc
    return True


def buscar(e: Extracao, ind: Indice, desconhecido_compativel: bool = True,
           usar_incertos: bool = True, valor_exato_prevalece: bool = True
           ) -> tuple[list[Candidato], list[Candidato]]:
    """Devolve ``(firmes, incertos)`` compatíveis, firmes em ordem de protocolo.

    ``valor_exato_prevalece``: se o pedido traz valor exato (centavos) e algum candidato firme
    tem esse valor registrado, os candidatos sem valor registrado saem. Um pagamento sem valor
    só seria o pedido se outro pagamento do mesmo fornecedor tivesse, por coincidência, o
    mesmo valor ao centavo.
    """
    if not e.fornecedores:
        return [], []
    firmes = [c for f in e.fornecedores for c in ind.por_forn.get(f, [])
              if _compativel(e, c, desconhecido_compativel)]
    incertos = []
    if usar_incertos:
        for c in ind.incertos:
            dono = c.fornecedor_cnpj in e.fornecedores if c.fornecedor_cnpj else \
                ind._nome_compativel(c.favorecido, e.fornecedores)
            if dono and _compativel(e, c, desconhecido_compativel):
                incertos.append(c)
    if valor_exato_prevalece and e.valor_tipo == "exato" and any(
            "valor" not in c.desconhecidos for c in firmes):
        firmes = [c for c in firmes if "valor" not in c.desconhecidos]
        incertos = [c for c in incertos if "valor" not in c.desconhecidos]
    return sorted(firmes, key=lambda c: c.protocolo), incertos
