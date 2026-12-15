# Relatório de qualidade de dados

A seção 0 é o resumo final: para cada defeito, a contagem, o tratamento aplicado e o que foi
sinalizado ou descartado. As contagens são **por registro lido** (150.000), salvo indicação, e
saem de `resultados/processamento_resumo.json`, regravado a cada `python -m processamento.pipeline`.
As seções 1 a 11 guardam o detalhe: o que foi medido na exploração (sessão 1), o tratamento
(sessão 2) e a leitura dos pedidos (sessão 3). Onde um número da exploração difere do resumo, vale
o resumo, que é o do parser final.

Legenda: **[V]** verificado com script sobre a base; **[H]** hipótese, não confirmada.

## 0. Resumo por defeito [V]

Nenhum registro de pagamento é descartado. Só saem linhas que não são pagamento (cabeçalho,
total, linha vazia, aba auxiliar). Todo defeito em registro vira uma marca (`flag`) que
acompanha o pagamento até a decisão.

### Arquivos e linhas

| Defeito | Contagem | Tratamento aplicado | Sinalizado / descartado |
| --- | ---: | --- | --- |
| Cabeçalho `;` (inicial e repetido no meio) | 29 linhas | Reconhecido e pulado | Descartado (não é registro) |
| Trailer `TOTAL` no TXT | 16 linhas | Pulado; serve de conferência da contagem | Descartado |
| Linha vazia no TXT | 98 | Pulada | Descartado |
| Linha `TOTAL` no Excel, soma deslocada de coluna | 32 | Pulada | Descartado |
| Aba `aux` oculta no Excel | 9 abas | Pulada (tabela de códigos, sem registros) | Descartado |
| TXT em cp1252 sem declaração | 8 arquivos | Decodificado por conteúdo | — |
| XML em UTF-8 que declara ISO-8859-1 | 5 arquivos | Declaração ignorada | — |
| XML com `&` sem escape | 422 | Parser tolerante, registro a registro | `xml_e_comercial_sem_escape` |
| XML com tag sem fechamento (`CC` 3, `tipo` 1, `Fav` 1, `protocolo` 1, `valor` 1) | 7 | Idem | `xml_sem_fechamento_*` |
| XML truncado no fim do arquivo | 3 | Campos inteiros aproveitados | `xml_registro_truncado`; 2 seguem como pagamento, 1 vira órfão |
| TXT `;` com dois campos colados | 93 | Separados quando há **uma única** divisão válida; 5 pelo desempate de ano (§10.2) | `txt_campos_colados_*`; 0 irrecuperáveis |
| TXT `\|` com delimitador duplicado | 68 | Campo vazio extra removido | `txt_delimitador_duplicado` |
| TXT de largura fixa truncado | 64 | Só campos inteiros aproveitados | `txt_linha_truncada`; os 64 viram órfãos (o protocolo fica no fim da linha) |
| Excel com cabeçalho em linhas 1 a 5, 3 vocabulários e 17 ordens de coluna | 25 arquivos | Cabeçalho localizado e colunas mapeadas por vocabulário | — |
| Excel com data e valor em vários tipos de célula | 34.226 datas e 24.260 valores fora do tipo nativo | Parser multi-formato | — |

### Campos dos registros

