# Análise fundamentalista local

Aplicação local para consultar tickers da B3 disponíveis na **API OBM**. O coletor Java descobre a classe do ativo e grava cadastro, preços e, para ações, fundamentos no SQLite. O analisador Python calcula estatísticas dos preços; a interface Streamlit mostra os dados e as análises disponíveis. A [política de fonte única](docs/fonte-unica-obm.md) define o escopo e os limites atuais.

## Preparar o ambiente

Na raiz do projeto, com `mise` instalado:

```bash
mise install --locked java python gradle
mise exec -- python -m pip install -e './python-analyzer[dev,ui]'
```

O [mise.toml](mise.toml) e o `mise.lock` fixam Java, Python e Gradle. A primeira instalação exige internet. A chave da OBM deve estar em `OBM_API_KEY`; você pode guardá-la em `.env` local, ignorado pelo Git, com permissão `600`. O arquivo deve conter `OBM_API_KEY=<sua-chave>`. Nunca passe a chave como argumento do coletor.

## Criar o banco e coletar um ticker

Os comandos abaixo são executados na raiz do projeto. Substitua `WEGE3` por qualquer **ação, BDR, FII ou ETF** listado pela OBM e ajuste as datas. O ticker não precisa estar previamente cadastrado.

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/obm.db ../database/migrations"
set -a
. ./.env
set +a
mise exec -- gradle -p java-collector run --args="collect-prices ../data/obm.db WEGE3 2021-01-01 2026-11-30"
```

O coletor consulta `/v1/search`, confirma o cadastro exato na rota da classe e percorre as páginas de `/prices`. Para ações, há também o comando:

```bash
mise exec -- gradle -p java-collector run --args="collect-fundamentals ../data/obm.db WEGE3"
```

Fundamentos da OBM são armazenados com período, origem primária, checksum e data de coleta. Eles **não são apresentados como cálculos próprios do projeto**. A coleta e seus erros ficam em `import_logs`. Consulte detalhes de paginação, bases dos preços e limites no [roteiro da OBM](docs/coleta-obm.md).

## Ler os dados

```bash
sqlite3 -header -column data/obm.db \
  "SELECT price_date, close, adjusted_close, high FROM market_prices ORDER BY price_date DESC LIMIT 10;"
sqlite3 -header -column data/obm.db \
  "SELECT metric_code, fiscal_period, value FROM obm_fundamentals ORDER BY fiscal_period DESC LIMIT 20;"
mise exec -- streamlit run interface/app.py --server.address 127.0.0.1
```

O banco padrão da interface é `data/obm.db`. Para resumir preços no terminal, execute em `python-analyzer/`:

```bash
mise exec -- python -m analyzer.analytics ../data/obm.db WEGE3 --period month
```

## Limites atuais

- O histórico disponível varia por ticker. Um período solicitado pode ter dias sem negociação; o aplicativo não cria preços artificiais.
- A OBM oferece demonstrativos e indicadores para ações. Em WEGE3/2025, a rota de demonstrativos retornou metadados, porém **nenhuma linha contábil**. Por isso os cinco indicadores locais e o DCF permanecem indisponíveis para esse período em um banco novo; a interface mostra os fundamentos publicados pela OBM separadamente. Não há fallback para arquivos ou outra API.
- A lógica de cálculo local e o esquema de demonstrativos foram mantidos para quando a OBM fornecer contas verificáveis. O antigo comando de importação de TSV/CSV e seus dados de exemplo foram removidos.

Veja o [estado do projeto](docs/estado-do-projeto.md) antes de iniciar uma nova etapa. Os bancos em `data/*.db` são locais e ignorados pelo Git.
