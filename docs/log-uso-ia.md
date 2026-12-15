# Log de uso de IA

Uma entrada por sessão: ferramenta, data, prompt, o que a IA produziu e o que o candidato aceitou
ou rejeitou. A coluna "Decisão do candidato" é preenchida por mim, não pela IA.

---

## Entrada nº 1: preparação do repositório e exploração da base

- **Ferramenta:** Claude Code (CLI), modelo Claude (família Claude 5), em modo agente com acesso ao
  terminal local
- **Data:** 2026-12-12
- **Objetivo:** preparar o repositório, explorar a base com scripts e sair com um plano. Sem
  implementar o agente.

### Prompt (íntegra)

```text
Vou desenvolver a solução de um case de processo seletivo (Trainee Next AI, grupo OLX).
Nesta primeira sessão quero apenas preparar o repositório, explorar a base e sair com
um plano. Não implemente o agente ainda.

## Contexto do problema
Áreas internas pedem ao time financeiro comprovantes de pagamentos já feitos. Os pedidos
chegam em texto livre (CSV, Slack, e-mail), muitas vezes sem data ou valor. Preciso de um
agente que, para cada pedido, decida entre enviar, pedir_informacao ou escalar, seguindo
a política de 6 regras da base. Enviar comprovante a quem não tem permissão é o erro mais
grave: na dúvida, o desenho deve errar para o lado seguro.

## Base
Está em <caminho-local>/base_candidato. Copie para data/raw/ neste projeto, sem
alterar a origem, e trabalhe só sobre a cópia. Comece lendo, nesta ordem, README.md,
politica_atendimento.md e dicionario_layouts.md: eles são a fonte da verdade.
- comprovantes/xml (100 arquivos, layouts v1 e v2, às vezes no mesmo arquivo),
  comprovantes/txt (50 arquivos; delimitado por ";", por "|" ou largura fixa de 103),
  comprovantes/excel (25 arquivos, várias abas, cabeçalho em posição e nomes variáveis);
  150.000 registros no total;
- pedidos/pedidos.csv (3.000), pedidos/slack_export.json (3.000), pedidos/emails/*.eml (2.000);
- centros_de_custo.xlsx (centros de custo e área dona, fornecedores, solicitantes);
- treino/respostas_treino.csv: gabarito de 200 pedidos
  (id_pedido, acao, protocolo, arquivo, motivo).
O nome do arquivo não indica o layout nem o conteúdo: detecte pelo conteúdo. Há arquivos
fora de UTF-8 e registros que fogem do dicionário.

## Pontos da política que não posso errar
- Folha (CC-RH-02) só para RH ou Finanças; qualquer outra área, escalar.
- Só envia para solicitante da área dona do centro de custo; se o comprovante não traz
  centro de custo, vale o padrão do fornecedor (aba fornecedores).
- Mesmo protocolo = mesmo pagamento; entre vias vale a 2ª, e o arquivo informado é o dela.
  Pagamentos diferentes possíveis = perguntar data ou valor.
- Nenhum registro correspondente = escalar, sem aproximar.
- Resposta com até 5 linhas, sem conta completa (no máximo 4 últimos dígitos) e sem
  código de barras.

## Entregáveis que o repositório precisa ter ao final
README (rodar do zero, escopo, fora de escopo, onde colocar a base); pastas separadas para
dados, processamento, agente, testes e resultados; decisões de arquitetura (alternativas
descartadas e pontos de humano no circuito); testes automatizados de leitura e
processamento dos formatos; relatório de qualidade de dados (defeito, tratamento, o que foi
sinalizado ou descartado); predicoes.csv; log de uso de IA; estimativa de custo (do
exercício e projeção em produção).

## Pendências a registrar, não a resolver sozinho
- Nomes das colunas do predicoes.csv: a página do case pede Id_pedido, acao, Protocolo,
  Arquivo, Justificativa, resposta_rascunho; o gabarito usa id_pedido, acao, protocolo,
  arquivo, motivo. Vou confirmar com a organização.
- A página fala em predições para os 7.800 pedidos sem gabarito; o README da base manda
  processar os 8.000. Até eu confirmar, planeje para os 8.000.

## Restrições
- Repositório público: nunca versionar a base, chaves, tokens ou dados pessoais.
  data/ entra no .gitignore antes do primeiro commit.
- Python. Prefira o caminho determinístico (parsing, normalização, busca, regras de
  permissão em código) e reserve LLM para onde o texto livre realmente exigir; custo e
  reprodutibilidade contam na avaliação.
- As regras de permissão devem ser código testável, não instrução de prompt.
- Os 200 pedidos rotulados são meu único conjunto de validação: não ajuste regras caso a
  caso a ponto de decorá-los; separe uma parte para conferência final.

## O que fazer agora
1. git init, .gitignore, estrutura de pastas, cópia da base e README esqueleto.
2. Criar docs/log-uso-ia.md e registrar este prompt como entrada nº 1 (ferramenta, data,
   prompt, o que foi aceito ou rejeitado). Mantenha o log atualizado a cada sessão.
3. Explorar a base com scripts, não com suposições, e me relatar com números:
   - layout real de cada arquivo de comprovante frente ao dicionário, e os defeitos
     encontrados (encoding, datas, valores, CNPJ, protocolos fora do padrão, duplicatas,
     vias, centro de custo ausente, abas e cabeçalhos irregulares), com contagem e exemplo;
   - os três canais de pedido: campos disponíveis, como identificar o solicitante e a
     área, e se a área declarada no pedido bate com a aba solicitantes;
   - no gabarito: distribuição das ações, os valores distintos de motivo com suas
     contagens, e o que nos pedidos e nos dados distingue cada ação.
4. Iniciar docs/qualidade-dados.md com os achados do item 3.
5. Propor a arquitetura e um plano em etapas, com alternativas e trade-offs, e como vamos
   medir: acurácia por ação, acerto de protocolo e arquivo e, em separado, a contagem de
   envios indevidos. Pare aqui e aguarde minha aprovação antes de implementar.

Diga claramente o que você verificou nos dados e o que é hipótese.
```

