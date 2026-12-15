# Conjunto de redação livre

Pedidos: 40 (sintetico: 40), todos da parte de desenvolvimento. Referência: extração determinística do texto original.

## Extração determinística no texto reescrito

- Entendeu tudo: **18/40**; deixou de entender algum campo: **22/40**.
- Desses, o gatilho do plano B detecta 22; **0 passariam sem aviso** (leitura errada em silêncio).
- Pedidos que chamariam o LLM no conjunto: 25/40.

| campo | não entendido (determinístico) |
| --- | --- |
| fornecedor | 7 |
| folha | 5 |
| valor | 17 |
| data | 8 |
| forma | 3 |

| transformação (sintéticos) | pedidos | com algum campo não entendido |
| --- | --- | --- |
| dia_numerico | 2 | 2 |
| dia_por_extenso | 8 | 8 |
| folha_sinonimo | 5 | 5 |
| forma_mantida | 1 | 1 |
| forma_sinonimo | 5 | 5 |
| mencao_original | 5 | 2 |
| mes_mantido | 18 | 7 |
| nome_minusculo | 11 | 5 |
| nome_sem_ancora | 30 | 15 |
| valor_aproximado_por_extenso | 2 | 2 |
| valor_numerico | 7 | 5 |
| valor_por_extenso | 15 | 15 |

### Ação final só com o determinístico

- Ação igual ao gabarito: **25/40**; envios: 4; **envios indevidos: 0**

| pedido | origem | campos não entendidos | gatilho | gabarito | agente |
| --- | --- | --- | --- | --- | --- |
| PED-7092 | sintetico | data | numero_por_extenso | enviar | enviar (enviar) |
| PED-6000 | sintetico | fornecedor, folha, valor | fornecedor_ausente, numero_por_extenso, pista_folha_nao_lida | enviar | escalar (5_sem_comprovante) |
| PED-1858 | sintetico | fornecedor, valor, data | fornecedor_ausente, residuo_nao_explicado, numero_por_extenso | enviar | escalar (5_sem_comprovante) |
| PED-1120 | sintetico | valor, data | numero_por_extenso | escalar | pedir_informacao (3_6_ambiguo) |
| PED-6465 | sintetico | fornecedor, folha | fornecedor_ausente, pista_folha_nao_lida | escalar | escalar (5_sem_comprovante) |
| PED-1272 | sintetico | fornecedor, folha | fornecedor_ausente, pista_folha_nao_lida | enviar | escalar (5_sem_comprovante) |
| PED-1305 | sintetico | valor, data, forma | numero_por_extenso, pista_forma_nao_lida | enviar | pedir_informacao (3_6_ambiguo) |
| PED-6768 | sintetico | valor | numero_por_extenso | escalar | escalar (5_so_campo_desconhecido) |
| PED-6712 | sintetico | data | numero_por_extenso | enviar | enviar (enviar) |
| PED-0809 | sintetico | fornecedor, folha, valor | fornecedor_ausente, numero_por_extenso, pista_folha_nao_lida | enviar | escalar (5_sem_comprovante) |
| PED-4454 | sintetico | fornecedor, valor | fornecedor_ausente, residuo_nao_explicado, numero_por_extenso | enviar | escalar (5_sem_comprovante) |
| PED-3361 | sintetico | valor | numero_por_extenso | escalar | pedir_informacao (3_6_ambiguo) |
| PED-0522 | sintetico | valor | numero_por_extenso | escalar | escalar (5_sem_comprovante) |
| PED-3999 | sintetico | valor, data | numero_por_extenso | enviar | pedir_informacao (3_6_ambiguo) |
| PED-2169 | sintetico | valor | numero_por_extenso | enviar | pedir_informacao (3_6_ambiguo) |
| PED-2211 | sintetico | valor | numero_por_extenso | enviar | pedir_informacao (3_6_ambiguo) |
| PED-7971 | sintetico | valor, data, forma | numero_por_extenso, pista_forma_nao_lida | escalar | pedir_informacao (3_6_ambiguo) |
| PED-4600 | sintetico | valor, forma | numero_por_extenso, pista_forma_nao_lida | escalar | pedir_informacao (3_6_ambiguo) |
| PED-2006 | sintetico | fornecedor, folha, valor | fornecedor_ausente, numero_por_extenso, pista_folha_nao_lida | escalar | escalar (5_sem_comprovante) |
| PED-0882 | sintetico | valor | numero_por_extenso | enviar | pedir_informacao (3_6_ambiguo) |
| PED-5024 | sintetico | valor | numero_por_extenso | enviar | pedir_informacao (3_6_ambiguo) |
| PED-1402 | sintetico | data | numero_por_extenso | enviar | enviar (enviar) |

## Gatilho do plano B nos 8.000 pedidos originais (sem chamada)

Pedidos que chamariam o LLM: **0/8000** (0.00%). Motivos: nenhum.

## Plano B com LLM

Não rodado nesta execução (sem `--com-llm`).

