# Coleta de ativos pela OBM

A OBM é a [única fonte externa do projeto](fonte-unica-obm.md). O coletor Java aceita qualquer ticker de **ação, BDR, FII ou ETF** presente na busca da API. Ele usa [`/v1/search`](https://api.obm.com.br/docs/tag/busca/get-v1-search), exige identificador exato, consulta o cadastro na rota da classe e percorre todas as páginas de `/prices`. O ticker não precisa estar cadastrado antes.

## Primeira coleta

Na raiz do projeto:

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/obm.db"
set -a
. ./.env
set +a
mise exec -- gradle -p java-collector run --args="collect-prices ../data/obm.db WEGE3 2021-01-01 2026-11-30"
mise exec -- gradle -p java-collector run --args="collect-fundamentals ../data/obm.db WEGE3"
```

`OBM_API_KEY` deve estar em `.env` local ou já exportada no ambiente. O arquivo `.env` é ignorado pelo Git e deve ter permissão `600`. `collect-fundamentals` vale somente para **ações** e requer o cadastro criado por `collect-prices`. Para outro ticker, substitua `WEGE3`; o coletor escolhe a rota de preços de acordo com a classe encontrada na OBM.

## Coleta por etapas na interface

Na página do ativo, **Coletar dados** substitui os botões separados de cotações e fundamentos. A operação usa as rotas e os comandos Java existentes em sequência:

1. **Cotações:** consulta o cadastro, valida o ativo, percorre os preços e salva a etapa.
2. **Fundamentos:** para ações, coleta e salva a série de indicadores depois que o cadastro e os preços foram concluídos.

BDRs, FIIs e ETFs executam somente a primeira etapa. Datas ausentes ou invertidas impedem o início. O intervalo informado filtra as cotações; os fundamentos seguem a série disponível em `/fundamentals?periods=80`.

A tela mostra qual etapa está em andamento. Cada etapa mantém sua transação e seus logs: erro nos preços interrompe a operação; erro nos fundamentos preserva os preços já salvos e mostra sucesso parcial. Nesse caso, o painel de atualização fica aberto e oferece **Tentar fundamentos novamente**, sem repetir a coleta de preços. O resultado e a retomada ficam na sessão; dados e logs continuam persistidos no SQLite.

`interface/collection_flow.py` coordena os comandos por `collector_bridge.py`, sem fazer chamadas HTTP financeiras em Python. Entre os processos, mantém uma pausa de 6,5 segundos, compatível com o intervalo do cliente Java. Não há endpoint combinado novo, mudança de esquema nem migração. A execução continua síncrona; progresso por página e execução em segundo plano permanecem pendentes.

O botão compacto **Atualizar** em Indicadores continua atualizando somente fundamentos e também resolve uma etapa pendente. O botão **Coletar dados** fica disponível para uma nova coleta completa.

Verificação em 19/12/2026: 106 testes passaram, cobrindo ordem das etapas, classes suportadas, datas inválidas, preservação de preços, retomada, proteção da credencial e interface. Uma coleta real de PETR4 em 18/12/2026, feita em banco temporário, gravou uma cotação, 330 pontos de fundamentos e dois logs de sucesso. O painel com botão único foi verificado no aplicativo aberto em 1440 e 390 px.

## Dados gravados

- `companies`: ticker, nome, classe, setor quando fornecido e URI/checksum do cadastro. Setor ausente fica vazio; não é inventado.
- `market_prices`: fechamento bruto `close_unadjusted` em `close`, fechamento ajustado OBM `close` em `adjusted_close` e máxima bruta em `high`. `close` e `high` ficam na mesma base; nenhum valor ausente é preenchido com outro tipo de preço. [Definição da OBM](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-prices).
- `obm_fundamentals`: séries `metric_code`, `fiscal_period` e `value` exatamente como devolvidas em [`/fundamentals`](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-fundamentals), com origem primária e `reference_date`. São indicadores **calculados pela OBM**.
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

## Limite atual

O coletor grava apenas cadastro, preços e fundamentos de ações recebidos da OBM. A rota `/statements` não é processada. A origem das métricas de `/fundamentals` permanece no SQLite; o aplicativo não recorre a arquivos ou outras APIs. O SQLite é criado a partir de um esquema inicial único, sem migrações automáticas; bancos antigos incompatíveis exigem um novo arquivo.

Em 19/12/2026, testes reais de BBAS3, PETR4, SOJA3 e TASA4 confirmaram preços em 2021, 2022 e 2023, enquanto `/fundamentals?periods=80` retornou somente períodos de 31/03/2023 a 30/09/2026. Consulte o [diagnóstico de cobertura de 2021–2023](diagnostico-historico-2021-2023.md) para as chamadas, contagens e limites dessa verificação.