| Campo | Defeito | Contagem | Tratamento aplicado | Sinalizado / descartado |
| --- | --- | ---: | --- | --- |
| protocolo | Sem hífen (layout fixo) | 14.858 | Normalizado para `PAG-2026-NNNNNN` | `protocolo_sem_hifen` |
| | Ausente, vazio ou cortado | 951 | Registro **órfão**: entra na busca como candidato incerto (aumenta a dúvida) e nunca é enviado | `orfao_sem_protocolo` |
| data | Ausente | 1.207 | Data desconhecida; compatível na busca (decisão D3 da arquitetura) | `data_ausente` |
| | Impossível (`15/13/2026`, `2026-02-30`) | 578 | Data desconhecida | `data_impossivel` |
| | Ano diferente de 2026 (2016, 2027, 2062) | 464 | Data desconhecida (decisão da sessão 2: não corrigir para 2026) | `data_ano_suspeito` |
| valor | Ausente | 1.149 | Valor desconhecido; valor exato confirmado prevalece sobre ele (D4) | `valor_ausente` |
| | Negativo | 454 | Mantido; nenhum pedido bate com o valor absoluto | `valor_negativo` |
| | Zero | 323 | Mantido | `valor_zero` |
| | Redondo acima de R$ 200 mil | 338 | Mantido [H: valor corrompido] | `valor_alto_redondo` |
| CNPJ | Letra `O` no lugar de zero | 638 | Corrigido; aceito só se apontar um único CNPJ do cadastro **e** o nome conferir (615 aceitos) | `cnpj_letra_o`; recusados ficam sem fornecedor |
| | Espaço no meio | 695 | Idem (672 aceitos) | `cnpj_espaco` |
| | Um dígito faltando (698 o último, 83 no meio) | 781 | Completado só se único no cadastro e nome confere (682 + 48 aceitos; 29 recusados por ambiguidade) | `cnpj_incompleto`, `cnpj_completado_por_nome` |
| | Ausente | 1.720 | Fornecedor pelo nome exato do cadastro (1.658 pagamentos); nome com erro não é aproximado | `cnpj_ausente`, `fornecedor_por_nome` |
| | Íntegro, mas fora do cadastro (18 CNPJs) | 1.227 pagamentos | Fornecedor fora do cadastro; sem CC no registro não há padrão, e o pedido é escalado | `fornecedor_fora_cadastro` |
| fornecedor | Não identificado por nenhuma evidência | 124 pagamentos + 1 órfão | Candidato incerto pelo nome do favorecido; nunca enviado | `fornecedor_nao_identificado` |
| favorecido | Grafia diferente da do cadastro, mesmo CNPJ | 2.200 pagamentos | CNPJ prevalece; o nome só confirma | `nome_difere_cadastro` |
| | Espaços duplos ou nas bordas | 1.176 | Normalizado | `favorecido_espacos` |
| | Cortado em 40 caracteres (fixo) | 27 | Mantido | `favorecido_cortado` |
| | Ausente | 3 | Fornecedor pelo CNPJ | `favorecido_ausente` |
| centro de custo | Fora do padrão (`cc-com-07`, `MKT-03`, `CCMKT01`) | 1.489 | Normalizado para `CC-XXX-NN` | `cc_fora_do_padrao` |
| | Ausente ou truncado | 1.625 | Padrão do fornecedor, aplicado na regra de permissão; sem padrão (18 pagamentos), escalar | `cc_ausente` |
| | Código fora do cadastro (`CC-FIN-98`) | 1.455 pagamentos | Escalar (decisão 1, aprovada na sessão 3) | `cc_fora_cadastro` |
| forma | 15 grafias (`Transf. TED`, `Bol.`) | — | Mapeada para PIX, TED ou BOLETO | — |
| | Ausente | 67 | Forma desconhecida | `forma_ausente` |
| conta | Código de barras de boleto | — | Nunca exibido; conta só com os 4 últimos dígitos (regra 4, conferida pelo validador) | — |
| via | Ausente | 64 | Tratada como 1ª via | `via_ausente` |

### Duplicatas e pedidos

| Defeito | Contagem | Tratamento aplicado | Sinalizado / descartado |
| --- | ---: | --- | --- |
| 1ª e 2ª via do mesmo protocolo | 500 pagamentos | Vale a 2ª via (regra 3) | `vias_1_e_2`; a 1ª via é descartada da busca |
| Duas cópias de 1ª via (439 no mesmo arquivo, 902 em arquivos diferentes) | 1.341 grupos | Vale a mais completa e, depois, a ordem de leitura; a outra só completa campos (59 contas) | `copias_vias_1_1`; a cópia é descartada da busca |
| Cópias que diferem no código de barras | 298 | Indiferente: o campo nunca é exibido nem buscado | `divergencia_entre_copias_conta` |
| Divergência entre cópias em data, valor, CNPJ, CC ou nome | 0 | — | — |
| E-mail com nome de exibição sem RFC 2047 (mojibake) | 331 pedidos | Nome recuperado; a identificação usa o endereço | `email_nome_sem_rfc2047` |

## 1. Visão geral

| Origem | Arquivos | Registros de pagamento | Observação |
| --- | ---: | ---: | --- |
| XML | 100 | 49.993 | 93 arquivos com 500 registros, 7 com 499 [V] |
| TXT | 50 | 49.999 | 1 arquivo com 999 registros, o próprio trailer confirma 999 [V] |
| Excel | 25 (58 abas) | 50.008 | 49 abas de dados e 9 abas `aux` ocultas; mais 32 linhas `TOTAL` descartadas [V] |
| **Total** | **175** | **150.000** | Bate com o README da base [V] |

- 147.051 protocolos distintos. 1.836 aparecem duas vezes, nenhum aparece três vezes ou mais [V].
- As datas válidas vão de **jan a out/2026**. Os pedidos são de **02 a 27/11/2026** [V].

## 2. Layout real frente ao dicionário

