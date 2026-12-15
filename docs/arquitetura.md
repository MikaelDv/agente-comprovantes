# Arquitetura

Leitura de 5 minutos. Os números de "8.000" vêm de rodar o agente em todos os pedidos, sem
gabarito. "Dev" é a parte de desenvolvimento do gabarito (140 pedidos). A conferência final
(60 pedidos) foi rodada uma única vez, no fim, e não orientou nenhuma decisão.

## Fluxo

```
comprovantes (XML, TXT, Excel) --> leitura e consolidação --> pagamentos + órfãos
                                                                     |
pedido (CSV, Slack, e-mail) --> extração do texto --> busca de candidatos --> regras --> resposta --> validador
                                       |                                                  |
                         plano B (LLM), só se sobrar texto sem ler          escalar, se o rascunho
                                                                            ferir a política
```

Tudo é determinístico por padrão: mesma entrada, mesma saída, custo zero por pedido. As regras de
permissão são código com testes, e nenhuma depende de instrução em prompt.

## Componentes

| Componente | Código | O que faz |
| --- | --- | --- |
| Leitura e consolidação | `src/processamento/` | Lê os 175 arquivos pelo conteúdo, tolera os defeitos de formato, normaliza campos e junta cópias e vias por protocolo (regra 3). Gera 147.208 pagamentos e 951 órfãos, cada um com suas marcas de defeito |
| Identificação do solicitante | `processamento/pedidos.py` | Área sempre do cadastro, pela chave forte (e-mail ou id do Slack); nunca do texto |
| Extração do pedido | `agente/extracao.py` | Regex e índice do cadastro: fornecedor, valor (exato ou aproximado), data (dia, mês, "ontem"), forma e folha. Lê 100% dos 8.000 |
| Busca | `agente/busca.py` | Candidatos firmes (com protocolo e fornecedor identificado) e incertos (órfãos e pagamentos sem fornecedor, que nunca são enviados) |
| Regras | `agente/regras.py` | Regras 1 a 6 da política e as decisões aprovadas, em ordem fixa |
| Resposta e validador | `agente/resposta.py` | Texto por modelo fixo. O validador barra mais de 5 linhas, sequência de 5 ou mais dígitos, conta inteira, código de barras e dados de candidatos em pedir_informacao e escalar. Rascunho reprovado vira escalar |
| Plano B | `agente/planob.py` | LLM só para redação livre, com trecho literal conferido em código (ver abaixo) |
| Avaliação | `src/avaliacao/` | Partição fixa do gabarito, métricas, variantes de desenho e conjunto de redação livre |

## Decisões

- **D1. Determinístico antes de LLM.** Os textos seguem poucos moldes, e a extração lê todos os
  8.000. O LLM fica para redação livre, medida num conjunto próprio.
- **D2. Candidatos incertos entram na dúvida, nunca no envio.** Órfãos e pagamentos sem fornecedor
  aparecem em 397 pedidos; tirá-los não muda nenhuma ação, mas mantê-los é o lado seguro.
- **D3. Campo desconhecido é compatível.** Data ou valor ilegível não tira o pagamento da lista.
  Tratar como incompatível mudaria 48 ações nos 8.000, 25 delas para enviar.
- **D4. Valor exato confirmado prevalece sobre valor desconhecido.** Tirada de 12 erros do dev
  (128/140 na primeira rodada); a conferência deu 60/60 com ela. Muda 910 ações nos 8.000.
  - Risco: o envio só erra se o pagamento verdadeiro estiver sem valor e outro do mesmo fornecedor
    tiver, por coincidência, o mesmo valor ao centavo.
  - Medido (`resultados/riscos_regras.json`): 181 pares de mesmo valor em 28,7 milhões, em 39
    fornecedores. Dos 719 envios novos, 52 são desses fornecedores. Envios errados esperados:
    cerca de 0,01.
- **D5. Enviar exige ao menos um campo citado confirmado.** Um candidato único que só passa porque
  a data não está registrada é escalado. Tira 34 envios nos 8.000.
- **D6. Ambiguidade antes da permissão.** Nenhum pedido ambíguo tem todos os candidatos proibidos
  ao solicitante; a ordem não muda nenhuma ação nesta base.
- **D7. Centro de custo fora do cadastro: escalar.** A política só manda usar o padrão do
  fornecedor quando o CC falta.
- **D8. CNPJ corrigido ou incompleto só identifica com cadastro único e nome conferindo.** Sem
  isso, o fornecedor fica não identificado; o nome com erro nunca é aproximado.

