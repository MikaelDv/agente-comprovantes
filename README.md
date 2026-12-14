# Agente de comprovantes de pagamento

Solução para o case Trainee Next AI (grupo OLX). Para cada pedido de comprovante (CSV, Slack,
e-mail), o agente decide entre **enviar**, **pedir_informacao** ou **escalar**, seguindo a
política de 6 regras da base. O desenho erra para o lado seguro: enviar a quem não tem permissão
é o erro mais grave.

> **Estado:** sessão 5. Etapas 1 a 6 implementadas e testadas: leitura e consolidação dos comprovantes, leitura dos pedidos, busca de candidatos, regras de decisão, resposta com validador e avaliação na parte de desenvolvimento do gabarito (`resultados/avaliacao_dev.md`). Conferência final (60) rodada uma única vez na sessão 5, sem ajuste depois (`resultados/avaliacao_conferencia.md`). O plano B com LLM ainda não foi implementado.

## Onde colocar a base
A base **não é versionada** (repositório público; `data/` está no `.gitignore`). Copie o conteúdo
de `base_candidato/` para `data/raw/`:

```
data/raw/
  README.md  politica_atendimento.md  dicionario_layouts.md  centros_de_custo.xlsx
  comprovantes/{xml,txt,excel}/
  pedidos/{pedidos.csv, slack_export.json, emails/}
  treino/respostas_treino.csv
```

## Rodar do zero
```bash
python -m venv .venv
.venv/Scripts/activate        # Windows; no Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# testes
python -m pytest -rs

# etapas 1 e 2: leitura + consolidação -> data/interim/*.csv e resultados/processamento_resumo.json
cd src && python -m processamento.pipeline --base ../data/raw --saida ../data/interim --resumo ../resultados/processamento_resumo.json && cd ..

# etapa 3: leitura do conteúdo dos pedidos -> data/interim/extracoes.csv e resultados/extracao_cobertura.json
cd src && python -m agente.ler_pedidos --base ../data/raw --saida ../data/interim --resumo ../resultados/extracao_cobertura.json && cd ..

# exploração (sessão 1, opcional):
python scripts/exploracao/carregar_bruto.py      data/raw data/interim/registros_brutos.pkl
python scripts/exploracao/explorar_defeitos.py   data/interim/registros_brutos.pkl data/raw
python scripts/exploracao/explorar_pedidos.py    data/raw data/interim/pedidos.pkl
python scripts/exploracao/explorar_textos.py     data/interim/pedidos.pkl data/raw
python scripts/exploracao/explorar_gabarito.py

# verificações pontuais (imprimem só contagens):
PYTHONPATH=src python scripts/verificacao/cnpj_recuperado.py data/raw
PYTHONPATH=src python scripts/verificacao/gabarito_dev.py data/interim   # só a parte de desenvolvimento
PYTHONPATH=src python scripts/verificacao/extracao_dev.py data/raw data/interim   # idem
PYTHONPATH=src python scripts/verificacao/riscos_regras.py data/raw data/interim resultados/riscos_regras.json
```
```bash
# etapas 4 a 6: agente nos 8.000 -> resultados/predicoes.csv; avaliação na parte de desenvolvimento
cd src && python -m avaliacao.avaliar --base ../data/raw --interim ../data/interim --resultados ../resultados && cd ..
# (só gera o predicoes.csv, sem avaliar: python -m agente.agente)
# conferência final (60), rodada uma única vez: acrescentar --conferencia -> resultados/avaliacao_conferencia.md
```

### Testes sem a base
Os testes unitários usam só dados inventados dentro de `tests/` e rodam em qualquer clone.
Os testes de integração (`tests/test_base_real.py`) leem a base real em `data/raw/`, que não é
versionada: sem ela, são **pulados** (status `SKIPPED`, não erro), e `-rs` mostra o motivo
("base real ausente em data/raw/ ..."). Com a base copiada, eles rodam automaticamente.

## Estrutura
| Pasta | Conteúdo |
| --- | --- |
| `data/` | Base bruta (`raw/`) e intermediários (`interim/`). **Fora do git.** |
| `src/processamento/` | Leitura e normalização dos comprovantes (XML, TXT, Excel) e dos pedidos |
| `src/agente/` | Extração do pedido, busca de candidatos, regras de permissão, resposta |
| `src/avaliacao/` | Partição fixa do gabarito e métricas |
| `tests/` | Testes automatizados |
| `resultados/` | `predicoes.csv` e relatórios de avaliação |
| `scripts/exploracao/` | Scripts da exploração inicial (sessão 1) |
| `docs/` | Qualidade de dados, arquitetura, log de uso de IA, custo |

## Escopo
_A preencher._ Previsto: processar os 8.000 pedidos, gerar `predicoes.csv` e medir no gabarito.

## Fora de escopo
_A preencher._

## Documentos
- [Qualidade de dados](docs/qualidade-dados.md)
- [Log de uso de IA](docs/log-uso-ia.md)
- [Decisões de arquitetura e limitações conhecidas](docs/arquitetura.md)
- Estimativa de custo: a criar

## Pendências com a organização
1. Nomes das colunas do `predicoes.csv`: a página do case diz `Id_pedido, acao, Protocolo, Arquivo,
   Justificativa, resposta_rascunho`; o gabarito usa `id_pedido, acao, protocolo, arquivo, motivo`.
2. Universo: a página fala em 7.800 pedidos sem gabarito, e o README da base manda processar os
   8.000. Até a confirmação, o plano considera os **8.000**.
