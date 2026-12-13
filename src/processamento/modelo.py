"""Registro canônico de comprovante e montagem a partir dos campos crus de qualquer leitor."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from . import normalizacao as nz

CAMPOS = ("protocolo", "data", "valor", "favorecido", "cnpj", "cc", "forma", "conta", "via")


@dataclass
class Registro:
    # linhagem
    origem: str            # xml | txt | xlsx
    layout: str            # xml_v1 | xml_v2 | txt_pv | txt_pipe | txt_fixo | xlsx
    arquivo: str           # nome do arquivo (é o que vai no predicoes.csv)
    caminho: str           # caminho relativo à base
    aba: str | None
    linha: int             # linha do TXT/Excel ou posição do registro no XML (1-based)
    ordem: int = 0         # ordem global de leitura, atribuída pelo carregador
    encoding: str | None = None
    # campos canônicos
    protocolo: str | None = None
    data: dt.date | None = None
    valor: float | None = None
    favorecido: str | None = None
    favorecido_norm: str | None = None
    cnpj: str | None = None
    cnpj_parcial: str | None = None
    cc: str | None = None
    forma: str | None = None
    conta: str | None = None
    via: int = 1
    emitido: str | None = None
    flags: list[str] = field(default_factory=list)
    bruto: dict = field(default_factory=dict)

    def completude(self) -> int:
        """Quantidade de campos de negócio preenchidos (critério de desempate entre cópias)."""
        return sum(x is not None for x in (self.data, self.valor, self.favorecido,
                                            self.cnpj, self.cc, self.forma, self.conta))


def montar_registro(crus: dict, *, origem: str, layout: str, arquivo: str, caminho: str,
                    aba: str | None, linha: int, encoding: str | None = None,
                    flags_leitura: list[str] | None = None, centavos: bool = False,
                    emitido: str | None = None) -> Registro:
    """Aplica a normalização a um dicionário ``{campo: valor_cru}`` vindo de um leitor."""
    flags = list(flags_leitura or [])
    r = Registro(origem=origem, layout=layout, arquivo=arquivo, caminho=caminho, aba=aba,
                 linha=linha, encoding=encoding, emitido=emitido)
    r.bruto = {k: crus.get(k) for k in CAMPOS}

    r.protocolo, f = nz.normalizar_protocolo(crus.get("protocolo")); flags += f
    r.data, f = nz.normalizar_data(crus.get("data")); flags += f
    r.valor, f = nz.normalizar_valor(crus.get("valor"), centavos=centavos); flags += f
    r.favorecido, f = nz.limpar_favorecido(crus.get("favorecido")); flags += f
    r.favorecido_norm = nz.normalizar_nome(r.favorecido)
    r.cnpj, r.cnpj_parcial, f = nz.normalizar_cnpj(crus.get("cnpj")); flags += f
    r.cc, f = nz.normalizar_cc(crus.get("cc")); flags += f
    r.forma, f = nz.normalizar_forma(crus.get("forma")); flags += f
    if layout != "txt_fixo":  # o layout fixo não tem conta de destino por definição
        r.conta, f = nz.normalizar_conta(crus.get("conta")); flags += f
    r.via, f = nz.normalizar_via(crus.get("via")); flags += f
    r.flags = flags
    return r
