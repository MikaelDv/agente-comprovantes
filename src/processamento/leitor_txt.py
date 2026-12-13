"""Leitor dos TXT de comprovantes: ``;`` com cabeçalho, ``|`` sem cabeçalho e largura fixa.

O layout é decidido por arquivo, pela maioria das linhas (um único layout por arquivo nos 50
medidos). Linhas fora do formato são recuperadas quando os campos podem ser separados sem
ambiguidade, pelo formato próprio de cada campo, e ficam sinalizadas:

- ``;`` com 8 campos: falta um delimitador e dois campos vizinhos estão colados;
- ``|`` com 10 campos: delimitador duplicado, com um campo vazio a mais;
- largura fixa com menos de 103 caracteres: linha cortada, e só os campos inteiros são aproveitados.

Cabeçalhos repetidos, linhas de total e linhas vazias são descartados e contados.
"""
from __future__ import annotations

import re
from collections import Counter

from .modelo import Registro, montar_registro
from .normalizacao import normalizar_data

ORDEM_PV = ["protocolo", "data", "valor", "favorecido", "cnpj", "cc", "forma", "conta", "via"]
ORDEM_PIPE = ["data", "favorecido", "cnpj", "valor", "forma", "cc", "protocolo", "via", "conta"]
CABECALHO_PV = {"protocolo": "protocolo", "data": "data", "valor": "valor", "favorecido": "favorecido",
                "cnpj": "cnpj", "centro_custo": "cc", "forma": "forma", "conta_destino": "conta", "via": "via"}
FIXO = [("data", 8), ("valor", 13), ("cnpj", 14), ("favorecido", 40), ("cc", 10),
        ("protocolo", 14), ("forma", 3), ("via", 1)]
TAMANHO_FIXO = 103

_RE_TRAILER = re.compile(r"^(?:TOTAL[;|]|9{8}TOTAL\b)")

# Formato de cada campo, usado para separar campos colados e validar a recuperação.
_DATA = r"(?:\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|\d{2}/\d{2}/\d{2}|\d{2}-[a-zA-Z]{3}-\d{4})"
_VALOR = r"(?:(?:R\$\s?)?-?\d{1,3}(?:\.\d{3})+,\d{2}|(?:R\$\s?)?-?\d+,\d{2}|-?\d+\.\d{2})"
_CNPJ = r"(?:\d{2}\.[\dO]{3}\.\d{3}/\s?\d{4}-\d{1,2})"
FORMATO = {
    "protocolo": re.compile(r"PAG-\d{4}-\d{6}"),
    "data": re.compile(_DATA),
    "valor": re.compile(_VALOR),
    "cnpj": re.compile(_CNPJ),
    "favorecido": re.compile(r"[^\d;|].*"),
    "cc": re.compile(r"(?i)(?:CC-?)?[A-Z]{2,3}-?\d{2}"),
    "forma": re.compile(r"[A-Za-zÀ-ÿ. ]+"),
    "conta": re.compile(r"\d{3}/\d{4}/\d{4,6}-\d|BOL:\d{44,48}"),
    "via": re.compile(r"[12]"),
}


def _valido(campo: str, valor: str) -> bool:
    rx = FORMATO.get(campo)
    if rx is None or valor == "":
        return True
    if not rx.fullmatch(valor):
        return False
    if campo == "data":
        # evita cortes como "10/06/2612" + "34,56": a data precisa ser uma data de verdade
        ano = re.search(r"\d{4}", valor)
        if ano and not 2000 <= int(ano.group()) <= 2099:
            return False
    return True


def _separar_colados(pecas: list[str], ordem: list[str]) -> tuple[list[str] | None, str | None]:
    """Com N-1 peças, acha a peça que contém dois campos vizinhos colados e a divide.

    Testa todos os pontos de corte de todas as peças e só aceita se houver **exatamente uma**
    divisão em que todos os campos ficam com o formato esperado. Devolve
    ``(campos, nome_do_par)`` ou ``(None, None)``.
    """
    solucoes = []
    for i in range(len(pecas)):
        a, b = ordem[i], ordem[i + 1]
        peca = pecas[i]
        for c in range(1, len(peca)):
            ea, eb = peca[:c].strip(), peca[c:].strip()
            if not (_valido(a, ea) and _valido(b, eb)):
                continue
            tentativa = pecas[:i] + [ea, eb] + pecas[i + 1:]
            if all(_valido(ordem[k], tentativa[k]) for k in range(len(ordem))):
                solucoes.append((tentativa, f"{a}+{b}"))
    if len(solucoes) == 1:
        return solucoes[0]
    # Desempate único permitido: "22/07/20263.259,25" admite data DD/MM/AAAA (2026) ou
    # DD/MM/AA (2020) + "263.259,25". Fica a leitura cuja data cai no ano esperado, se só uma cair.
    if "data" in ordem:
        i_data = ordem.index("data")
        no_ano = [s for s in solucoes if normalizar_data(s[0][i_data])[0] is not None]
        if len(no_ano) == 1:
            return no_ano[0][0], no_ano[0][1] + "_desempate_por_ano"
    return None, None