### O que a IA produziu
- `git init` na branch `main`; `.gitignore` com `data/`, `.env*`, chaves e `.venv/`, conferido
  com `git check-ignore`; estrutura de pastas; cópia da base para `data/raw/` (2.182 arquivos;
  a origem não foi alterada); `README.md` esqueleto; `requirements.txt`. **Nenhum commit foi feito.**
- Scripts de exploração em `scripts/exploracao/`: carga tolerante dos 150.000 registros, medição
  de defeitos por campo, perfil dos canais de pedido, censo dos textos e cruzamento com o gabarito.
- `src/avaliacao/particao.py`: partição determinística e estratificada do gabarito em 140
  pedidos de desenvolvimento e 60 de conferência final, **congelada antes de qualquer regra**.
  Na exploração, só a parte de desenvolvimento foi cruzada com os dados; da conferência, só as
  contagens por ação e por motivo foram vistas.
- `docs/qualidade-dados.md` com os achados medidos, separando o que é verificado do que é hipótese.
- Proposta de arquitetura e plano em etapas, na resposta da sessão, para aprovação.

### Decisão do candidato
_A preencher: o que foi aceito, rejeitado ou corrigido._

---

## Entrada nº 2: etapas 1 e 2 (leitores, consolidação e testes)

- **Ferramenta:** Claude Code (CLI), modelo Claude (família Claude 5), em modo agente com acesso ao
  terminal local
- **Data:** 2026-12-12
- **Objetivo:** implementar leitura, normalização e consolidação com testes, e parar antes da etapa 3.

### Prompt (íntegra)

```text
Plano aprovado, com os ajustes abaixo. Pode implementar as etapas 1 e 2 (leitores,
consolidação e testes) e parar para me mostrar os resultados antes da etapa 3.

Decisões:
2. Ano errado: tratar como data desconhecida e sinalizar. Aprovado.
3. Cópias de 1ª via: regra aprovada (registro mais completo, depois ordem de leitura).
   Mas explique a diferença entre os 1.338 protocolos com duas cópias de 1ª via e os 901
   "em arquivos diferentes".
4. Protocolos em pedir_informacao: seguir o formato do gabarito. Aprovado.
5. Erro de grafia: aprovado. Valor aproximado aceita só o intervalo de arredondamento
   expresso no pedido ("uns R$ 12,6 mil" = 12.550 a 12.650); valor exato exige igualdade.

Ajustes ao plano:
- Meça, nos 140, o que o gabarito faz quando o pedido é ambíguo e nenhum candidato
  pertence à área do solicitante. A ordem das regras sai dessa medição.
- A resposta de pedir_informacao nunca lista datas, valores ou protocolos dos candidatos
  no texto ao solicitante; só diz o que falta. Inclua isso no validador.
- Conte quantos pedidos mudam de ação por tratar campo desconhecido como compatível.
- Inclua na avaliação a distribuição das ações nos 8.000, comparada à do gabarito.
- Implemente o plano B com LLM como componente opcional e meça cobertura, acerto e custo,
  mesmo que atue em poucos pedidos; preciso desses números para a estimativa de custo.

Antes do primeiro commit: mostre o git config user.name e user.email para eu confirmar,
troque no log de IA o caminho local da base por um caminho genérico, e confirme que
docs/qualidade-dados.md traz só exemplos pontuais. Depois disso, pode commitar o que
está pronto, sem data/, e registrar este prompt como entrada nº 2 do log.
```

