# Decisões de arquitetura

Cada decisão traz o contexto, a escolha, as alternativas consideradas e o que foi medido.
Números marcados como "8.000" vêm de rodar o agente em todos os pedidos (sem gabarito);
"dev" é a parte de desenvolvimento do gabarito (140 pedidos). A conferência final (60) não foi
usada para nenhuma decisão.

## Fluxo

```
pedido -> extração (regex + cadastro) -> busca de candidatos -> regras de decisão -> resposta (modelo fixo) -> validador
```

Tudo é determinístico: mesma entrada, mesma saída, custo zero por pedido. As regras de permissão
são código (`src/agente/regras.py`) e têm testes (`tests/test_decisao.py`); nenhuma depende de
instrução em prompt.

## D1. Caminho determinístico antes de LLM
- **Contexto:** os textos dos pedidos seguem poucos padrões; a extração lê 100% dos 8.000 sem
  resíduo (`docs/qualidade-dados.md` §11).
- **Escolha:** regex e busca no cadastro. LLM fica como plano B, só para redação livre, a ser
  medido num conjunto próprio.
- **Alternativa:** LLM em todos os pedidos. Custo por pedido, resultado não reprodutível e
  nenhum ganho medido nesta base.

## D2. Candidatos firmes e incertos
- **Escolha:** pagamento com protocolo e fornecedor identificado é candidato firme. Registros sem
  protocolo (órfãos) e pagamentos sem fornecedor identificado (entram pelo nome do favorecido) são
  incertos: contam para a ambiguidade e nunca são enviados.
- **Medido:** 397 pedidos têm candidato incerto nos 8.000; tirá-los muda 0 ações.

## D3. Campo desconhecido é compatível
- **Escolha:** se o pagamento não tem o campo que o pedido cita (data ilegível, valor ausente), o
  candidato continua na lista. Descartá-lo poderia fazer um pedido ambíguo parecer único.
- **Medido:** tratar como incompatível muda 48 ações nos 8.000 (25 de pedir_informacao para
  enviar) e acertaria 4 listas a mais no dev. Mantido o lado seguro.

## D4. Valor exato confirmado prevalece sobre valor desconhecido
- **Contexto:** a primeira avaliação no dev deu 128/140. Os 12 erros eram do mesmo tipo: o pedido
  traz o valor ao centavo, um pagamento bate e os demais candidatos não têm valor registrado.
- **Escolha:** quando o pedido traz valor exato e algum candidato firme tem esse valor registrado,
  saem os candidatos sem valor registrado. Aprovada pelo candidato na sessão 5. A regra foi tirada
  de erros do próprio dev, e a conferência final é que diz se ela generaliza.
- **Efeito nos 8.000:** muda 910 ações (719 de pedir_informacao para enviar, 191 de pedir_informacao
  para escalar).
- **Risco medido** (`scripts/verificacao/riscos_regras.py`, saída em `resultados/riscos_regras.json`):
  - O envio só erra se o pagamento verdadeiro for um dos candidatos sem valor e o que bateu for
    coincidência, isto é, outro pagamento do mesmo fornecedor com o mesmo valor ao centavo.
  - Pares de pagamentos distintos do mesmo fornecedor, com valor registrado: 28.716.617. Destes,
    **181** têm o mesmo valor ao centavo (q = 6,3 por milhão de pares).
  - Fornecedores com algum par assim: **39** de 1.823. Há 56 valores repetidos: 44 aparecem duas
    vezes, e o mais repetido aparece 12 vezes.
  - Dos 719 envios novos, **52** são de fornecedor com algum par de mesmo valor.
  - Em cada envio novo foram descartados de 1 a 19 candidatos sem valor (1 em 473 envios).
  - Envios errados esperados nos 719, pela fórmula P(erro) = d·q / (1 + d·q), com d candidatos
    descartados: **0,008** com q global e **0,01** com q de cada fornecedor.
- **Premissa:** o solicitante informa o valor certo. Um valor digitado errado que coincida com
  outro pagamento do mesmo fornecedor também levaria a um envio errado, com ou sem esta regra.

## D5. Enviar exige ao menos um campo citado confirmado
- **Contexto:** visto nas saídas, sem rótulo. Num pedido com "ontem" (novembro, sem nenhum
  pagamento no mês), o único candidato só passava no filtro porque estava sem data.
- **Escolha:** se tudo o que o pedido cita (valor, data) está desconhecido no único candidato,
  escalar. Aprovada na sessão 5.
- **Medido:** tira 34 envios nos 8.000 e não muda o dev.

## D6. Ordem das regras: ambiguidade antes da permissão
- **Medido:** nenhum pedido ambíguo tem todos os candidatos proibidos ao solicitante, nem no dev
  nem nos 8.000. A ordem não muda nenhuma ação nesta base.

## D7. Centro de custo fora do cadastro: escalar (decisão 1)
- Implementada e testada; não decide nenhum pedido nos 8.000 depois da D5.

## D8. Resposta por modelo fixo com validador
- **Escolha:** texto montado por modelo, sem LLM. O validador barra rascunho com mais de 5
  linhas, sequência de 5 ou mais dígitos, conta inteira ou código de barras, e protocolo, valor ou
  data em pedir_informacao e escalar. Rascunho reprovado vira escalar genérico.
- **Medido:** 0 reprovados nos 8.000.

## Limitações conhecidas

### L1. Candidato de data desconhecida torna ambíguo um pedido com dia exato
- **Situação:** o pedido cita o dia exato, um pagamento bate com esse dia e outro candidato do
  mesmo fornecedor não tem data registrada. Pela D3, o pedido vira pedir_informacao.
- **Contagem nos 8.000:** **20 pedidos** em que o único motivo da ambiguidade é um candidato de
  data desconhecida (sempre um só). Nos 20, o candidato confirmado seria enviado se fosse o
  único. Nenhum deles está na parte dev do gabarito.
- **Decisão:** sem regra nova, por decisão do candidato. Perguntar custa uma troca de mensagens;
  enviar sem confirmar a data arriscaria mandar o comprovante errado.
