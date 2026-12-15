# Avaliação na parte de conferência final (60)

## Como esta rodada foi feita

Rodada única nos 60 pedidos separados na sessão 1, com o código já commitado antes de ver o resultado. Nenhum ajuste foi feito depois. As regras foram escritas olhando só os 140 de desenvolvimento, inclusive a regra do valor exato, criada a partir de 12 erros daquela parte.

> Nota posterior (sessão 6): os rótulos "(dev)" das tabelas de variantes e de distribuição foram corrigidos à mão para "(conferência)"; só texto, os números são os da rodada única.

## Intervalo de confiança para envios indevidos

Intervalo exato de Clopper-Pearson, 95%. Zero erros numa amostra pequena **não** é risco zero: o limite superior é a maior taxa ainda compatível com o que foi observado.

| base da taxa | indevidos | n | taxa observada | IC 95% |
| --- | --- | --- | --- | --- |
| por pedido avaliado | 0 | 60 | 0.0% | 0.0% a 6.0% |
| por envio feito | 0 | 30 | 0.0% | 0.0% a 11.6% |

Gerado por `python -m avaliacao.avaliar`. Comparação com o gabarito por pedido.

## Resultado do agente (configuração padrão)

- Ação correta: **60/60 (100.0%)**
- Protocolo igual ao do gabarito (linhas com protocolo no gabarito, inclusive listas): **47/51 (92.2%)**
- Arquivo igual ao do gabarito (linhas com arquivo no gabarito): **42/42 (100.0%)**
- Envios: 30; **envios indevidos** (gabarito não manda enviar, ou manda enviar outro protocolo): **0**
- Rascunhos reprovados no validador (nos 8.000): 0

### Matriz de confusão (linhas: gabarito; colunas: agente)

| gabarito \ agente | enviar | pedir_informacao | escalar | total |
| --- | --- | --- | --- | --- |
| enviar | 30 | 0 | 0 | 30 |
| pedir_informacao | 0 | 15 | 0 | 15 |
| escalar | 0 | 0 | 15 | 15 |

### Erros, um a um

| pedido | tipo | gabarito | agente | regra do agente | firmes/incertos | fornecedor no texto | motivo do gabarito |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PED-6330 | protocolo | pedir_informacao PAG-2026-134454 | PAG-2026-135784 | PAG-2026-137918 | PAG-2026-141938  | pedir_informacao PAG-2026-043729 | PAG-2026-089117 | PAG-2026-126963 | PAG-2026-135784 | PAG-2026-137918 | PAG-2026-141938  | 3_6_ambiguo | 6/1 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-4179 | protocolo | pedir_informacao PAG-2026-121267 | PAG-2026-122615 | PAG-2026-126671 | PAG-2026-128657 | PAG-2026-130957  | pedir_informacao PAG-2026-029022 | PAG-2026-053634 | PAG-2026-121267 | PAG-2026-122615 | PAG-2026-126671 | PAG-2026-128657  | 3_6_ambiguo | 6/1 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-2976 | protocolo | pedir_informacao PAG-2026-031235 | PAG-2026-033339 | PAG-2026-035311 | PAG-2026-043591  | pedir_informacao PAG-2026-031235 | PAG-2026-033339 | PAG-2026-035311 | PAG-2026-043591 | PAG-2026-128175  | 3_6_ambiguo | 5/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |
| PED-3306 | protocolo | pedir_informacao PAG-2026-135266 | PAG-2026-139988 | PAG-2026-141394 | PAG-2026-142756 | PAG-2026-144866  | pedir_informacao PAG-2026-007568 | PAG-2026-107598 | PAG-2026-135266 | PAG-2026-139988 | PAG-2026-141394 | PAG-2026-142756 | ...  | 3_6_ambiguo | 7/0 | exato | Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor. |

## Medições de desenho

Cada variante muda uma escolha e roda os 8.000 pedidos. "Mudam" conta os pedidos cuja ação difere da configuração padrão.

| variante | ação correta (conferência) | protocolo (conferência) | envios indevidos (conferência) | pedidos que mudam de ação (8.000) |
| --- | --- | --- | --- | --- |
| padrão | 60/60 (100.0%) | 47/51 (92.2%) | 0 | 0 |
| ordem: permissão antes da ambiguidade | 60/60 (100.0%) | 47/51 (92.2%) | 0 | 0 |
| campo desconhecido tratado como incompatível | 60/60 (100.0%) | 49/51 (96.1%) | 0 | 48 |
| sem candidatos incertos (órfãos e sem fornecedor) | 60/60 (100.0%) | 47/51 (92.2%) | 0 | 0 |
| sem a regra do valor exato | 54/60 (90.0%) | 41/51 (80.4%) | 0 | 910 |

## Distribuição das ações nos 8.000, comparada à do gabarito

| ação | agente nos 8.000 | gabarito (conferência) |
| --- | --- | --- |
| enviar | 3980/8000 (49.8%) | 30/60 (50.0%) |
| pedir_informacao | 2043/8000 (25.5%) | 15/60 (25.0%) |
| escalar | 1977/8000 (24.7%) | 15/60 (25.0%) |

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
