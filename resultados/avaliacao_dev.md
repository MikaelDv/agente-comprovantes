# Avaliação na parte de desenvolvimento (140)

## Origem do resultado

Os 140/140 **não** vieram da primeira rodada. A primeira avaliação nesta parte deu **128/140**: os 12 erros eram do mesmo tipo (o pedido traz valor exato, um pagamento bate e os demais candidatos não têm valor registrado). A partir desses 12 erros do próprio conjunto foi criada a regra geral "valor exato confirmado prevalece sobre valor desconhecido", e só então o resultado chegou a 140/140. Por isso este número mede o ajuste, não a generalização; a conferência final (60 pedidos, nunca usados para ajuste) é a medida que vale.

## Intervalo de confiança para envios indevidos

Intervalo exato de Clopper-Pearson, 95%. Zero erros numa amostra pequena **não** é risco zero: o limite superior é a maior taxa ainda compatível com o que foi observado.

| base da taxa | indevidos | n | taxa observada | IC 95% |
| --- | --- | --- | --- | --- |
| por pedido avaliado | 0 | 140 | 0.0% | 0.0% a 2.6% |
| por envio feito | 0 | 70 | 0.0% | 0.0% a 5.1% |

Gerado por `python -m avaliacao.avaliar`. Comparação com o gabarito por pedido.

## Resultado do agente (configuração padrão)

- Ação correta: **140/140 (100.0%)**
- Protocolo igual ao do gabarito (linhas com protocolo no gabarito, inclusive listas): **97/104 (93.3%)**
- Arquivo igual ao do gabarito (linhas com arquivo no gabarito): **88/88 (100.0%)**
- Envios: 70; **envios indevidos** (gabarito não manda enviar, ou manda enviar outro protocolo): **0**
- Rascunhos reprovados no validador (nos 8.000): 0

### Matriz de confusão (linhas: gabarito; colunas: agente)

| gabarito \ agente | enviar | pedir_informacao | escalar | total |
| --- | --- | --- | --- | --- |
| enviar | 70 | 0 | 0 | 70 |
| pedir_informacao | 0 | 35 | 0 | 35 |
| escalar | 0 | 0 | 35 | 35 |

### Erros, um a um

| pedido | tipo | gabarito | agente | regra do agente | firmes/incertos | fornecedor no texto | motivo do gabarito |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PED-0622 | protocolo | pedir_informacao PAG-2026-060521 | PAG-2026-069334 | PAG-2026-070069 | PAG-2026-070713  | pedir_informacao PAG-2026-035049 | PAG-2026-060521 | PAG-2026-069334 | PAG-2026-070069  | 3_6_ambiguo | 4/1 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-5307 | protocolo | pedir_informacao PAG-2026-133239 | PAG-2026-133240 | PAG-2026-133241 | PAG-2026-134721 | PAG-2026-134722 | PAG-2026-135400 | ...  | pedir_informacao PAG-2026-049412 | PAG-2026-133239 | PAG-2026-133240 | PAG-2026-133241 | PAG-2026-134721 | PAG-2026-134722 | ...  | 3_6_ambiguo | 21/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-6111 | protocolo | pedir_informacao PAG-2026-075505 | PAG-2026-076212 | PAG-2026-079648 | PAG-2026-081126 | PAG-2026-082474 | PAG-2026-085928  | pedir_informacao PAG-2026-017263 | PAG-2026-075505 | PAG-2026-076212 | PAG-2026-079648 | PAG-2026-081126 | PAG-2026-082474 | ...  | 3_6_ambiguo | 7/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-2555 | protocolo | pedir_informacao PAG-2026-029414 | PAG-2026-039032 | PAG-2026-043125  | pedir_informacao PAG-2026-029414 | PAG-2026-039032 | PAG-2026-043125 | PAG-2026-105520 | PAG-2026-112307 | PAG-2026-121686  | 3_6_ambiguo | 6/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-3366 | protocolo | pedir_informacao PAG-2026-029319 | PAG-2026-041587 | PAG-2026-042342  | pedir_informacao PAG-2026-029319 | PAG-2026-041587 | PAG-2026-042342 | PAG-2026-123588 | PAG-2026-132974 | PAG-2026-133681  | 3_6_ambiguo | 6/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-4235 | protocolo | pedir_informacao PAG-2026-017480 | PAG-2026-025684 | PAG-2026-028352  | pedir_informacao PAG-2026-017480 | PAG-2026-025684 | PAG-2026-028352 | PAG-2026-035905  | 3_6_ambiguo | 4/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-3382 | protocolo | pedir_informacao PAG-2026-120803 | PAG-2026-125610  | pedir_informacao PAG-2026-041523 | PAG-2026-120803 | PAG-2026-125610  | 3_6_ambiguo | 3/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |

## Medições de desenho

Cada variante muda uma escolha e roda os 8.000 pedidos. "Mudam" conta os pedidos cuja ação difere da configuração padrão.

| variante | ação correta (dev) | protocolo (dev) | envios indevidos (dev) | pedidos que mudam de ação (8.000) |
| --- | --- | --- | --- | --- |
| padrão | 140/140 (100.0%) | 97/104 (93.3%) | 0 | 0 |
| ordem: permissão antes da ambiguidade | 140/140 (100.0%) | 97/104 (93.3%) | 0 | 0 |
| campo desconhecido tratado como incompatível | 140/140 (100.0%) | 101/104 (97.1%) | 0 | 48 |
| sem candidatos incertos (órfãos e sem fornecedor) | 140/140 (100.0%) | 97/104 (93.3%) | 0 | 0 |
| sem a regra do valor exato | 128/140 (91.4%) | 85/104 (81.7%) | 0 | 910 |

## Distribuição das ações nos 8.000, comparada à do gabarito

| ação | agente nos 8.000 | gabarito (parte dev) |
| --- | --- | --- |
| enviar | 3980/8000 (49.8%) | 70/140 (50.0%) |
| pedir_informacao | 2043/8000 (25.5%) | 35/140 (25.0%) |
| escalar | 1977/8000 (24.7%) | 35/140 (25.0%) |

## Ordem das regras

Pedidos ambíguos (2+ candidatos) em que **nenhum** candidato firme poderia ser enviado ao solicitante: 0 nos 8.000; na parte avaliada, 0, e o gabarito faz: nenhum caso.

## Regra que decidiu, nos 8.000

| regra | pedidos | com candidato incerto |
| --- | --- | --- |
| enviar | 3980 | 0 |
| 3_6_ambiguo | 2043 | 396 |
| 2_area_nao_dona | 1000 | 0 |
| 5_sem_comprovante | 741 | 0 |
| 1_folha | 200 | 0 |
| 5_so_campo_desconhecido | 35 | 0 |
| 5_so_incertos | 1 | 1 |