### XML
| Item | Dicionário | Medido |
| --- | --- | --- |
| Layouts | v1 `<pagamento>`, v2 `<Registro>`, às vezes misturados | 46 arquivos só v1 (raiz `<comprovantes lote>`), 34 só v2 (raiz `<Lote ref>`), 10 mistos (raiz `<lote id>`). Somando: 27.482 v1 e 22.511 v2 [V] |
| Encoding | — | Os 100 arquivos estão em UTF-8 válido, mas **5 declaram `ISO-8859-1`**. Quem obedece à declaração gera mojibake, como `TransferÃªncia PIX` (457 valores nesses 5 arquivos). Tratamento: ignorar a declaração e decodificar por conteúdo (UTF-8; cp1252 se falhar) [V] |
| Arquivo bem formado | — | **10 de 100 não passam num parser XML estrito** [V], por quatro causas: |
| | | • `&` sem escape (`Silva & Araújo`): 3 arquivos, 422 registros |
| | | • `</CC>` ausente (`<CC>CC-RH-01<Conta …>`): 3 arquivos |
| | | • `</tipo>` ausente (`<tipo>Pix` seguido de `<favorecido>`): 1 arquivo (`retorno_0056.xml`) |
| | | • arquivo truncado no fim, com o último registro cortado: 3 arquivos (`pagamentos_jul_71`, `remessa_0705_1105`, `remessa_2403_2703`) |
| | | Tratamento: parser tolerante que lê registro a registro; o registro cortado é mantido e sinalizado (ver §10) |
| 2ª via | v1 `<segundaVia>`, v2 `via="2"` e `emitido` | v1: 90 registros com `<segundaVia emitidoEm=…/>`, que vem como **primeiro filho** e não no fim. v2: 69 registros com `via="2"` [V] |
| Campos faltando no v1 | — | `protocolo` ausente em 176, `dataPagamento` em 225, `valor` em 204, `centroCusto` em 295 registros (elemento inteiro faltando) [V] |
| Campos vazios no v2 | — | atributo `protocolo=""` em 136, `data=""` em 203, `vlr=""` em 161, `cnpj=""` em 280 [V] |

### TXT
| Item | Dicionário | Medido |
| --- | --- | --- |
| Layouts | `;` com cabeçalho, `\|` sem cabeçalho, largura fixa de 103 | **20 `;`, 15 `\|`, 15 fixos**, com um único layout por arquivo [V] |
| Encoding | "alguns fora de UTF-8" | 8 arquivos em cp1252 (7 `;` e 1 `\|`), sem declaração [V] |
| Fim de linha | — | 11 CRLF, 39 LF [V] |
| Cabeçalho | só no `;` | Cabeçalho repetido no meio do arquivo: 9 linhas em 2 arquivos (`pagamentos_032`, `tesouraria_1908_2608`) [V] |
| Trailer | não documentado | 16 arquivos terminam em linha de total: `TOTAL\|1000\|8687295.26`, `TOTAL;1000;…` ou `99999999TOTAL 000001000`. Descartar, mas dá para usar como checagem de contagem [V] |
| Linhas vazias | — | 98 no meio do arquivo [V] |
| `;` com 8 campos | 9 campos | 93 linhas com um delimitador faltando e dois campos colados: protocolo+data (32), data+valor (27), valor+favorecido (25), favorecido+CNPJ (9). Ex.: `…;R$ 4.101,12Cobalto Materiais S.A.;…` [V] |
| `\|` com 10 campos | 9 campos | 68 linhas com delimitador duplicado, quase sempre um campo vazio extra na posição 1 (63). Ex.: `2026-07-02\|\|Cedro Produções EPP\|…` [V] |
| Fixo < 103 caracteres | 103 | 64 linhas truncadas, ex. `…CC-FI` [V] |
| Importância | — | Dessas 207 linhas irregulares, **161 têm protocolo legível e 156 desses protocolos não existem em nenhum outro arquivo**. Descartar as linhas apagaria pagamentos reais. Tratamento: recuperar por regex de campo (protocolo, data, valor, CNPJ têm formato próprio) e sinalizar [V] |
| Fixo: conteúdo | sem conta de destino | Favorecido em maiúsculas, sem acento, cortado em 40 caracteres; nenhum registro fixo traz conta ou código de barras (15.000 registros) [V] |

