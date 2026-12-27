# Cobertura de cotações e indicadores: 2021–2023

Verificado em 19/12/2026 com chamadas reais à OBM, usando a credencial local sem exibi-la. Foram realizadas **19 consultas GET**, todas com HTTP 200. O banco da aplicação foi consultado somente para leitura; os testes não gravaram novas coletas nele.

## Cotações

Para BBAS3, PETR4, SOJA3 e TASA4, foi consultado cada ano separadamente:

```http
GET /v1/equities/PETR4/prices?start=2021-01-01&end=2021-12-31&page=1&page_size=1
```

O ticker e as datas foram ajustados para os demais casos. Foram 12 chamadas. A tabela mostra a quantidade de pregões informada pela API em `meta.total`; cada chamada trouxe uma amostra de um pregão, não um novo download integral. As quantidades coincidiram com as datas distintas já armazenadas no SQLite.

| Ativo | 2021 | 2022 | 2023 |
| --- | ---: | ---: | ---: |
| BBAS3 | 247 | 250 | 248 |
| PETR4 | 247 | 250 | 248 |
| SOJA3 | 169 | 250 | 248 |
| TASA4 | 247 | 250 | 248 |

A primeira cotação retornada para SOJA3 em 2021 foi 29/04/2021. Nos outros três ativos, foi 04/01/2021.

## Indicadores publicados

Foi feita uma chamada por ativo, com o limite máximo documentado:

```http
GET /v1/equities/PETR4/fundamentals?periods=80
```

A [documentação de fundamentos](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-fundamentals) aceita `periods` de 1 a 80; não documenta filtros `start`/`end` nem paginação nessa rota. Solicitar 80 períodos não garante que existam 80 na resposta.

Nos quatro ativos, a resposta trouxe **22 métricas em 15 períodos trimestrais**, de **31/03/2023 a 30/09/2026**: 330 pontos por resposta, incluindo valores nulos. Não houve pontos de 2021 ou 2022. O parser Java do coletor processou exatamente os 330 pontos de cada resposta, confirmando que não descartou períodos antigos dessas séries.

Em 2023, receita LTM, lucro líquido LTM, P/L e ROE LTM tiveram seus primeiros valores não nulos em 31/12/2023 nos quatro ativos. O EBITDA LTM apareceu nessa data para PETR4, SOJA3 e TASA4; para BBAS3 continuou ausente. Portanto, presença de um período na série não significa que todas as suas métricas tenham valor.

## Demonstrações financeiras

Foram testadas as DREs de PETR4 nas datas anuais:

```http
GET /v1/equities/PETR4/statements?type=income_statement&period=2021-12-31&page=1&page_size=200
```

| Período solicitado | HTTP | Demonstrações retornadas |
| --- | --- | ---: |
| 31/12/2021 | 200 | 0 |
| 31/12/2022 | 200 | 0 |
| 31/12/2023 | 200 | 2 |

Em 2023 foram retornadas uma DFP consolidada (43 linhas) e uma individual (41 linhas). Nenhuma dessas linhas tinha `value_prev` preenchido. Esses testes se limitam ao ticker, tipo e datas indicados; não comprovam ausência de todos os tipos de demonstração para todos os ativos.

## Interpretação para a aplicação

As cotações e os indicadores vêm de rotas diferentes, com coberturas distintas. Nas consultas realizadas, a ausência de indicadores de 2021–2022 já ocorre na resposta da API. Ampliar a janela de preços não amplia automaticamente a série de indicadores.

O gráfico usa cinco anos por padrão, mas alguns ativos já têm preços mais antigos no banco, acessíveis pela janela de dez anos. O histórico de indicadores oculta anos vazios por padrão; **Mostrar ausentes** revela essas lacunas, sem criar valores ou iniciar uma coleta.

Para ampliar os indicadores anteriores a 2023, será necessário confirmar disponibilidade de dados contábeis adicionais na própria OBM. A rota `/statements` ainda não é processada pelo aplicativo e as duas consultas anuais anteriores a 2023 acima também vieram vazias. Não há evidência nestes testes de que alterar apenas a interface ou repetir a coleta atual recupere esses períodos.