### O que a IA produziu
- `src/processamento/`: detecção de formato e encoding pelo conteúdo; normalização campo a campo
  com flags; leitores tolerantes de XML (v1/v2/misto), TXT (`;`, `|`, fixo, com recuperação de
  linhas irregulares) e Excel (cabeçalho por vocabulário); leitura do cadastro; leitura dos três
  canais de pedido com identificação pelo cadastro; consolidação por protocolo (2ª via, depois
  completude, depois ordem de leitura) com órfãos mantidos; `pipeline.py` que grava os
  intermediários em `data/interim/` (fora do git) e o resumo de contagens em `resultados/`.
- `tests/`: 135 testes (unitários com dados inventados e integração com a base real), todos passando.
- `docs/qualidade-dados.md` §10 com o tratamento aplicado; README com instruções de execução.
- No log, o caminho local da base foi trocado por `<caminho-local>`. No relatório de qualidade,
  o único nome de pessoa usado como exemplo foi substituído por um exemplo de caractere.
- Ficaram para as etapas seguintes, conforme pedido: medição da ordem das regras nos 140,
  validador de pedir_informacao, contagem do efeito de "campo desconhecido = compatível",
  distribuição das ações nos 8.000 e plano B com LLM.

### Decisão do candidato
_A preencher._

## Entrada nº 3: commits por assunto, respostas de verificação e etapa 3 (leitura dos pedidos)

### Prompt (íntegra)
```
Pode fazer o primeiro commit na main com essa identidade. Prefiro que sejam commits
separados por assunto (estrutura e documentos; leitores e testes; consolidação), não um
só com os 36 arquivos.

Antes de commitar:
- Os testes de integração que leem data/raw/ devem ser pulados com mensagem clara quando
  a base não estiver presente, e o README deve explicar isso. Quem clonar o repositório
  sem a base precisa ver os testes unitários passando e nenhum erro.

Desempate das linhas com data e valor colados: aprovado. Mantenha a sinalização e
registre o caso no relatório de qualidade.

Dúvidas que quero respondidas antes da etapa 3:
1. "88/88 arquivos iguais": nos 140 de desenvolvimento espero cerca de 70 pedidos de
   enviar. O que compõe os 88? E a comparação partiu do protocolo do gabarito ou já é o
   resultado de ponta a ponta?
2. Recuperação de CNPJ (letra O, espaço, último dígito faltando): qual é a regra exata?
   Só aceito quando o que sobra aponta para um único CNPJ do cadastro e o nome do
   favorecido confere. Quantos registros foram recuperados por cada critério e quantos
   ficaram ambíguos?

Decisão 1 (centro de custo fora do cadastro): escalar, como já respondi. O que falta é a
verificação: algum dos 140 pedidos de desenvolvimento cai nesse caso? O que o gabarito faz?

Depois do commit e dessas respostas, siga para a etapa 3 (leitura dos pedidos, com
cobertura medida nos 8.000) e pare para me mostrar os resultados antes das regras de
decisão. Registre este prompt como entrada nº 3 do log.
```

### O que a IA produziu
- Testes de integração pulados com motivo explícito quando `data/raw/` não existe. Foi conferido
  numa cópia do repositório sem `data/`: 128 passaram, 7 foram pulados e nenhum deu erro. O README
  ganhou a seção "Testes sem a base".