## Plano B (LLM), com salvaguardas em código

- **Quando entra:** só se a extração deixar algo sem ler: fornecedor ausente, resto do texto com
  número ou nome próprio, número por extenso ou pista de forma ou folha não lida. Nos 8.000
  originais isso acontece em **0** pedidos. No conjunto de redação livre, em 25 de 40.
- **O que o LLM faz:** aponta trechos e lê valores. Não decide.
- **Salvaguardas, todas em código:**
  - o trecho precisa existir literalmente no texto;
  - números com dígitos são conferidos contra o trecho, e números por extenso são relidos por um
    leitor próprio;
  - a data é conferida contra o trecho;
  - o fornecedor passa pelo mesmo resolvedor do cadastro, e o LLM nunca escolhe CNPJ;
  - o que a extração já leu prevalece.
- **Falhas:** erro, recusa, JSON inválido ou contradição viram escalar. Campo que o código não
  consegue conferir impede o envio.
- **Configuração:** provedor, modelo e esforço por variável de ambiente (`.env.example`). Testado
  com cliente simulado; a rodada real aguarda a chave.

## Alternativas descartadas

| Alternativa | Por que não |
| --- | --- |
| LLM em todos os pedidos | Custo por pedido, saída não reprodutível e nenhum ganho medido: o determinístico lê 100% da base |
| LLM decidindo a permissão | A política exige regra testável; a decisão de envio não pode depender de prompt |
| Busca aproximada pelo nome do favorecido | 376 radicais têm várias razões sociais (`Vanguarda Tecnologia Ltda / S.A. / ME`); casar por semelhança enviaria o comprovante de outra empresa |
| Corrigir ano trocado para 2026 | Seria aproximar uma data; tratada como desconhecida |
| Descartar linhas irregulares | 156 protocolos só existem nessas linhas |
| Apagar órfãos | O gabarito lista um órfão como candidato; apagar faria pedidos ambíguos parecerem únicos |
| Campo desconhecido como incompatível | Mais 4 listas certas no dev, mas 25 envios a mais nos 8.000 sem confirmação |
| Regra para a limitação L1 | Recusada pelo candidato: perguntar custa uma mensagem; enviar sem data confirmada arrisca o comprovante errado |

## Humano no circuito

- **Escalar é a saída padrão da dúvida que perguntar não resolve:** solicitante fora do cadastro,
  nenhum comprovante, só candidato incerto, CC ausente sem padrão ou fora do cadastro, área não
  dona, folha para quem não é de RH ou Finanças, falha ou campo não conferido do plano B, e
  rascunho reprovado no validador. Nos 8.000 são 1.977 pedidos (24,7%).
- **pedir_informacao devolve a dúvida ao solicitante** sem expor candidatos: 2.043 pedidos (25,5%).
- **O rascunho é rascunho:** a resposta sai em `resposta_rascunho` para revisão antes do envio.
- **Decisões de política ficam com pessoas:** a decisão 1 (CC fora do cadastro), o desempate por
  ano e a recusa de regra para L1 foram decididas pelo candidato e estão no log
  (`docs/log-uso-ia.md`), não inferidas pelo código.

## Limitações conhecidas

- **L1. Candidato de data desconhecida torna ambíguo um pedido com dia exato.** São 20 pedidos nos
  8.000, nenhum no gabarito. Eles viram pedir_informacao, embora o pagamento confirmado fosse
  enviado se estivesse sozinho. Sem regra, por decisão do candidato.
- **L2. Listas de candidatos com dados corrompidos.** Em pedir_informacao, a lista difere do
  gabarito em 7 de 104 protocolos no dev e 4 de 51 na conferência. A ação está certa em todos. O
  gabarito conhece a data verdadeira de pagamentos que estão com data ilegível, e o protocolo
  verdadeiro de registros sem protocolo. O agente lista todos os de data desconhecida e não tem
  como mostrar um protocolo que não existe nos arquivos.
- **L3. A cobertura de 100% mede a aderência aos moldes desta base.** No conjunto de redação livre,
  a extração deixa de entender algum campo em 22 de 40 pedidos. O gatilho do plano B detecta
  todos os 22 e nenhum vira envio indevido, mas sem LLM eles terminam em pedir_informacao ou
  escalar.
- **L4. Valor seguido de vírgula** (`100,00, por`) não é lido pela regex de valor. Visto num teste
  com texto inventado; não ocorre nos 8.000, onde o resíduo fica vazio. Nesse caso o pedido cai no
  gatilho do plano B.