### Excel
| Item | Dicionário | Medido |
| --- | --- | --- |
| Cabeçalho | nome, ordem e posição variam | Linha 1 a 5, sempre a partir da coluna A; acima dele há título e célula mesclada. Encontrei 3 vocabulários e 17 ordens de coluna diferentes [V] |
| Vocabulários | — | (a) `Protocolo, Data, Valor, Favorecido, CNPJ, Centro de Custo, Forma, Conta destino, Via`; (b) `protocolo, data_pgto, vlr, razao_social, cnpj, cc, tipo, destino, via`; (c) `ID, Dt. Pagamento, Valor (R$), Fornecedor, CNPJ/CPF, C. Custo, Meio de pagamento, Dados bancários, Emissão` [V] |
| Abas | várias | 9 abas `aux` ocultas, com tabela forma→código, sem registros. Abas com nome repetido mais `'`/`''` (`Mar-26'`) **não são cópias**: nenhum protocolo se repete entre abas [V] |
| Tipos de célula | — | Data como `datetime` (15.362), **serial do Excel em inteiro** (15.230) ou texto (18.996). Valor como float (25.399), int (424) ou texto (23.836). Via como `1ª via`/`2ª via` [V] |
| Linhas de total | — | 32 das 49 abas terminam numa linha `TOTAL` com a soma **deslocada de coluna** (cai em favorecido, CNPJ, conta ou via). Descartar [V] |

## 3. Defeitos por campo (as três origens juntas)

| Campo | Defeito | Contagem | Exemplo | Tratamento proposto |
| --- | --- | ---: | --- | --- |
| protocolo | Formato sem hífen (layout fixo) | 14.858 | `PAG2026139293` | Normalizar para `PAG-2026-NNNNNN` [V] |
| | Ausente, vazio ou em branco | 1.108 | `None`, `''` | Registro "órfão": nunca é enviado; entra só como possível candidato de ambiguidade (ver §5) |
| | Truncado no fixo | 15 | `PAG2026`, `PA` | idem |
| | Nenhum protocolo fora de 2026 ou fora do padrão `PAG` | 0 | | — |
| data | 8 formatos válidos | — | `2026-01-07`, `13/01/26`, `13/01/2026`, `07-jan-2026` (mês em pt), `20260107`, serial `46035`, `datetime` | Parser multi-formato |
| | Ordem dia/mês | 35.500 datas com barra têm dia > 12 e nenhuma é compatível só com MM/DD | | Tratar como DD/MM [V] |
| | Ausente | 1.396 | | Data desconhecida |
| | Impossível | 577 | `15/13/2026`, `2026-02-30`, `31/04/26`, `09-xxx-2026`, `2026-00-07` | Data desconhecida, com sinalização |
| | Ano trocado | 463 (2016: 150, 2027: 163, 2062: 150) | `21-jan-2016` no protocolo `PAG-2026-009753` | Decidido (sessão 2): data desconhecida, sinalizada |
| valor | 6 formatos válidos | — | `R$ 3.704,57`, `506,33`, `10.418,55`, `5941.69`, centavos `0000000816588`, número do Excel | Parser multi-formato |
| | Ausente | 1.322 | | Valor desconhecido |
| | Negativo | 454 | `R$ -3.068,48`, `-000000727004` | Sinalizar. [H] estorno ou erro de sinal; nenhum pedido com valor exato bate com o valor absoluto de um negativo (ver §6) |
| | Zero | 323 | | Sinalizar |
| | ≥ R$ 200 mil | 382, dos quais 338 redondos (`,00`) | `1.320.817,00` | Os 4 pagamentos de folha (R$ 1,25 a 1,57 mi) **não** são redondos. [H] os redondos são valores corrompidos; sinalizar |
| CNPJ | Formato só com dígitos (fixo) | 14.684 | `99300172000100` | Normalizar para 14 dígitos |
| | Letra `O` no lugar de zero | 636 | `99.3O1.212/0001-00` | Corrigir `O`→`0` e sinalizar [V] |
| | Espaço depois da barra | 694 | `99.301.349/ 0001-00` | Remover espaço |
| | Último dígito faltando | 637 + 144 no fixo | `99.301.492/0001-0` | Todos os CNPJs da base terminam em `000100`. Completar só se o nome confirmar o fornecedor; senão, CNPJ desconhecido |
| | Ausente ou vazio | 1.910 | | Identificar pelo nome |
| | Fora do cadastro | 1.274 registros, 18 CNPJs | `99300006000100` (216 registros) | [H] fornecedores que faltam no cadastro (os nomes também não batem, ex. `ATLANTICO MATERIAIS LTDA`). Sem centro de custo no registro não há padrão: escalar |
| favorecido | Erro de grafia frente ao cadastro (mesmo CNPJ) | 2.259 | `Ponte Comunicaçã Ltda`, `Riz Consultoria S.A.` | Identificar pelo CNPJ; o nome só confirma |
| | Caixa alta ou baixa fora do fixo | 1.439 | | Normalizar |
| | Espaços duplos ou nas bordas | 1.053 | | Normalizar |
| | Ausente | 194 | | Identificar pelo CNPJ |
| | **Risco no cadastro**: razões sociais que só diferem no sufixo | 376 radicais, 845 fornecedores | `Vanguarda Tecnologia Ltda / S.A. / ME` | Busca aproximada de nome é perigosa; ver §6 |
| centro de custo | Fora do padrão, mas recuperável | 1.487 | `cc-com-07` (499), `MKT-03` (463), `CCMKT01` (525) | Normalizar para `CC-XXX-NN` |
| | Ausente, vazio ou em branco | 1.781 | | Usar o padrão do fornecedor (regra 2): possível em 1.566 pelo CNPJ e 16 pelo nome; **213 ficam sem dono** → escalar |
| | Truncado | 14 | `CC-FI`, `CC-JUR-` | Tratar como ausente |
| | **Código fora do cadastro** | 1.480 registros, 83 códigos | `CC-FIN-98`, `CC-MKT-92` (sufixos 90 a 99 e 00) | Decidido (sessão 3): escalar. A política só manda usar o padrão quando o CC está *ausente* |
| | Coerência com o padrão do fornecedor | 143.065 iguais, 1.434 diferentes | | As diferenças coincidem com os códigos inválidos acima [V] |
| forma | 15 grafias | | `PIX`, `Pix`, `Transferência PIX`, `Transf. TED`, `Bol.`, `boleto bancário`, `BOL` | Mapear para PIX/TED/BOLETO |
| conta | `banco/agência/conta-dv` ou `BOL:<47 dígitos>` | | | Usar só os 4 últimos dígitos na resposta, nunca o código de barras (regra 4) |
| via | `1`/`2`, `1ª via`/`2ª via`, ausente | 500 vias 2; 251 ausentes | | Ausente = 1, com sinalização |