- A pergunta 2 revelou que a regra de CNPJ não atendia ao critério pedido: CNPJ com letra `O` ou
  espaço não exigia confirmação pelo nome, e 76 CNPJs sem um dígito do meio eram identificados só
  pelo nome. A regra foi corrigida para "único CNPJ do cadastro + nome confere" nos três
  critérios, com testes. As contagens estão em `docs/qualidade-dados.md` §10.1. Os pagamentos sem
  fornecedor passaram de 52 para 124.
- Desempate por ano registrado em §10.2 do relatório.
- `scripts/verificacao/` com dois scripts que imprimem só contagens: `cnpj_recuperado.py` e
  `gabarito_dev.py` (este lê só a parte de desenvolvimento).
- Etapa 3: `src/agente/extracao.py` (extração determinística), `src/agente/ler_pedidos.py`
  (execução nos 8.000 e resumo de cobertura) e `tests/test_extracao.py`, com 26 testes. Total de
  164 testes passando. Resultados no relatório de qualidade, §11.
- Durante a etapa 3 a IA cometeu dois erros, e as medições os pegaram:
  - Meses por extenso não eram lidos.
  - O casamento por grafia aproximada aceitava nomes que não estão no cadastro.
  O segundo foi corrigido exigindo razão social completa, com sufixo.
- O plano B com LLM não foi implementado. Não há chave de API no ambiente, e a extração
  determinística não deixou nenhum pedido para ele. Ficou como pergunta ao candidato.

### Decisão do candidato
_A preencher._

## Entrada nº 4: correções na busca e etapas 4 a 6 (regras, respostas com validador, avaliação)

### Prompt (íntegra)
```
Pode commitar a etapa 3 na main. Não espere o plano B: siga para as etapas 4 a 6 (regras
de decisão, respostas com validador e avaliação nos 140 de desenvolvimento) e pare para
me mostrar os resultados antes de tocar nos 60 da conferência final.

CNPJ: regra aprovada, incluindo o dígito faltando no meio.

Duas correções antes das regras:
1. Os 124 pagamentos sem fornecedor identificado não podem sumir da busca. Trate como os
   registros sem protocolo: entram como candidatos possíveis pelo nome do favorecido,
   aumentam a dúvida, e nunca são enviados. Meça quantos pedidos mudam de ação com isso.
2. Nomes parciais ou sem sufixo (79 pedidos): quando o texto é compatível com mais de um
   fornecedor do cadastro, a busca considera os pagamentos de todos eles. Se depois de
   data e valor sobrar mais de um pagamento, é pedir_informacao. Diga quantos desses 79
   são compatíveis com mais de um fornecedor.

Na etapa 4, continuam valendo as medições já pedidas: ordem das regras nos 140, quantos
pedidos mudam de ação por campo desconhecido tratado como compatível, e a distribuição
das ações nos 8.000 comparada à do gabarito. No relatório, mostre a matriz de confusão,
o acerto de protocolo e arquivo, a contagem de envios indevidos e a lista dos erros um a
um, com o motivo.

Plano B com LLM: fica para depois da etapa 6, e muda o desenho do teste. Rodar forçado
nos 140 mede pouco, porque as regras já resolvem essas frases. Quero um conjunto de
redação livre: cerca de 60 pedidos do desenvolvimento reescritos com outras palavras,
mantendo fornecedor, data e valor (eu escrevo parte deles à mão; os demais podem ser
gerados e ficam marcados como sintéticos). Medir: quantos a extração determinística deixa
de entender, quantos o LLM recupera, e o custo por mil pedidos. Salvaguardas: o trecho
apontado pelo LLM precisa existir literalmente no texto, e falha do LLM vira escalar.
Deixe o provedor configurável por variável de ambiente; eu aviso quando a chave estiver
no .env.

Registre este prompt como entrada nº 4 do log.
```

### O que a IA produziu
- `src/agente/busca.py`: candidatos firmes, com protocolo e fornecedor identificado entre todos
  os fornecedores compatíveis com o texto. Candidatos incertos: órfãos e pagamentos sem
  fornecedor, que entram pelo nome do favorecido. Os incertos aumentam a dúvida e nunca são
  enviados.
- `src/agente/regras.py`: as regras 1 a 6 e a decisão 1 em código, com a ordem alternativa
  disponível para medição.
- `src/agente/resposta.py`: rascunho com modelos fixos e o validador. A reprovação no validador
  vira escalar genérico.
- `src/agente/agente.py`: execução de ponta a ponta.
- `src/avaliacao/avaliar.py`: gera o `predicoes.csv` e o `resultados/avaliacao_dev.md`, com as
  medições pedidas.
