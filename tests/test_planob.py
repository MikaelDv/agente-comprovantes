"""Plano B (leitura assistida por LLM) com cliente simulado. Nenhuma chamada real."""
import datetime as dt

import pytest

from agente.agente import Agente
from agente.busca import Indice
from agente.extracao import Extrator
from agente.planob import (ClienteSimulado, Config, PlanoB, _faixa_aprox, carregar_env, criar_cliente,
                           ler_valor_extenso, precisa_llm)
from avaliacao.reescrita import inteiro_por_extenso, reais_por_extenso
from processamento.pedidos import Pedido
from tests.test_decisao import BETA, cad, pag  # noqa: F401  (fixture cad)

RECEBIDO = dt.datetime(2026, 11, 10, 9, 0)
TEXTO = "Gente, Beta Ensaio: preciso do recibo no dia dez de março, no valor de cem reais."


def pedido(texto, area="Marketing"):
    return Pedido("PED-T1", "csv", texto, RECEBIDO, "pessoa.um@exemplo.example", "Pessoa Um",
                  area, solicitante="Pessoa Um", area=area)


def agente(cad, cliente, pagamentos):
    return Agente(cad, Indice(list(pagamentos), [], cad), planob=PlanoB(cliente, Extrator(cad)))


RESP_OK = {"fornecedor_trecho": "Beta Ensaio", "valor_trecho": "cem reais", "valor": 100.0,
           "data_trecho": "dia dez de março", "data_inicio": "2026-03-10", "data_fim": "2026-03-10"}


class TestExtenso:
    @pytest.mark.parametrize("n,txt", [(4, "quatro"), (100, "cem"), (12004, "doze mil e quatro"),
                                       (1292830, "um milhão duzentos e noventa e dois mil oitocentos e trinta"),
                                       (1200000, "um milhão e duzentos mil"), (21, "vinte e um")])
    def test_inteiro(self, n, txt):
        assert inteiro_por_extenso(n) == txt

    @pytest.mark.parametrize("v", [12004.41, 0.9, 100.0, 1292830.71, 5070.47, 1.01])
    def test_ida_e_volta(self, v):
        assert ler_valor_extenso(reais_por_extenso(v)) == pytest.approx(v)

    def test_nao_le_texto_qualquer(self):
        assert ler_valor_extenso("valor combinado com a diretoria") is None

    def test_faixa_aproximada_como_na_extracao(self):
        assert _faixa_aprox(8200) == (8150, 8250)
        assert _faixa_aprox(12000) == (11500, 12500)


class TestGatilho:
    def test_texto_dos_modelos_nao_chama(self, cad):
        e = Extrator(cad).extrair("comprovante de 100,00 para a Beta Ensaio S.A., feito em 10/03.")
        assert precisa_llm("", e) == []

    def test_extenso_e_pista_chamam(self, cad):
        t = "Beta Ensaio S.A.: o recibo de cem reais, por transferência bancária"
        m = precisa_llm(t, Extrator(cad).extrair(t))
        assert "numero_por_extenso" in m and "pista_forma_nao_lida" in m