## 4. Duplicatas e vias [V]

| Situação | Grupos | Detalhe |
| --- | ---: | --- |
| 1ª via + 2ª via do mesmo protocolo | 498 | Sempre em arquivos e origens diferentes. Vale a 2ª via (regra 3) |
| Duas cópias de 1ª via | 1.338 | 437 no mesmo arquivo (137 na mesma aba do Excel), 901 em arquivos diferentes |
| 2ª via sem a 1ª | 2 | `PAG-2026-088589`, `PAG-2026-068138` |
| Grupo com duas 2ªs vias | 0 | |
| Divergência de valor, data, CNPJ, CC ou nome dentro do grupo | **0** | Quando os dois registros têm o campo, ele é igual. As cópias são limpas; só um dos lados pode ter campo faltando, e aí o outro completa |

**Ponto aberto:** em cópias 1ª+1ª de arquivos diferentes, qual arquivo informar? A parte de
desenvolvimento do gabarito não tem nenhum caso desses (ver §7). Proposta: regra determinística
documentada. Hipótese a medir na conferência final: preferir o registro mais completo e, depois,
a ordem de leitura.

## 5. Registros sem protocolo
- 1.145 linhas sem protocolo utilizável, das quais 32 são linhas `TOTAL` do Excel. Das 1.113
  restantes, 914 têm data, valor e CNPJ, e 936 têm fornecedor identificável [V].
- **Evidência de que importam [V]:** num pedido do gabarito com motivo "dois pagamentos no mês",
  a lista de candidatos inclui `PAG-2026-070713`, protocolo que não aparece em nenhum arquivo.
  Em outro, um candidato (`PAG-2026-055161`) está no Excel **sem data**. Conclusão: o gabarito foi
  gerado sobre os dados verdadeiros. Registro incompleto deve **ampliar** o conjunto de candidatos,
  e nunca sumir. É o lado seguro: na dúvida, perguntar ou escalar, e não enviar.

## 6. Pedidos frente aos registros (sem usar o gabarito)
- Pedidos com razão social exata do cadastro e valor exato: 4.546. Em 4.186 há **exatamente um**
  pagamento do fornecedor com aquele valor; quando o pedido traz data, ela confere em 100% desses
  casos. Nos 360 restantes **não há nada parecido**: nem o valor com sinal trocado, nem ×100, nem
  centavos diferentes. Nesse recorte, os defeitos de valor e data dos registros não colidem com os
  pedidos [V].
- Fornecedores com 1 só pagamento: 600 de 1.823. Mediana de 34 pagamentos por fornecedor [V].
  Pares (fornecedor, valor) repetidos: 53. Pares (fornecedor, data) repetidos: 21.999. Data sozinha
  desambigua muito menos que valor [V].