- `tests/test_decisao.py`: 23 testes. No total, 187 passam.
- A primeira avaliação deu 128/140. Os 12 erros eram todos do mesmo tipo: o pedido traz valor
  exato, um pagamento bate e os demais candidatos não têm valor registrado. A IA propôs a regra
  geral "valor exato confirmado prevalece sobre valor desconhecido" e o resultado foi a 140/140.
  É uma regra derivada dos erros do desenvolvimento; a conferência final dirá se ela generaliza.
- A IA também identificou, sem rótulo, um risco de envio indevido: um candidato único que só era
  compatível porque a data não estava registrada. Era o caso dos pedidos com "ontem", em que
  nenhum pagamento é de novembro. Foi criada a regra "enviar exige ao menos um campo citado
  confirmado por valor registrado", que tirou 34 envios nos 8.000 sem mudar o resultado no
  desenvolvimento.

### Decisão do candidato
_A preencher._

## Entrada nº 5 — Riscos das regras, commit das etapas 4 a 6 e conferência final

### Prompt
```
Aprovo as duas regras (valor exato prevalece sobre valor desconhecido; enviar exige ao
menos um campo citado confirmado).

Antes da conferência final, nesta ordem:
1. Meça o risco da regra do valor exato: quantos pares de pagamentos distintos do mesmo
   fornecedor têm o mesmo valor ao centavo, e em quantos dos 719 envios novos o
   fornecedor tem algum par assim. Registre nas decisões de arquitetura.
2. Conte, nos 8.000, os pedidos que hoje viram pedir_informacao apenas porque há um
   candidato de data desconhecida, quando outro pagamento bate com o dia exato citado.
   Não crie regra para isso; registre como limitação conhecida, com a contagem.
3. Faça o commit das etapas 4 a 6 na main, incluindo resultados/predicoes.csv e
   resultados/avaliacao_dev.md. No texto da avaliação, deixe explícito que os 140/140
   vieram depois de uma regra criada a partir de 12 erros do próprio conjunto (128/140
   na primeira rodada).

Só depois do commit, rode uma única vez a avaliação nos 60 da conferência final e faça
um commit separado com o resultado. Regras para essa rodada:
- nenhum ajuste de código depois de ver o resultado, nesta sessão;
- relate a matriz de confusão, o acerto de protocolo e arquivo, os envios indevidos e
  cada erro com o motivo;
- junto do resultado, informe o intervalo de confiança para a taxa de envios indevidos
  com 60 amostras, para eu não apresentar "zero em 60" como risco zero.

Pare depois disso e me mostre o resultado. Registre este prompt como entrada nº 5 do log.
```

### O que a IA produziu
- `scripts/verificacao/riscos_regras.py` (saída em `resultados/riscos_regras.json`):
  - Regra do valor exato: 181 pares de pagamentos distintos do mesmo fornecedor têm o mesmo valor
    ao centavo, em 39 fornecedores. Dos 719 envios novos, 52 são de fornecedor com algum par assim.
    Envios errados esperados: cerca de 0,01.
  - Limitação da data desconhecida: 20 pedidos nos 8.000, nenhum na parte dev. Sem regra nova.
- `docs/arquitetura.md`: decisões D1 a D8 e a limitação L1.
- `resultados/avaliacao_dev.md`: nova seção "Origem do resultado" (128/140 na primeira rodada,
  140/140 depois da regra tirada de 12 erros do próprio conjunto) e o intervalo de confiança de
  Clopper-Pearson para envios indevidos, também usado no relatório da conferência.
- Commit das etapas 4 a 6 (`8489558`), depois rodada única na conferência final, com commit
  separado. Nenhum código foi alterado depois de ver o resultado.
- Conferência final (`resultados/avaliacao_conferencia.md`):
  - ações 60/60, protocolos 47/51, arquivos 42/42;
  - 30 envios, 0 indevidos; IC 95% de 0% a 6,0% por pedido e de 0% a 11,6% por envio;
  - os 4 erros são listas de pedir_informacao, pelas mesmas causas do dev: candidatos de data
    desconhecida que o gabarito não lista (os 4 pedidos) e registros sem protocolo cujo protocolo
    verdadeiro o gabarito conhece (PED-4179 e PED-6330);
  - o relatório da conferência traz rótulos "(dev)" e "gabarito (parte dev)" nas tabelas de
    variantes e de distribuição, embora os números sejam dos 60. É defeito de texto do gerador;
    não foi corrigido nesta sessão, pela regra de não mexer no código depois do resultado.