class TestPlanoB:
    def test_recupera_e_envia(self, cad):
        cli = ClienteSimulado(RESP_OK)
        ag = agente(cad, cli, [pag("PAG-2026-000001", BETA), pag("PAG-2026-000002", BETA, valor=200.0)])
        r = ag.processar(pedido(TEXTO))
        assert len(cli.chamadas) == 1
        assert (r.decisao.acao, r.decisao.protocolo) == ("enviar", "PAG-2026-000001")
        assert r.planob.situacao == "ok" and "valor_llm" in r.extracao.flags

    def test_sem_gatilho_nao_chama(self, cad):
        cli = ClienteSimulado(RESP_OK)
        ag = agente(cad, cli, [pag("PAG-2026-000001", BETA)])
        ag.processar(pedido("comprovante de 100,00 para a Beta Ensaio S.A., feito em 10/03."))
        assert cli.chamadas == []

    def test_trecho_inexistente_vira_escalar(self, cad):
        cli = ClienteSimulado(RESP_OK | {"valor_trecho": "R$ 100,00"})  # não está no texto
        r = agente(cad, cli, [pag("PAG-2026-000001", BETA)]).processar(pedido(TEXTO))
        assert (r.decisao.acao, r.decisao.regra) == ("escalar", "planob_falha")
        assert "trecho inexistente" in r.planob.motivo

    @pytest.mark.parametrize("falha", ["excecao", "json_invalido"])
    def test_falha_do_llm_vira_escalar(self, cad, falha):
        r = agente(cad, ClienteSimulado(falhar=falha), [pag("PAG-2026-000001", BETA)]).processar(pedido(TEXTO))
        assert (r.decisao.acao, r.decisao.regra) == ("escalar", "planob_falha")
        assert r.erros_validacao == []

    def test_valor_que_contradiz_o_trecho_vira_escalar(self, cad):
        cli = ClienteSimulado(RESP_OK | {"valor": 200.0})
        r = agente(cad, cli, [pag("PAG-2026-000002", BETA, valor=200.0)]).processar(pedido(TEXTO))
        assert r.decisao.regra == "planob_falha"

    @pytest.mark.parametrize("trecho,ini,fim,esperado", [
        ("dia dez de março", "2026-03-10", "2026-03-10", "ok"),
        ("dia dez de março", "2026-03-11", "2026-03-11", "contradiz"),
        ("lá em abril", "2026-04-01", "2026-04-30", "ok"),
        ("lá em abril", "2026-05-01", "2026-05-31", "contradiz"),
        ("em 10/03", "2026-03-10", "2026-03-10", "ok"),
        ("ontem", "2026-11-09", "2026-11-09", "ok"),
        ("ontem", "2026-11-08", "2026-11-08", "contradiz"),
        ("naquele dia", "2026-03-10", "2026-03-10", "nao_verificada")])
    def test_conferencia_da_data(self, trecho, ini, fim, esperado):
        from agente.planob import _conferir_data
        d = dt.date.fromisoformat
        assert _conferir_data(trecho, d(ini), d(fim), RECEBIDO) == esperado

    def test_campo_nao_verificado_nao_envia(self, cad):
        texto = "Beta Ensaio: recibo de cento e poucos reais, no dia 10/03."
        cli = ClienteSimulado({"fornecedor_trecho": "Beta Ensaio", "valor": 100.0, "valor_aproximado": True,
                               "valor_trecho": "cento e poucos reais"})
        r = agente(cad, cli, [pag("PAG-2026-000001", BETA)]).processar(pedido(texto))
        assert (r.decisao.acao, r.decisao.regra) == ("escalar", "planob_nao_verificado")

    def test_llm_nao_escolhe_fornecedor_fora_do_cadastro(self, cad):
        texto = "Preciso do recibo da Zeta Inexistente, cem reais."
        cli = ClienteSimulado({"fornecedor_trecho": "Zeta Inexistente", "valor": 100.0, "valor_trecho": "cem reais"})
        r = agente(cad, cli, [pag("PAG-2026-000001", BETA)]).processar(pedido(texto))
        assert r.decisao.acao == "escalar" and r.extracao.fornecedores == []

    def test_deterministico_prevalece(self, cad):
        texto = "Beta Ensaio S.A.: recibo de 100,00 por transferência"
        cli = ClienteSimulado({"valor_trecho": "100,00", "valor": 100.0, "forma": "TED",
                               "forma_trecho": "por transferência"})
        r = agente(cad, cli, [pag("PAG-2026-000001", BETA, forma="TED")]).processar(pedido(texto))
        assert r.extracao.valor_min == 100.0 and r.extracao.forma == "TED"
        assert "valor_llm" not in r.extracao.flags and "forma_llm" in r.extracao.flags


class TestConfig:
    def test_desligado_sem_variavel(self, monkeypatch):
        monkeypatch.delenv("LLM_PROVEDOR", raising=False)
        assert criar_cliente(Config.do_ambiente()) is None

    def test_provedor_e_modelo_do_ambiente(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVEDOR", "simulado")
        monkeypatch.setenv("LLM_MODELO", "claude-haiku-5-5")
        cfg = Config.do_ambiente()
        assert cfg.modelo == "claude-haiku-5-5" and cfg.precos() == (0.10, 0.50)
        assert isinstance(criar_cliente(cfg), ClienteSimulado)

    def test_provedor_desconhecido(self):
        with pytest.raises(ValueError):
            criar_cliente(Config(provedor="outro"))

    def test_env_nao_sobrescreve_ambiente(self, tmp_path, monkeypatch):
        (tmp_path / ".env").write_text("LLM_MODELO=do-arquivo\nLLM_ESFORCO=high\n", encoding="utf-8")
        monkeypatch.setenv("LLM_MODELO", "do-ambiente")
        monkeypatch.delenv("LLM_ESFORCO", raising=False)
        carregar_env(tmp_path / ".env")
        import os
        assert os.environ["LLM_MODELO"] == "do-ambiente" and os.environ["LLM_ESFORCO"] == "high"
        monkeypatch.delenv("LLM_ESFORCO")