- "Ontem": nenhum pagamento é posterior a 31/10/2026 e todos os pedidos são de novembro. Logo, "o
  pagamento que saiu ontem" nunca tem registro (100 pedidos) [V].

## 7. Canais de pedido

| Canal | Campos | Identificação do solicitante | Área |
| --- | --- | --- | --- |
| CSV (3.000) | `id_pedido, data_hora, solicitante, email, area, texto`, UTF-8 | e-mail e nome batem 100% com a aba `solicitantes` [V] | declarada; bate 100% com o cadastro [V] |
| Slack (3.000) | `pedido_id, ts` (epoch), `user` (`U…FICT…`), `user_name`, `text` | `user` = `id_slack`, bate 100% [V] | não declarada; vem do cadastro |
| E-mail (2.000) | `From, To, Subject, Date, Message-ID`; corpo `text/plain` UTF-8 de parte única | endereço do `From` bate 100%. **331 nomes de exibição vêm com mojibake** (cabeçalho com UTF-8 cru, sem RFC 2047, ex. `á` virando `\udcc3\udca1`) [V] | última linha do corpo é a área (2.000 de 2.000) e bate com o cadastro [V] |

- IDs `PED-0001` a `PED-8000`, sem buracos e sem repetição entre canais [V].
- Solicitantes: 24, três por área. Finanças faz só 170 pedidos [V].
- Decisão: a área vem **sempre do cadastro**, pela chave forte (e-mail ou id do Slack), e não do
  texto nem do campo declarado. Hoje os dois coincidem, mas o cadastro é a fonte da regra.

## 8. Texto dos pedidos [V]
- Cerca de 17 modelos de frase cobrem uns 7.200 dos 8.000 pedidos. A cauda (778 "esqueletos")
  existe porque nomes com erro de grafia ou apelido quebram o modelo, e não porque a redação mude.
- Informação presente: razão social exata em 6.689; nenhum nome do cadastro em 1.300, que se
  dividem em 500 de folha, cerca de 430 com nome escrito errado e valor aproximado, 300 do modelo
  "para a X? Foi em outubro." com **nomes que não existem no cadastro**, e cerca de 70 apelidos
  dos fornecedores `99.1xx` (`NuvemBR`, `Café & Copa`). Valor exato em 5.100; aproximado
  (`R$ 8,2 mil`) em 500. Data: nenhuma em 3.228, mês em 2.200, dia em 2.572, "ontem" em 100.

## 9. O que ainda não foi verificado
- Se o mês no nome de uma aba (`Out-26` dentro de `Pagamentos_set_23.xlsx`) bate com as datas da aba.
- A causa dos valores redondos acima de R$ 200 mil e dos negativos.
- Qual arquivo o gabarito considera certo em cópias 1ª+1ª (§4): resolvido, o arquivo escolhido bate em 88/88 no dev e 42/42 na conferência.

## 10. Tratamento aplicado (etapas 1 e 2, sessão 2) [V]

Execução: `python -m processamento.pipeline` (cerca de 8 s). Os testes ficam em `tests/`:
unitários com dados inventados para cada formato e defeito, e de integração sobre a base real.

