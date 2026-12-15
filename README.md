# Agente de comprovantes de pagamento

Solução para o case Trainee Next AI (grupo OLX). Para cada pedido de comprovante (CSV, Slack,
e-mail), o agente decide entre **enviar**, **pedir_informacao** ou **escalar**, seguindo a
política de 6 regras da base. O desenho erra para o lado seguro: enviar a quem não tem permissão
é o erro mais grave.

O caminho padrão é todo determinístico (parsing, normalização, busca e regras em código), não faz
chamada paga e dá a mesma saída a cada execução. Um plano B com LLM, para pedidos em redação
livre, está implementado e testado com cliente simulado; a rodada real aguarda a chave.

## Resultados

| Parte do gabarito | Ação certa | Protocolo | Arquivo | Envios | Envios indevidos | IC 95% dos indevidos |
| --- | --- | --- | --- | --- | --- | --- |
| Desenvolvimento (140) | 140/140 | 97/104 | 88/88 | 70 | 0 | 0% a 5,1% por envio |
| **Conferência final (60)** | **60/60** | **47/51** | **42/42** | **30** | **0** | **0% a 11,6% por envio** (0% a 6,0% por pedido) |

- **Os 60/60 são o número reportado.** A conferência foi separada na sessão 1 e rodada uma única
  vez, com o código já commitado. Nenhum ajuste veio depois do resultado: a única mudança
  posterior foi a correção de um rótulo de texto no relatório.
  - Ajustes posteriores que mudem predições ficam declarados como posteriores à conferência.
    Até aqui, nenhum mudou.
- **Os 140/140 do desenvolvimento vieram depois de um ajuste.** A primeira rodada deu 128/140, e
  uma regra geral foi criada a partir desses 12 erros do próprio conjunto (decisão D4 em
  `docs/arquitetura.md`).
- **"Zero em 60" não é risco zero.** Com 30 envios, o limite superior do intervalo exato
  (Clopper-Pearson) é 11,6%.
- **Os erros de protocolo** (7 no dev, 4 na conferência) são todos listas de pedir_informacao, com
  a ação certa (limitação L2).
- **Distribuição nos 8.000:** 49,8% enviar, 25,5% pedir_informacao, 24,7% escalar. O gabarito
  tem 50/25/25.
- **Validador:** 0 rascunhos reprovados nos 8.000.

Relatórios: `resultados/avaliacao_dev.md`, `resultados/avaliacao_conferencia.md`,
`resultados/redacao_livre.md`, `resultados/riscos_regras.json`. A saída completa está em
`resultados/predicoes.csv`.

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

# testes (sem a base, os de integração são pulados com o motivo)
python -m pytest -rs

