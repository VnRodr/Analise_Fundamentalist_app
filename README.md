# Análise fundamentalista local

Implementação dos MVPs 1 a 5 da [especificação](documentacao_analise_fundamentalista_v1.docx). O Java importa demonstrativos e coleta preços pela brapi; o Python calcula estatísticas, indicadores e cenários DCF; a interface Streamlit consulta e apresenta os resultados, permite comparar empresas e manter uma watchlist. Há um exemplo fictício e um [piloto com a DFP 2025 da WEG, publicada pela CVM](docs/piloto-cvm-wege3.md).

## Requisitos

- `mise` instalado. `mise.toml` fixa Temurin Java 21.0.13+9, Python 3.14.10 e Gradle 9.7.1; `mise.lock` registra os artefatos dessas versões.
- Conexão à internet na primeira instalação das ferramentas e dependências.
- O Gradle Wrapper em `java-collector/gradlew` também fixa Gradle 9.7.1.

No diretório raiz, prepare o ambiente:

```bash
mise install --locked java python gradle
mise exec -- python -m pip install -e './python-analyzer[dev,ui]'
```

O `mise` cria e ativa `.venv` automaticamente para os comandos `mise exec`. A instalação explicita as três ferramentas do projeto para não incluir ferramentas pessoais declaradas no `mise` global. Veja [como as versões foram fixadas](docs/configuracao-mise.md).

## Executar o exemplo

O arquivo `data/sample_financials.tsv` contém **dados fictícios**, apenas para verificar a carga. No diretório `java-collector`:

```bash
mise exec -- gradle run --args="init-db ../data/investments.db ../database/migrations"
mise exec -- gradle run --args="import-tsv ../data/investments.db ../data/sample_financials.tsv"
mise exec -- gradle test
```

O segundo comando importa uma revisão uma única vez. Repeti-lo gera erro de unicidade e não altera os dados existentes.

Para carregar os quatro demonstrativos reais do piloto em um banco separado, siga [o roteiro da WEG](docs/piloto-cvm-wege3.md). O banco `data/investments.db` do exemplo fictício não precisa ser alterado.

## Coletar preços pela API

O [roteiro da brapi](docs/coleta-brapi.md) mostra como consultar preços diários de um ticker B3 já cadastrado, calcular médias e máximas no Python e verificar os logs. O token é lido da variável de ambiente `BRAPI_TOKEN`; a requisição não o coloca na URL nem no SQLite. Antes de coletar ou analisar preços em um banco antigo, aplique as migrações com `init-db`.

No coletor Java, `modules/` agrupa os pacotes dos objetos. Cada objeto tem subpastas `model/`, `repository/` e `service/` (por exemplo, `modules/datasource/`). Os serviços de parsing e importação ficam em `modules/financialstatement/service/`; a migração, em `migration/service/`. `api/`, `config/` e `shared/` guardam código comum. As subpastas ainda sem classes têm `.gitkeep` para manter a estrutura no Git. A carga usa uma conexão compartilhada entre os repositórios para confirmar ou desfazer o demonstrativo inteiro.

No diretório `python-analyzer`:

```bash
mise exec -- python -m analyzer.database ../data/investments.db DEMO3 EXEMPLO
mise exec -- python -m pytest
```

Para calcular cinco indicadores com o piloto real já importado, veja o [roteiro do MVP 3](docs/indicadores-mvp3.md). O comando é `mise exec -- python -m analyzer.calculations ../data/pilot.db WEGE3 --period-end 2025-12-31`, executado dentro de `python-analyzer/`.

## Valuation e interface

O [DCF do MVP 4](docs/valuation-mvp4.md) usa premissas editáveis de receita, margem, impostos, reinvestimento, WACC, crescimento terminal e ações diluídas. Os três cenários, projeções e matriz de sensibilidade ficam registrados no SQLite. Calcule os indicadores para a DRE antes do DCF; o modelo usa a dívida líquida dessa execução.

Para abrir o [MVP 5](docs/interface-mvp5.md) na raiz do projeto, após importar o piloto e aplicar as migrações:

```bash
mise exec -- streamlit run interface/app.py --server.address 127.0.0.1
```

A interface oferece histórico financeiro, preços, indicadores, valuation, comparação, watchlist e logs. O banco padrão é `data/pilot.db` e pode ser trocado na barra lateral. A atualização coordenada e o backup são parte do MVP 6.

## Formato da carga manual

Um arquivo TSV UTF-8 contém o cabeçalho do exemplo, seguido de uma linha por conta. Todas as linhas devem descrever a mesma empresa, período, publicação, revisão e fonte. `amount` usa ponto decimal, pode ser negativo e fica vazio quando o valor não foi informado. `unit` e `currency` são explícitos. Valores numéricos são armazenados como texto decimal para preservar precisão; `NULL` representa ausência e não zero.

Para dados reais, usar o documento publicado como `source_uri` e conferir período, escopo (individual ou consolidado), moeda, unidade e retificações. Cada republicação exige uma revisão distinta. A importação é transacional: erro em qualquer linha cancela a carga inteira. A migração é aplicada com `init-db` antes da importação e sua soma SHA-256 fica registrada em `schema_migrations`.

Os bancos locais em `data/*.db` e seus arquivos WAL ficam fora do Git. Credenciais locais também ficam fora do repositório.