| Item | Resultado |
| --- | --- |
| Registros lidos | 150.000 (XML 49.993, TXT 49.999, Excel 50.008). Formato detectado pelo conteúdo, com os arquivos de `comprovantes/` varridos sem olhar pasta ou extensão |
| Descartados (não são registros) | 29 cabeçalhos `;` (20 iniciais e 9 repetidos), 16 trailers TXT, 98 linhas vazias, 32 linhas `TOTAL` do Excel, 9 abas `aux` |
| Pagamentos (protocolos distintos) | **147.208**. A exploração contava 147.051; a diferença são 157 protocolos recuperados de linhas TXT irregulares |
| Órfãos (sem protocolo utilizável) | **951**, dos quais 923 têm fornecedor, data e valor. Nunca são enviados, mas entram na busca de candidatos |
| Linhas TXT irregulares | 93 com campos colados, todas separadas: 88 por formato inconfundível e 5 pelo desempate de ano (`22/07/20263.259,25` = 2026 + 3.259,25, e não 2020 + 263.259,25). 68 com delimitador duplicado, todas recuperadas. 0 irrecuperáveis. A separação só é aceita se houver **uma única** divisão em que todos os campos ficam com formato válido |
| Linhas fixas truncadas | 64. Aproveitados só os campos inteiros. Todas as 64 viraram órfãos, porque o protocolo fica no fim da linha e é o primeiro campo a ser cortado |
| XML malformados | 10 arquivos lidos integralmente. 422 registros com `&` sem escape; 3 com `</CC>` ausente; 1 com `</tipo>` ausente; 3 registros cortados no fim do arquivo, mantidos e sinalizados: 2 com protocolo legível seguem como pagamento, e 1 virou órfão |
| Encoding | 8 TXT em cp1252; os 100 XML em UTF-8, ignorando a declaração ISO-8859-1 de 5 deles |
| 2ª via | 500 pagamentos com 1ª + 2ª via, e a 2ª via foi escolhida em todos. Os 2 casos de "2ª via sem 1ª" da exploração eram 1ªs vias em linhas TXT irregulares, agora recuperadas |
| Cópias de 1ª via | 1.341 grupos: 439 no mesmo arquivo e 902 em arquivos diferentes. Regra aprovada: o mais completo e, depois, a ordem de leitura |
| Divergência entre cópias | 0 em data, valor, CNPJ, CC, forma e nome normalizado. 298 diferem só no **código de barras do boleto** (campo nunca exibido nem usado na busca) |
| Datas desconhecidas | 2.206 pagamentos: ausente, impossível ou ano diferente de 2026 (456, como data desconhecida, conforme decisão aprovada) |
| CNPJ recuperado | Regra (sessão 2, revisada): um CNPJ **corrigido** (letra `O` → 0, espaço removido) ou **incompleto** (13 dígitos) só identifica o fornecedor se apontar para **um único** CNPJ do cadastro **e** o nome do registro conferir. Se não, o fornecedor fica não identificado, sem cair para a busca por nome. Contagens por registro em §10.1 |
| Fornecedor | Identificado em todos os pagamentos e órfãos, exceto **125** (124 pagamentos e 1 órfão). Por pagamento, a evidência foi: o CNPJ íntegro do cadastro; o CNPJ íntegro fora do cadastro (1.227, de 18 fornecedores); o CNPJ corrigido e confirmado pelo nome (1.274); o CNPJ completado e confirmado pelo nome (715); ou o nome exato (1.658). O nome com erro de grafia nunca é aproximado: com CNPJ íntegro, vale o CNPJ |
| Centro de custo | 144.213 com CC do cadastro; 1.522 sem CC mas com padrão do fornecedor disponível; **1.455 com CC fora do cadastro**; **18 sem CC e sem padrão** (fornecedor fora do cadastro ou não identificado). O padrão do fornecedor **não** é aplicado aqui: a regra de permissão o aplica, e assim fica testável num só lugar |
| Conferência com o gabarito (só a parte de desenvolvimento) | Os 88 pedidos com protocolo e arquivo no gabarito são os 70 de `enviar` e 18 de `escalar` por área não dona (o gabarito informa o pagamento mesmo ao escalar). A comparação **parte do protocolo do gabarito**, não do agente: mede só a regra de vias/cópias. O arquivo escolhido é o do gabarito em **88/88** (`scripts/verificacao/gabarito_dev.py`). O candidato que faltava (`PAG-2026-070713`) é um **órfão**: uma linha de Excel sem protocolo, do mesmo fornecedor, com data no mesmo mês. Isso confirma a decisão de manter órfãos na busca |
| Pedidos | 8.000 lidos (3.000 CSV, 3.000 Slack, 2.000 e-mail), todos com solicitante e área identificados pelo cadastro. 331 nomes de e-mail sem RFC 2047 foram recuperados (o nome não é usado na identificação) |

### 10.1 CNPJ recuperado, por critério (por registro) [V]
Reproduzível com `scripts/verificacao/cnpj_recuperado.py`. Dos 2.114 registros com CNPJ corrigido
ou incompleto:

| Critério | Aceitos (único no cadastro + nome confere) | Recusados: nome não confere | Recusados: nenhum CNPJ do cadastro | Recusados: ambíguo |
| --- | --- | --- | --- | --- |
| Letra `O` no lugar de 0 (638) | 615 | 11 | 12 | 0 |
| Espaço no meio (695) | 672 | 12 | 11 | 0 |
| 13 dígitos, falta o último (698) | 682 | 16 | — | 0 |
| 13 dígitos, falta um do meio (83) | 48 | 0 | 6 | 29 |

- Os recusados por "nome não confere" têm o nome com erro de grafia (`TUP LOGISTICA LTDA` contra
  `TUPA LOGISTICA LTDA`). A regra não aproxima nomes, então o registro fica sem fornecedor.