cd src
# 1. leitura e consolidação dos comprovantes -> data/interim/ e resultados/processamento_resumo.json (~15 s)
python -m processamento.pipeline --base ../data/raw --saida ../data/interim --resumo ../resultados/processamento_resumo.json
# 2. agente nos 8.000 + avaliação no desenvolvimento -> resultados/predicoes.csv e avaliacao_dev.md (~40 s)
python -m avaliacao.avaliar --base ../data/raw --interim ../data/interim --resultados ../resultados
#    (só o predicoes.csv, sem avaliar: python -m agente.agente --base ../data/raw --interim ../data/interim)
#    (conferência final: --conferencia; já rodada, não repetir para ajustar)
# 3. conjunto de redação livre, só determinístico (nenhuma chamada a LLM)
python -m avaliacao.redacao_livre --base ../data/raw --interim ../data/interim --resultados ../resultados
cd ..
```

### Plano B com LLM (opcional)
```bash
pip install anthropic
cp .env.example .env          # preencha LLM_PROVEDOR=anthropic; credencial: ant auth login ou ANTHROPIC_API_KEY
cd src && python -m avaliacao.redacao_livre --base ../data/raw --interim ../data/interim --resultados ../resultados --com-llm
```
`LLM_PROVEDOR=simulado` testa o caminho sem chamada real. Modelo, esforço e preços também vêm do
ambiente (ver `.env.example` e `src/agente/planob.py`).

### Outros scripts
```bash
# leitura do conteúdo dos pedidos, com cobertura -> resultados/extracao_cobertura.json
cd src && python -m agente.ler_pedidos --base ../data/raw --saida ../data/interim --resumo ../resultados/extracao_cobertura.json && cd ..
# verificações (imprimem só contagens; as de gabarito leem só a parte de desenvolvimento)
PYTHONPATH=src python scripts/verificacao/cnpj_recuperado.py data/raw
PYTHONPATH=src python scripts/verificacao/gabarito_dev.py data/interim
PYTHONPATH=src python scripts/verificacao/extracao_dev.py data/raw data/interim
PYTHONPATH=src python scripts/verificacao/riscos_regras.py data/raw data/interim resultados/riscos_regras.json
# conjunto de redação livre: gerar (planilha em data/, fora do git) e importar as reescritas manuais
PYTHONPATH=src python scripts/redacao_livre/gerar_conjunto.py data/raw
PYTHONPATH=src python scripts/redacao_livre/importar_manuais.py data/redacao_livre/para_reescrever.xlsx
# exploração inicial (sessão 1): scripts/exploracao/
```

### Testes sem a base
Os testes unitários usam só dados inventados dentro de `tests/` e rodam em qualquer clone.
Os testes de integração (`tests/test_base_real.py`) leem a base real em `data/raw/`, que não é
versionada: sem ela, são **pulados** (status `SKIPPED`, não erro), e `-rs` mostra o motivo
("base real ausente em data/raw/ ..."). Com a base copiada, eles rodam automaticamente. Nenhum
teste faz chamada a LLM.

## O que foi implementado
- **Leitura dos 175 arquivos** (XML v1/v2, três layouts de TXT, Excel com cabeçalho variável)
  pelo conteúdo, tolerando os defeitos de formato. Cópias e vias são juntadas por protocolo, e
  cada defeito fica marcado no registro (`docs/qualidade-dados.md`).
- **Identificação do solicitante** pelo cadastro (e-mail ou id do Slack), nunca pelo texto.
- **Extração do pedido** por regex e índice do cadastro: fornecedor (exato, sem sufixo, parte do
  nome, erro de grafia, fora do cadastro, folha), valor exato ou aproximado, data (dia, mês,
  "ontem") e forma.
- **Busca** de candidatos firmes e incertos. Órfãos e pagamentos sem fornecedor aumentam a dúvida
  e nunca são enviados.
- **Regras 1 a 6** e as decisões aprovadas, em código testável (`src/agente/regras.py`).
- **Resposta por modelo fixo e validador:**
  - até 5 linhas;
  - nenhuma sequência longa de dígitos, conta só com os 4 últimos dígitos e sem código de barras;
  - nenhum dado de candidato em pedir_informacao ou escalar.
  - Rascunho reprovado vira escalar.
- **Avaliação:** partição fixa do gabarito, matriz de confusão, variantes de desenho, risco da regra
  do valor exato e intervalo de confiança.
- **Plano B:** LLM só quando a extração deixa texto sem ler.
  - O trecho apontado pelo LLM precisa existir literalmente no texto, e o valor lido é conferido
    em código.
  - Falha do LLM vira escalar, e campo não conferido impede o envio.
  - Provedor e modelo vêm de variável de ambiente.
- **Conjunto de redação livre:** 40 reescritas sintéticas de pedidos do dev já estão em
  `conjuntos/redacao_livre.csv`. Outros 20 aguardam a reescrita manual.
- **226 testes.**

## Fora de escopo
- **Enviar de fato** a resposta ou o arquivo. O agente produz a decisão e o rascunho
  (`resposta_rascunho`) para revisão.
- **Atendimento em conversa:** cada pedido é tratado isoladamente, sem histórico com o solicitante.
- **Inferir a área pelo texto ou pela assinatura:** a área vem sempre do cadastro.
- **Corrigir dados de origem** (ano trocado, valor redondo suspeito, CNPJ fora do cadastro): o
  defeito é marcado e tratado como desconhecido, nunca "consertado" por aproximação.
- **Rodada real do LLM:** aguarda a chave.
- **Reescritas manuais do conjunto de redação livre:** aguardam o candidato.

## Limitações conhecidas
Detalhes em `docs/arquitetura.md`.
- **L1.** Em 20 dos 8.000 pedidos (nenhum no gabarito), um candidato sem data registrada torna
  ambíguo um pedido que cita o dia exato, e outro pagamento bate com esse dia. O pedido vira
  pedir_informacao. Sem regra, por decisão do candidato.
- **L2. Listas de candidatos com dados corrompidos.** Em pedir_informacao, a lista difere da do
  gabarito em 7 de 104 protocolos no dev e 4 de 51 na conferência. O gabarito conhece a data
  verdadeira de pagamentos com data ilegível e o protocolo verdadeiro de registros sem protocolo.
  O agente lista todos os pagamentos de data desconhecida e não pode mostrar um protocolo que não
  existe nos arquivos.
- **L3.** A cobertura de 100% da extração reflete os moldes de frase desta base. No conjunto de
  redação livre, a extração deixa de entender algum campo em 22 de 40 pedidos. O gatilho do plano
  B detecta os 22, e nenhum vira envio indevido.
- **L4.** Um valor seguido de vírgula (`100,00, por`) não é lido. Isso não ocorre nos 8.000.

## Estrutura
| Pasta | Conteúdo |
| --- | --- |
| `data/` | Base bruta (`raw/`), intermediários (`interim/`) e planilha de reescrita. **Fora do git.** |
| `src/processamento/` | Leitura e normalização dos comprovantes e dos pedidos |
| `src/agente/` | Extração, busca, regras, resposta, validador e plano B |
| `src/avaliacao/` | Partição do gabarito, métricas, reescrita e conjunto de redação livre |
| `conjuntos/` | Conjunto de redação livre (só ids e textos reescritos) |
| `tests/` | Testes automatizados |
| `resultados/` | `predicoes.csv` e relatórios |
| `scripts/` | Exploração, verificações e geração do conjunto de redação livre |
| `docs/` | Qualidade de dados, arquitetura, custo e log de uso de IA |

## Documentos
- [Qualidade de dados](docs/qualidade-dados.md): cada defeito com contagem, tratamento e
  sinalização.
- [Arquitetura](docs/arquitetura.md): componentes, decisões, alternativas descartadas, humano no
  circuito e limitações.
- [Custo](docs/custo.md): custo do exercício e estrutura da projeção em produção.
- [Log de uso de IA](docs/log-uso-ia.md): os prompts de cada sessão, o que a IA produziu e o que
  decidi.

## Pendências com a organização
1. Nomes das colunas do `predicoes.csv`: a página do case diz `Id_pedido, acao, Protocolo, Arquivo,
   Justificativa, resposta_rascunho`; o gabarito usa `id_pedido, acao, protocolo, arquivo, motivo`.
   Uso `id_pedido, acao, protocolo, arquivo, justificativa, resposta_rascunho`, como no README da
   base.
2. Universo: a página fala em 7.800 pedidos sem gabarito, e o README da base manda processar os
   8.000. Até a confirmação, o plano considera os **8.000**.
