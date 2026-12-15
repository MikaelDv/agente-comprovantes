# Custo

Números marcados com **[plano B]** dependem da rodada real do LLM, que ainda não foi feita (falta
a chave). Ao rodar `python -m avaliacao.redacao_livre --com-llm`, o relatório
`resultados/redacao_livre_llm_anthropic.md` traz os tokens e o custo medidos, que substituem as
hipóteses abaixo.

## 1. Custo do exercício até aqui

### Ferramentas de IA no desenvolvimento
- **Ferramenta:** Claude Code. O modelo principal foi Claude Opus 5.5, e Claude Fable 5.2
  respondeu em parte das mensagens. O uso de cada sessão está no log (`docs/log-uso-ia.md`).
- **Consumo registrado localmente:** 195 respostas, com 0,35 milhão de tokens de saída, 0,97
  milhão de tokens gravados em cache e 31,1 milhões lidos do cache.
  - O registro local cobre 12 a 15/12/2026. Se houve sessões antes disso, não estão contadas.
- **Equivalente em preço de API: cerca de US$ 27,50.** São US$ 21,25 de Opus 5.5 e US$ 6,23 de
  Fable 5.2, a US$ 4/20 e 8/40 por milhão de tokens de entrada/saída, com escrita em cache a 1,25×
  e leitura a 0,1× do preço de entrada.
  - O custo efetivo depende do plano do Claude Code usado. Numa assinatura, o valor marginal pode
    ser zero.
  - Quase todo o volume é leitura de cache, porque o contexto de trabalho é reenviado a cada passo.

### Execução do pipeline
| Etapa | Tempo (8.000 pedidos, notebook com 16 núcleos) | Custo de LLM |
| --- | --- | --- |
| Leitura e consolidação dos 150.000 registros | cerca de 15 s | US$ 0 |
| Agente (extração, busca, regras, resposta, validador) | cerca de 8 s | US$ 0 |
| Avaliação com as 4 variantes de desenho (5 rodadas do agente) | cerca de 37 s | US$ 0 |
| Plano B nos 8.000 originais | — | US$ 0: o gatilho dispara em 0 pedidos |

O caminho padrão não faz nenhuma chamada paga. O custo de executar é só o de computação, menos de
3 ms por pedido.

## 2. Estrutura da projeção em produção

```
custo mensal = V × (c_det + g × c_llm) + V × (e + p) × c_humano
```

| Termo | Significado | Valor | Origem |
| --- | --- | --- | --- |
| V | Pedidos por mês | 8.000 (o volume da base em novembro) | Base; trocar pelo volume real |
| c_det | Custo de computação por pedido no caminho determinístico | menos de US$ 0,0001 | Medido (8 s para 8.000) |
| g | Fração de pedidos que aciona o LLM | 0% na base; 62,5% (25 de 40) no conjunto sintético | Medido; **[plano B]** em tráfego real fica entre os dois |
| c_llm | Custo por chamada: t_ent × p_ent + t_saí × p_saí | **[plano B]** | Tokens medidos na rodada real |
| e, p | Fração escalada e fração com pedido de informação | 24,7% e 25,5% | Medido nos 8.000 |
| c_humano | Custo de tratar um pedido escalado ou respondido | — | A definir com a operação |

### c_llm até a rodada real **[plano B]**
A conta abaixo é ilustrativa: supõe cerca de 800 tokens de entrada (instrução, esquema e pedido) e
300 de saída (JSON mais o raciocínio do modelo, com esforço `low`).

| Modelo (`LLM_MODELO`) | Preço entrada/saída por milhão de tokens | c_llm suposto | Por mil chamadas |
| --- | --- | --- | --- |
| `claude-opus-5-5` (padrão) | US$ 4 / 20 | US$ 0,0092 | US$ 9,20 |
| `claude-sonnet-5-5` | US$ 2 / 10 | US$ 0,0046 | US$ 4,60 |
| `claude-haiku-5-5` | US$ 0,10 / 0,50 | US$ 0,00023 | US$ 0,23 |

- Com g = 0 (tráfego igual ao da base), o LLM não custa nada em qualquer modelo.
- Com g = 62,5%, o pior caso medido, e o modelo padrão: cerca de US$ 46 por mês para 8.000 pedidos,
  pelo c_llm suposto.
- A escolha do modelo é sua. O padrão segue a orientação de usar o modelo mais capaz. Trocar por
  um mais barato exige comparar a taxa de recuperação no mesmo conjunto.

### O que domina o custo
Com o caminho determinístico, o custo de máquina é irrelevante. O que pesa é o trabalho humano
nos 50% de pedidos que não terminam em envio automático: 24,7% escalados e 25,5% com pergunta ao
solicitante. Uma estimativa de produção deve medir esse tempo antes de otimizar o LLM.
