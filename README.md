# Análise fundamentalista local

Aplicação local para consultar tickers da B3 disponíveis na **API OBM**. O coletor Java descobre a classe do ativo e grava cadastro, preços e, para ações, fundamentos no SQLite. O analisador Python calcula estatísticas dos preços; a interface Streamlit mostra os dados e as análises disponíveis. A [política de fonte única](docs/fonte-unica-obm.md) define o escopo e os limites atuais.

## Preparar o ambiente

Na raiz do projeto, com `mise` instalado:

```bash
mise install --locked java python gradle
mise exec -- python -m pip install -e './python-analyzer[dev,ui]'
mise exec -- gradle -p java-collector installDist
```

O [mise.toml](mise.toml) e o `mise.lock` fixam Java, Python e Gradle. A primeira instalação exige internet. A chave da OBM deve estar em `OBM_API_KEY`; você pode guardá-la em `.env` local, ignorado pelo Git, com permissão `600`. O arquivo deve conter `OBM_API_KEY=<sua-chave>`. Nunca passe a chave como argumento do coletor.

## Criar o banco e coletar um ticker

Os comandos abaixo são executados na raiz do projeto. Substitua `WEGE3` por qualquer **ação, BDR, FII ou ETF** listado pela OBM e ajuste as datas. O ticker não precisa estar previamente cadastrado.

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/obm.db"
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

O banco padrão da interface é `data/obm.db`. Se ele não existir, a própria tela oferece **Criar banco SQLite**. Na seção **Ativos**, pesquise por nome ou ticker ou escolha um ativo já coletado. Abrir um ativo leva à página **Detalhes do ativo**, que permite trocar de ativo ou voltar à lista; a coleta também fica nessa página. O botão de coleta usa o executável Java criado por `installDist`, e a interface lê `OBM_API_KEY` do ambiente ou do `.env` local. Cinco cartões mostram a última cotação armazenada, sua variação diária, a variação de 12 meses, P/L, P/VP e DY de 12 meses; fundamentos ausentes aparecem como **Ausente**. Os botões do gráfico oferecem apenas **5 anos** ou **10 anos**, com seleção da data final e da base bruta ou ajustada. A comparação anual segue a mesma janela. Cada seção do detalhe pode ser recolhida separadamente; os gráficos usam SVG, área preenchida na série de preços e textos maiores para leitura. Em **Indicadores**, o cabeçalho destaca o ativo e o seletor; o botão compacto **Atualizar** e o status da coleta ficam ao lado. **Principais** apresenta métricas em três temas, com cartões em três colunas em telas largas. **Histórico completo** agrupa indicadores por tema e compara os últimos 5 ou 10 anos. Valores monetários incluem unidade, abreviação, opção detalhada e tooltip com o valor completo. Anos sem dados ficam ocultos por padrão, e **Mostrar ausentes** os revela. Setas mostram a direção anual, e selecionar uma linha abre o gráfico do indicador. Os filtros por ano e mês exibem as datas fiscais exatas. **Preço justo** apresenta a estimativa de Graham. Para resumir preços no terminal, execute em `python-analyzer/`:

```bash
mise exec -- python -m analyzer.analytics ../data/obm.db WEGE3 --period month
```

## Limites atuais

- O histórico disponível varia por ticker. Um período solicitado pode ter dias sem negociação; o aplicativo não cria preços artificiais.
- A coleta implementada guarda cadastro, preços e, para ações, fundamentos publicados pela OBM. O Python calcula médias e máximas dos preços armazenados. A busca por nome e os gráficos de 5 a 10 anos estão na interface. Uma coleta longa bloqueia a tela até o coletor terminar; ela pode levar minutos e consumir a cota da API.
- O esquema inicial está em `java-collector/src/main/resources/schema.sql`. Não há migrações automáticas. Se um banco antigo for incompatível, crie outro arquivo com `init-db <banco.db>`; os arquivos antigos não são apagados.

Veja o [estado do projeto](docs/estado-do-projeto.md) antes de iniciar uma nova etapa. Os bancos em `data/*.db` são locais e ignorados pelo Git.

O [processo de desenvolvimento](docs/processo-de-desenvolvimento.md) reúne priorização, requisitos, critérios de aceite, diretrizes de UX, arquitetura, testes e revisão de entrega para este projeto.

O visual segue o [desenho do OpenPencil](docs/design/analise-b3.fig), com fonte Inter local, painéis claros e menu adaptado ao celular. A organização das telas e a validação estão na [documentação da interface](docs/interface-mvp5.md).

Veja as [regras de pesquisa e histórico](docs/tela-historico-ativos.md) para interpretar janelas parciais e bases de preço.
