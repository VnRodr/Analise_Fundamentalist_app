# Coleta de preços diários pela brapi (MVP 2)

O coletor Java consulta o endpoint [histórico de preços de ações da brapi](https://brapi.dev/docs/acoes/historico): `GET /api/v2/stocks/historical`. A resposta JSON traz `date` (timestamp Unix), `close`, `high` (máxima diária) e, quando disponível, `adjustedClose`. O coletor usa `interval=1d`, converte a data para o fuso `America/Sao_Paulo` e grava os decimais como texto em `market_prices`. Para ativos B3, a moeda gravada é `BRL`.

O ticker precisa estar cadastrado no banco. O endpoint de histórico não fornece nome e setor para criar uma empresa com cadastro confiável. O exemplo abaixo carrega primeiro uma DRE da WEG em um **banco novo**; a [DFP da CVM](piloto-cvm-wege3.md) fornece a identificação usada no piloto.

## Executar para WEGE3

Na raiz do projeto, após preparar o ambiente conforme o [README](../README.md):

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/weg-with-prices.db ../database/migrations"
mise exec -- gradle -p java-collector run --args="import-tsv ../data/weg-with-prices.db ../data/pilot/wege3_dfp_2025_dre_con.tsv"
read -r -s -p "Token brapi: " BRAPI_TOKEN
printf '\n'
export BRAPI_TOKEN
mise exec -- gradle -p java-collector run --args="collect-prices ../data/weg-with-prices.db WEGE3 2026-10-01 2026-10-07"
unset BRAPI_TOKEN
```

Obtenha o token na conta brapi e confira a cobertura do seu plano para WEGE3. A [documentação da API](https://brapi.dev/docs/acoes/historico) descreve o cabeçalho `Authorization: Bearer`; a [página de planos](https://brapi.dev/pricing) informa que PETR4, VALE3, MGLU3 e ITUB4 podem ser testadas sem token. As datas acima são um exemplo; a cobertura e a janela histórica dependem do plano. A API pode reduzir uma janela solicitada sem retornar erro, portanto confira as datas efetivamente importadas. O coletor rejeita preços fora do intervalo pedido, datas repetidas, ticker divergente, valores inválidos e respostas sem candles diários.

Consulte o resultado:

```bash
sqlite3 -header -column data/weg-with-prices.db \
  "SELECT price_date, close, high, adjusted_close, currency FROM market_prices ORDER BY price_date;"
sqlite3 -header -column data/weg-with-prices.db \
  "SELECT status, records_count, error_message, request_uri FROM import_logs ORDER BY id;"
```

O coletor tenta novamente após HTTP 429, respostas de servidor e falhas de conexão, até três vezes. Para HTTP 429, respeita `Retry-After` quando a espera indicada é de até dez segundos; se for maior, registra a falha e informa o tempo de espera sem insistir imediatamente. Erros finais deixam um registro `FAILED` em `import_logs` com a URL da consulta, sem token, e não deixam preços parciais. Uma coleta válida grava fonte, checksum SHA-256 do JSON recebido, preços e log `SUCCESS` em uma transação. O histórico de coletas é preservado: respostas distintas podem criar mais de uma observação para a mesma data, cada uma ligada à sua fonte. `records_count` indica quantas linhas novas foram inseridas naquela coleta.

## Resumir preços no Python

Depois da coleta, consulte a cotação diária mais recente, a média dos fechamentos e as máximas por dia, semana, mês, ano ou intervalo completo:

```bash
cd python-analyzer
mise exec -- python -m analyzer.analytics ../data/weg-with-prices.db WEGE3 --period latest
mise exec -- python -m analyzer.analytics ../data/weg-with-prices.db WEGE3 --period week --start 2026-10-01 --end 2026-10-31
mise exec -- python -m analyzer.analytics ../data/weg-with-prices.db WEGE3 --period month
mise exec -- python -m analyzer.analytics ../data/weg-with-prices.db WEGE3 --period all
```

`latest` é o fechamento do **último pregão armazenado**, não uma cotação em tempo real. A média usa um fechamento por pregão; o maior fechamento e a maior máxima diária são mostrados separadamente. Semanas vão de segunda-feira a domingo; os filtros de data são inclusivos. Quando há várias coletas para o mesmo pregão, o analisador usa a de coleta mais recente (com desempate pelo ID da fonte). Se faltar `high` em qualquer dia do período, a máxima do período aparece como indisponível; a média e o maior fechamento continuam calculáveis. O campo `adjusted_close` permanece disponível para futuros cálculos de retorno, mas não entra nessas estatísticas.

Para atualizar um banco antigo, execute novamente apenas `init-db` com o caminho desse banco. A migração `V002__import_request_uri.sql` acrescenta a URL da consulta aos logs; `V003__market_price_high.sql` acrescenta a máxima diária às cotações, deixando `NULL` nas linhas anteriores. Ambas preservam os registros existentes. O banco de exemplo `data/investments.db` não foi modificado pelo desenvolvimento deste recurso.
