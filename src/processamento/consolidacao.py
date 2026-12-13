"""Carga de toda a base e consolidação dos registros em pagamentos.

Regras (aprovadas na sessão 2):

- **Mesmo protocolo = mesmo pagamento.** Entre as cópias, o registro escolhido (o que dá o
  ``arquivo`` informado) é, nesta ordem: o de **maior via** (a 2ª via vale); depois o **mais
  completo**; depois o primeiro na **ordem de leitura**.
- Campos que faltam no escolhido são completados com as outras cópias e sinalizados (as cópias
  nunca divergiram na base; se divergirem, o pagamento é sinalizado).
- Registro sem protocolo utilizável vira **órfão**: nunca é escolhido para envio, mas fica
  disponível para a busca, porque pode representar um pagamento real e tornar o pedido ambíguo.

Ordem de leitura: arquivos por caminho relativo (ordem alfabética, independente do sistema
operacional); dentro do arquivo, abas na ordem da pasta de trabalho e linhas em ordem crescente.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .cadastro import Cadastro
from .deteccao import decodificar, detectar_formato
from .leitor_excel import ler_xlsx
from .leitor_txt import ler_txt
from .leitor_xml import ler_xml
from .modelo import Registro
from .normalizacao import normalizar_nome

CAMPOS_PAGAMENTO = ("data", "valor", "favorecido", "cnpj", "cc", "forma", "conta")


# ------------------------------------------------------------------ carga
def carregar_registros(raiz: str | Path) -> tuple[list[Registro], Counter]:
    """Lê todos os arquivos sob ``<raiz>/comprovantes``, detectando o formato pelo conteúdo."""
    base = Path(raiz)
    pasta = base / "comprovantes"
    descartes: Counter = Counter()
    registros: list[Registro] = []
    arquivos = sorted((p for p in pasta.rglob("*") if p.is_file()),
                      key=lambda p: p.relative_to(base).as_posix())
    for arq in arquivos:
        bruto = arq.read_bytes()
        rel = arq.relative_to(base).as_posix()
        formato = detectar_formato(bruto)
        descartes[f"arquivos_{formato}"] += 1
        if formato == "xlsx":
            regs = ler_xlsx(bruto, arquivo=arq.name, caminho=rel, descartes=descartes)
        else:
            texto, enc = decodificar(bruto)
            descartes[f"arquivos_{formato}_{enc}"] += 1
            if formato == "xml":
                regs = ler_xml(texto, arquivo=arq.name, caminho=rel, encoding=enc)
            else:
                regs = ler_txt(texto, arquivo=arq.name, caminho=rel, encoding=enc, descartes=descartes)
        registros.extend(regs)
    for i, r in enumerate(registros):
        r.ordem = i
    return registros, descartes


# ------------------------------------------------------------------ fornecedor
def resolver_fornecedor(r: Registro, cad: Cadastro) -> tuple[str | None, list[str]]:
    """CNPJ (14 dígitos) do fornecedor do registro, com a evidência usada.

    1. CNPJ íntegro (14 dígitos, sem correção) presente no cadastro. Nome com erro de grafia
       é só sinalizado: o CNPJ íntegro é a chave.
    2. CNPJ íntegro fora do cadastro: fornecedor conhecido só pelo CNPJ.
    3. CNPJ **recuperado** (letra O trocada por 0, espaço removido, ou 13 dígitos por faltar um
       dígito em qualquer posição): aceito só se apontar para **um único** CNPJ do cadastro
       **e** o nome do registro confirmar (igual, ou prefixo no layout fixo de 40 caracteres).
       Caso contrário o fornecedor fica não identificado; não cai para a busca por nome,
       porque o CNPJ e o nome estariam em conflito.
    4. Sem CNPJ utilizável: nome exatamente igual ao do cadastro (ou prefixo único no layout fixo).
    """
    nome = r.favorecido_norm

    def nome_confere(f) -> bool:
        if not nome:
            return False
        if r.layout == "txt_fixo":
            return f.nome_norm.startswith(nome) and len(nome) >= 10
        return f.nome_norm == nome

    corrigido = "cnpj_letra_o" in r.flags or "cnpj_espaco" in r.flags
    if r.cnpj and not corrigido:
        if r.cnpj in cad.por_cnpj:
            f = cad.por_cnpj[r.cnpj]
            return r.cnpj, ([] if not nome or nome_confere(f) else ["nome_difere_cadastro"])
        return r.cnpj, ["fornecedor_fora_cadastro"]
    if r.cnpj or r.cnpj_parcial:
        if r.cnpj:
            cands = [cad.por_cnpj[r.cnpj]] if r.cnpj in cad.por_cnpj else []
            ok = "cnpj_corrigido_confirmado_por_nome"
        else:
            p = r.cnpj_parcial
            cands = [f for c, f in cad.por_cnpj.items()
                     if any(c[:i] + c[i + 1:] == p for i in range(14))]
            ok = "cnpj_completado_por_nome"
        if len(cands) == 1 and nome_confere(cands[0]):
            return cands[0].cnpj, [ok]
        motivo = ("sem_candidato" if not cands else "ambiguo" if len(cands) > 1
                  else "nome_nao_confere")
        return None, ["fornecedor_nao_identificado", f"cnpj_recuperado_{motivo}"]
    if nome:
        if r.layout == "txt_fixo":
            cands = [f for f in cad.fornecedores if nome_confere(f)]
            if len(cands) == 1:
                return cands[0].cnpj, ["fornecedor_por_nome"]
        elif nome in cad.por_nome:
            return cad.por_nome[nome].cnpj, ["fornecedor_por_nome"]
    return None, ["fornecedor_nao_identificado"]


# ------------------------------------------------------------------ pagamento
@dataclass
class Pagamento:
    protocolo: str | None           # None = órfão
    arquivo: str                    # arquivo do registro escolhido
    aba: str | None
    linha: int
    origem: str
    via: int
    data: dt.date | None
    valor: float | None
    favorecido: str | None          # como está no registro
    fornecedor_cnpj: str | None     # resolvido contra o cadastro
    cnpj: str | None
    cc: str | None                  # como está no registro (normalizado); None = ausente
    cc_no_cadastro: bool | None
    forma: str | None
    conta: str | None
    n_registros: int
    arquivos: list[str]
    flags: list[str] = field(default_factory=list)

    @property
    def orfao(self) -> bool:
        return self.protocolo is None


def _escolher(grupo: list[Registro]) -> Registro:
    return sorted(grupo, key=lambda r: (-r.via, -r.completude(), r.ordem))[0]


def _montar(grupo: list[Registro], cad: Cadastro) -> Pagamento:
    esc = _escolher(grupo)
    flags = sorted({f for r in grupo for f in r.flags})
    valores = {}
    for campo in CAMPOS_PAGAMENTO:
        v = getattr(esc, campo)
        outros = {getattr(r, campo) for r in grupo if r is not esc and getattr(r, campo) is not None}
        if v is None and outros:
            v = sorted(outros, key=str)[0]
            flags.append(f"{campo}_completado_de_copia")
        if campo == "favorecido":  # grafia/caixa/acento podem variar entre sistemas
            divergente = {normalizar_nome(o) for o in outros} - {normalizar_nome(v)} if v else set()
        else:
            divergente = outros - {v} if v is not None else set()
        if divergente:
            flags.append(f"divergencia_entre_copias_{campo}")
        valores[campo] = v
    # fornecedor: pelo escolhido; se não identificado, pela primeira cópia que identifique
    forn, ff = resolver_fornecedor(esc, cad)
    if forn is None:
        for r in grupo:
            f2, ff2 = resolver_fornecedor(r, cad)
            if f2:
                forn, ff = f2, ff2 + ["fornecedor_de_copia"]
                break
    flags += ff
    cc = valores["cc"]
    no_cad = None if cc is None else cc in cad.centros
    if cc is not None and not no_cad:
        flags.append("cc_fora_cadastro")
    if len(grupo) > 1:
        vias = sorted(r.via for r in grupo)
        flags.append("vias_1_e_2" if vias == [1, 2] else f"copias_vias_{'_'.join(map(str, vias))}")
        if len({r.arquivo for r in grupo}) > 1:
            flags.append("copias_em_arquivos_diferentes")
    if sum(r.via == 2 for r in grupo) == 1 and len(grupo) == 1:
        flags.append("segunda_via_sem_original")
    return Pagamento(
        protocolo=esc.protocolo, arquivo=esc.arquivo, aba=esc.aba, linha=esc.linha, origem=esc.origem,
        via=esc.via, data=valores["data"], valor=valores["valor"], favorecido=valores["favorecido"],
        fornecedor_cnpj=forn, cnpj=valores["cnpj"], cc=cc, cc_no_cadastro=no_cad,
        forma=valores["forma"], conta=valores["conta"], n_registros=len(grupo),
        arquivos=sorted({r.arquivo for r in grupo}), flags=sorted(set(flags)))


def consolidar(registros: list[Registro], cad: Cadastro) -> tuple[list[Pagamento], list[Pagamento]]:
    """Devolve ``(pagamentos_com_protocolo, orfaos)``, ambos em ordem de leitura."""
    grupos: dict[str, list[Registro]] = defaultdict(list)
    orfaos = []
    for r in registros:
        if r.protocolo:
            grupos[r.protocolo].append(r)
        else:
            p = _montar([r], cad)
            p.flags = sorted(set(p.flags) | {"orfao_sem_protocolo"})
            orfaos.append(p)
    pagamentos = [_montar(g, cad) for g in grupos.values()]
    return pagamentos, orfaos