- **Falta de um dígito no meio** não estava prevista: a exploração supunha que sempre faltava o
  último. 83 registros perderam um dígito na posição 4 a 6. A versão anterior identificava 76
  deles só pelo nome, ignorando que o CNPJ não batia com o prefixo. Agora o critério é o mesmo
  para qualquer posição: o que sobra precisa vir de **um único** CNPJ do cadastro, com um dígito
  removido, e o nome precisa conferir. Em 29 casos, 2 ou mais CNPJs do cadastro geram o mesmo
  resto. O nome confere com um só deles, mas a regra recusa por ambiguidade.
- Efeito: os pagamentos sem fornecedor identificado passaram de 52 para 124, e os órfãos ficaram
  em 1. Esse é o lado seguro: sem fornecedor, o pagamento não é enviado por correspondência de nome.

### 10.2 Desempate por ano em data e valor colados (aprovado na sessão 2) [V]
Cinco linhas `;` têm data e valor sem separador, e a divisão admite duas leituras válidas. Ex.:
`22/07/20263.259,25` pode ser 22/07/2026 + R$ 3.259,25 ou 22/07/2020 + R$ 263.259,25. Quando
**exatamente uma** das leituras tem data em 2026, ela é escolhida, porque todos os pagamentos
legíveis da base são de 2026. A linha leva a marca `txt_campos_colados_data+valor_desempate_por_ano`
e continua identificável nas saídas. Se nenhuma leitura cair em 2026, ou se mais de uma cair, a
linha vira irrecuperável e só o protocolo é guardado. Isso não aconteceu nesta base.

## 11. Leitura do conteúdo dos pedidos (etapa 3, sessão 3) [V]

Código: `src/agente/extracao.py`, com testes em `tests/test_extracao.py`. Execução:
`python -m agente.ler_pedidos`, cerca de 5 s para os 8.000. O resumo vai para
`resultados/extracao_cobertura.json`. Tudo é determinístico (regex, índice do cadastro e
distância de edição), sem LLM.

| Campo | Resultado nos 8.000 |
| --- | --- |
| Lidos por completo (nenhum número ou nome próprio sem explicação no resto do texto) | **8.000** |
| Fornecedor | razão social exata 6.689; folha 500; erro de grafia 432; parte distinta de um único nome (`NuvemBR`, `Horizonte`) 68; razão social sem sufixo 11; **fora do cadastro 300**; nenhum pedido sem fornecedor |
| Valor | exato 5.100; aproximado 500, como intervalo de meia unidade da última casa dita (`uns R$ 12,6 mil` = 12.550 a 12.650); ausente 2.400 |
| Data | dia 2.572; mês 2.200; "ontem" 100; ausente 3.128 |
| Forma | PIX 511, TED 319, boleto 215 |

Regras que evitam leitura errada:
- O erro de grafia só é aceito numa **razão social completa**, isto é, com sufixo societário,
  e com uma única distância mínima (até 1 letra em nomes curtos e até 2 nos demais). Sem essa
  exigência, 42 dos 300 nomes fora do cadastro (`Tufão Consultoria`, `Oásis Serviços`) ficavam a
  1 ou 2 letras de um nome real, e 30 deles casavam com um fornecedor só. Seria uma identificação
  falsa.
- Uma parte do nome só identifica o fornecedor se tiver uma palavra não genérica e aparecer em
  **um único** nome do cadastro.
- Empate entre fornecedores não é desfeito: a extração devolve todos os candidatos, e a decisão
  fica para as regras.
- "Ontem" é a véspera da data de recebimento do pedido. Todos os pedidos chegaram em novembro de
  2026, e os pagamentos vão até 31/10/2026. Por isso nenhum dos 100 pedidos com "ontem" tem
  pagamento na data. O único deles na parte de desenvolvimento é escalado pelo gabarito como
  "nenhum comprovante". A data não é ampliada.

Conferência na parte de desenvolvimento (`scripts/verificacao/extracao_dev.py`, por protocolo
citado no gabarito):

| Campo | Resultado |
| --- | --- |
| Fornecedor | 162/162 compatíveis (70 enviar, 18 escalar, 74 candidatos de pedir_informacao) |
| Valor | 88/88 compatíveis quando o pedido traz valor |
| Data | 130/130 compatíveis quando o pedido traz data e o pagamento tem data; 2 candidatos com data desconhecida |
| Forma | 25/25 compatíveis quando citada |

A cobertura de 100% mede a aderência aos moldes de frase desta base. As palavras de molde foram
listadas a partir dos próprios 8.000 textos, sem usar rótulo. Um texto com redação nova pode
cair em "resíduo não explicado", e esse é o gatilho previsto para o plano B com LLM.