def _remover_vazio_extra(pecas: list[str], ordem: list[str]) -> list[str] | None:
    """Com N+1 peças, remove o campo vazio cuja retirada deixa todos os formatos válidos."""
    opcoes = []
    for i, p in enumerate(pecas):
        if p == "":
            tentativa = pecas[:i] + pecas[i + 1:]
            if all(_valido(ordem[k], tentativa[k]) for k in range(len(ordem))):
                opcoes.append(tentativa)
    # várias opções equivalentes (dois vazios seguidos) produzem o mesmo resultado
    unicas = {tuple(o) for o in opcoes}
    return list(unicas.pop()) if len(unicas) == 1 else None


def _layout_do_arquivo(linhas: list[str]) -> str:
    votos = Counter()
    for l in linhas:
        if not l.strip() or _RE_TRAILER.match(l) or l.startswith("protocolo;"):
            continue
        if l.count(";") >= 5:
            votos["txt_pv"] += 1
        elif l.count("|") >= 5:
            votos["txt_pipe"] += 1
        else:
            votos["txt_fixo"] += 1
    return votos.most_common(1)[0][0] if votos else "txt_fixo"


def _ler_fixo(linha: str) -> tuple[dict, list[str]]:
    flags = []
    if len(linha) < TAMANHO_FIXO:
        flags.append("txt_linha_truncada")
    elif len(linha) > TAMANHO_FIXO:
        flags.append("txt_linha_longa")
    crus, pos = {}, 0
    for nome, n in FIXO:
        pedaco = linha[pos:pos + n]
        inteiro = len(linha) >= pos + n
        pos += n
        if not inteiro:
            # campo cortado: o nome cortado ainda serve como pista; os demais não são confiáveis
            crus[nome] = pedaco.strip() or None if nome == "favorecido" else None
            if pedaco.strip() and nome != "favorecido":
                flags.append(f"txt_campo_cortado_{nome}")
            if nome == "favorecido" and pedaco.strip():
                flags.append("favorecido_cortado")
            continue
        crus[nome] = pedaco.rstrip() if nome == "favorecido" else pedaco.strip()
    crus["conta"] = None
    return crus, flags


def ler_txt(texto: str, *, arquivo: str, caminho: str, encoding: str,
            descartes: Counter | None = None) -> list[Registro]:
    descartes = descartes if descartes is not None else Counter()
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    layout = _layout_do_arquivo(linhas)
    ordem = ORDEM_PV if layout == "txt_pv" else ORDEM_PIPE
    registros = []
    for n, linha in enumerate(linhas, start=1):
        if not linha.strip():
            if n < len(linhas):
                descartes["txt_linha_vazia"] += 1
            continue
        if _RE_TRAILER.match(linha):
            descartes["txt_trailer_total"] += 1
            continue
        if layout == "txt_pv" and linha.lower().startswith("protocolo;"):
            cab = [c.strip().lower() for c in linha.split(";")]
            if all(c in CABECALHO_PV for c in cab):
                ordem = [CABECALHO_PV[c] for c in cab]
            descartes["txt_cabecalho"] += 1
            continue
        flags: list[str] = []
        centavos = False
        if layout == "txt_fixo":
            crus, flags = _ler_fixo(linha)
            centavos = True
        else:
            sep = ";" if layout == "txt_pv" else "|"
            pecas = [p.strip() for p in linha.split(sep)]
            if len(pecas) == len(ordem) - 1:
                rec, par = _separar_colados(pecas, ordem)
                if rec is not None:
                    pecas = rec
                    flags.append(f"txt_campos_colados_{par}")
                else:
                    flags.append("txt_linha_irrecuperavel")
            elif len(pecas) == len(ordem) + 1:
                rec = _remover_vazio_extra(pecas, ordem)
                if rec is not None:
                    pecas = rec
                    flags.append("txt_delimitador_duplicado")
                else:
                    flags.append("txt_linha_irrecuperavel")
            elif len(pecas) != len(ordem):
                flags.append("txt_linha_irrecuperavel")
            if "txt_linha_irrecuperavel" in flags:
                # sem separar os campos com segurança, salva só o que tem formato inconfundível
                m = re.search(r"PAG-\d{4}-\d{6}", linha)
                crus = {"protocolo": m.group(0) if m else None}
            else:
                crus = dict(zip(ordem, pecas))
        registros.append(montar_registro(
            crus, origem="txt", layout=layout, arquivo=arquivo, caminho=caminho, aba=None,
            linha=n, encoding=encoding, flags_leitura=flags, centavos=centavos))
    return registros
