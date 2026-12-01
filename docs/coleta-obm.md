# Coleta de ativos pela OBM

A OBM é a [única fonte externa do projeto](fonte-unica-obm.md). O coletor Java aceita qualquer ticker de **ação, BDR, FII ou ETF** presente na busca da API. Ele usa [`/v1/search`](https://api.obm.com.br/docs/tag/busca/get-v1-search), exige identificador exato, consulta o cadastro na rota da classe e percorre todas as páginas de `/prices`. O ticker não precisa estar cadastrado antes.

## Primeira coleta

Na raiz do projeto:

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/obm.db ../database/migrations"
set -a
. ./.env
set +a
mise exec -- gradle -p java-collector run --args="collect-prices ../data/obm.db WEGE3 2021-01-01 2026-11-30"
mise exec -- gradle -p java-collector run --args="collect-fundamentals ../data/obm.db WEGE3"
```

`OBM_API_KEY` deve estar em `.env` local ou já exportada no ambiente. O arquivo `.env` é ignorado pelo Git e deve ter permissão `600`. `collect-fundamentals` vale somente para **ações** e requer o cadastro criado por `collect-prices`. Para outro ticker, substitua `WEGE3`; o coletor escolhe a rota de preços de acordo com a classe encontrada na OBM.

## Dados gravados

- `companies`: ticker, nome, classe, setor quando fornecido e URI/checksum do cadastro. Setor ausente fica vazio; não é inventado.
- `market_prices`: fechamento bruto `close_unadjusted` em `close`, fechamento ajustado OBM `close` em `adjusted_close` e máxima bruta em `high`. `close` e `high` ficam na mesma base; nenhum valor ausente é preenchido com outro tipo de preço. [Definição da OBM](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-prices).
- `obm_fundamentals`: séries `metric_code`, `fiscal_period` e `value` exatamente como devolvidas em [`/fundamentals`](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-fundamentals), com origem primária e `reference_date`. São indicadores **calculados pela OBM**, sem equivalência automática com fórmulas locais.
- `data_sources` e `import_logs`: URI sem chave, SHA-256 do JSON, coleta, sucesso, quantidade e erros. Respostas revistas são preservadas como novas observações.

O coletor valida as páginas, a contagem `meta.total`, as datas e duplicatas antes de gravar a coleta em uma transação. Faz pausa de 6,5 segundos entre chamadas e respeita `Retry-After` após HTTP 429. O [plano Free publicado](https://obm.com.br/api/planos) tem limites de 10 chamadas/minuto, 200/dia e 3.000/mês. Consultas longas podem demorar; o histórico varia por ticker.

## Consultar

```bash
sqlite3 -header -column data/obm.db \
  "SELECT c.ticker, c.asset_type, COUNT(DISTINCT p.price_date) AS pregoes, MIN(p.price_date), MAX(p.price_date) FROM companies c JOIN market_prices p ON p.company_id=c.id GROUP BY c.id;"
sqlite3 -header -column data/obm.db \
  "SELECT c.ticker, f.metric_code, f.fiscal_period, f.value FROM obm_fundamentals f JOIN companies c ON c.id=f.company_id WHERE c.ticker='WEGE3' ORDER BY f.fiscal_period DESC LIMIT 20;"
```

No `python-analyzer/`, use `mise exec -- python -m analyzer.analytics ../data/obm.db WEGE3 --period month` para médias e máximas mensais. A interface Streamlit lê o mesmo banco.

Em 30/11/2026, WEGE3 tinha 1.248 pregões coletados entre 30/11/2021 e 30/11/2026 e a API informou 2.709 pregões no intervalo iniciado em 2016. Esse resultado não garante a mesma cobertura para outros ativos.

## Demonstrações detalhadas

A OBM publica `/statements` para ações, mas a resposta verificada de WEGE3/2025 veio com `lines: []`. Por isso o projeto **não importa contas contábeis dessa rota hoje**. Indicadores locais e DCF dependentes dessas contas permanecem indisponíveis em um banco criado apenas pela OBM. O aplicativo mostra as métricas de `/fundamentals` com a identificação da OBM e não recorre a TSV, CSV, ZIP ou outras APIs.