### Decisão do candidato
_A preencher._

## Entrada nº 6 — Documentos finais, conjunto de redação livre e plano B sem chamada real

### Prompt
```
Resultado da conferência final aceito. A partir de agora ajustes estão liberados de novo,
com uma condição: qualquer mudança que altere predições fica declarada como posterior à
conferência, e os números de 60/60 continuam sendo os reportados.

Nesta sessão, sem depender do LLM:
1. Corrija o rótulo "(dev)" no relatório da conferência (só texto) e anote no log que a
   correção veio depois.
2. Feche os documentos:
   - README final: como rodar do zero, onde colocar a base, o que foi implementado, o que
     ficou fora de escopo, resultados (dev e conferência, com o intervalo de confiança)
     e limitações conhecidas (L1 e as listas de candidatos com dados corrompidos).
   - docs/qualidade-dados.md: para cada defeito, a contagem, o tratamento aplicado e o
     que foi sinalizado ou descartado, em tabela.
   - docs/arquitetura.md: componentes, alternativas descartadas e pontos de humano no
     circuito, em texto curto que um avaliador leia em 5 minutos.
   - docs/custo.md: custo do exercício até aqui (ferramentas de IA usadas no
     desenvolvimento e custo de execução do pipeline) e a estrutura da projeção em
     produção, deixando marcados os números que dependem do plano B.
3. Prepare o conjunto de redação livre: gere em data/ (fora do git) uma planilha com 20
   pedidos do desenvolvimento, cobrindo as três ações e os três canais, com o texto
   original e uma coluna vazia para eu reescrever. Gere também os outros 40 reescritos
   por regra ou modelo, marcados como sintéticos. No repositório entram só os textos
   reescritos e os ids, não os originais.
4. Deixe o plano B implementado e testado com um cliente simulado, com provedor e modelo
   configuráveis por variável de ambiente, pronto para rodar quando a chave existir.

Faça commits separados por assunto e pare antes de qualquer chamada real a LLM.
Registre este prompt como entrada nº 6 do log.
```

### O que a IA produziu
- **Correção posterior à conferência (só texto):** o relatório da conferência trazia "(dev)" nas
  tabelas de variantes e de distribuição. O gerador (`src/avaliacao/avaliar.py`) passou a usar o
  nome da parte avaliada, e o `resultados/avaliacao_conferencia.md` foi corrigido à mão, com nota.
  A conferência não foi rodada de novo; números e predições não mudaram.
- **Conjunto de redação livre** (commit `e1bbcdc`):
  - 20 pedidos do dev, 2 por combinação de ação e canal mais 2 de enviar, numa planilha em
    `data/redacao_livre/` (fora do git), com o texto original e a coluna vazia;
  - 40 outros reescritos por regra, marcados como sintéticos, em `conjuntos/redacao_livre.csv`,
    só com id e texto reescrito.
- **Plano B** (commit `b215e1d`):
  - testado com cliente simulado, com provedor, modelo e esforço por variável de ambiente;
  - salvaguardas em código: trecho literal, conferência de dígitos, extenso e data, fornecedor só
    pelo cadastro;
  - falha do LLM vira escalar, e campo não conferido impede o envio;
  - sem o plano B, as predições dos 8.000 não mudam (conferido byte a byte).
- **Rodada só determinística do conjunto de redação livre:**
  - 22 de 40 pedidos com algum campo não entendido, todos detectados pelo gatilho;
  - 0 envios indevidos;
  - o gatilho dispara em 0 dos 8.000 pedidos originais.
- **Achado:** um valor seguido de vírgula (`100,00, por`) não é lido. Não ocorre nos 8.000;
  registrado como L4, sem correção.
- **Documentos finais:**
  - README;
  - `docs/qualidade-dados.md`, com o resumo por defeito em tabela;
  - `docs/arquitetura.md`, reescrito para leitura curta;
  - `docs/custo.md`, com a projeção e os números que dependem do plano B marcados.
  - O `resultados/avaliacao_dev.md` recebeu o mesmo ajuste de rótulo do gerador ("gabarito (dev)").
    Só texto.
- Nenhuma chamada real a LLM foi feita.

### Decisão do candidato
_A preencher._
