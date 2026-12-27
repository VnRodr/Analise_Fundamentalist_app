# Análise B3

Aplicação local para pesquisar ativos da B3, consultar cotações históricas, acompanhar indicadores fundamentalistas e calcular o número de Graham quando houver dados compatíveis. O projeto usa Java para coleta, SQLite para persistência e Python com Streamlit e ECharts para análise e apresentação.

**Em desenvolvimento:** a barra de pesquisa ainda está incompleta. O filtro por tipo de ativo está pendente e será tratado em outra etapa.

## Funcionalidades

- Pesquisa de ações, BDRs, FIIs e ETFs por nome ou ticker.
- Botão **Coletar dados** com etapas de cotações e, para ações, fundamentos; falhas parciais permitem retomar apenas os fundamentos.
- Página dedicada ao ativo, com cotação, variação de 12 meses e indicadores de resumo quando disponíveis; ações também exibem EBITDA de 12 meses, publicado ou calculado com insumos compatíveis.
- Gráficos de preços com janelas de 5 ou 10 anos, data final selecionável, zoom e bases bruta ou ajustada separadas.
- Comparação anual da média dos fechamentos, maior fechamento e maior máxima diária.
- Página do ativo com áreas **Cotações** e **Indicadores**. Para ações, Indicadores reúne **Principais**, **Histórico completo** e **Preço justo**.
- Histórico de indicadores com grupos recolhíveis, filtros fiscais por ano ou mês, valores abreviados, consulta do valor completo e gráfico do indicador selecionado.
- Cálculo alternativo de EBITDA de 12 meses quando o valor publicado estiver ausente e houver contas compatíveis no banco.
- Watchlist com anotações pessoais e histórico das operações de atualização.
- Layout adaptável ao tamanho da janela e ao zoom do navegador, com rolagem interna nas tabelas extensas.

Os dados financeiros são obtidos exclusivamente pela API OBM. A cobertura e a profundidade do histórico dependem do ativo e do acesso disponível à credencial configurada.

## Executar o aplicativo

Execute os comandos abaixo na raiz do repositório. É necessário ter o `mise` instalado e conexão com a internet para a preparação inicial.

### 1. Preparar as ferramentas e dependências

```bash
mise install --locked java python gradle
mise exec -- python -m pip install -e './python-analyzer[ui]'
mise exec -- gradle -p java-collector installDist
```

As versões de Java, Python e Gradle estão fixadas em [mise.toml](mise.toml) e [mise.lock](mise.lock). O projeto utiliza o ambiente Python `.venv`, configurado pelo `mise`.

### 2. Configurar o acesso aos dados

Configure a variável de ambiente `OBM_API_KEY` ou crie um arquivo `.env` na raiz do projeto com este formato:

```dotenv
OBM_API_KEY=SUBSTITUA_PELA_SUA_CHAVE
```

O valor acima é apenas um marcador. A interface lê o `.env` automaticamente. Esse arquivo é ignorado pelo Git; mantenha credenciais reais fora de commits, capturas de tela e documentação. Não passe a chave como argumento dos comandos do coletor.

### 3. Iniciar a interface

```bash
mise exec -- streamlit run interface/app.py --server.address 127.0.0.1
```

Abra o endereço informado no terminal, normalmente `http://127.0.0.1:8501`.

Se ainda não houver banco, a tela **Primeiro acesso** oferece a ação **Preparar dados**. Depois:

1. Abra **Ativos** e pesquise por nome ou ticker.
2. Selecione **Ver ativo** em um resultado.
3. Escolha o intervalo e use **Coletar dados**.
4. Acompanhe as etapas: cadastro/cotações e, para ações, fundamentos automaticamente em seguida.
5. Na página do ativo, alterne entre **Cotações** e **Indicadores** para consultar as análises.

A pesquisa e as atualizações exigem conexão e uma credencial válida. Dados já coletados podem ser consultados sem acesso à API.

## Navegação

| Seção | Conteúdo |
| --- | --- |
| Visão geral | Contagens, ativos acompanhados e situação da última coleta. |
| Ativos | Pesquisa e seleção dos ativos já coletados. A página de cada ativo reúne cotações, gráficos, comparação anual e, para ações, indicadores e número de Graham. |
| Watchlist | Lista de acompanhamento com notas pessoais. |
| Atualizações e logs | Situação, data, ativo e resultado das operações de coleta. |

Na página de um ativo é possível trocar diretamente para outro ou usar **Pesquisar outro ativo** para voltar à pesquisa. Um único cabeçalho e seletor atendem às áreas **Cotações** e **Indicadores**; filtros e a aba de indicadores selecionada são mantidos durante a alternância. As seções de resumo, gráficos e atualização podem ser recolhidas individualmente.

O botão **Coletar dados** atende a ativos novos e já cadastrados. Primeiro coleta cadastro e cotações; para ações, coleta fundamentos na segunda etapa. Se os fundamentos falharem, as cotações permanecem salvas e **Tentar fundamentos novamente** retoma somente a etapa pendente. Em Indicadores, o botão **Atualizar** continua permitindo atualizar apenas os fundamentos. Abrir um ativo ou alternar análises não inicia coleta automaticamente. BDRs, FIIs e ETFs executam apenas a etapa de cotações.

O histórico de indicadores oculta valores e anos ausentes por padrão; **Mostrar ausentes** permite incluí-los. As datas fiscais, unidades e bases dos preços ajudam a interpretar os valores. As telas usam rótulos diretos, sem identificação do fornecedor ou instruções redundantes dos controles.

## Organização do projeto

| Diretório | Responsabilidade |
| --- | --- |
| `java-collector/` | Integração com a API, validação, persistência e registro das coletas. Os módulos Java são organizados por domínio. |
| `python-analyzer/` | Consultas, estatísticas de preços e cálculos de Graham e EBITDA com dados compatíveis. |
| `interface/` | Telas Streamlit, componentes visuais, formatação e gráficos ECharts. |
| `data/` | Bancos SQLite de uso local, ignorados pelo Git. |
| `docs/` | Documentação de uso, arquitetura, decisões e referência visual. |

O fluxo é **API → coletor Java → SQLite → analisador Python → interface**. O banco padrão é `data/obm.db`: os dados persistem em arquivo entre execuções, não apenas em memória. Valores financeiros mantêm representação decimal; ausência de informação não é tratada como zero.

O visual segue a [referência do OpenPencil](docs/design/analise-b3.fig). A fonte Inter é servida pelo próprio aplicativo e acompanha sua [licença OFL](interface/static/fonts/Inter-OFL.txt).

## Uso pelo terminal

Os comandos Java disponíveis são `search-assets`, `init-db`, `collect-prices` e `collect-fundamentals`. Consulte os parâmetros e exemplos no [guia de coleta](docs/coleta-obm.md). Para usar o coletor diretamente, a credencial precisa estar disponível no ambiente do processo.

Para calcular estatísticas mensais de um ticker já coletado:

```bash
mise exec -- python -m analyzer.analytics data/obm.db WEGE3 --period month
```

Substitua o ticker pelo ativo desejado. O analisador também aceita os períodos `latest`, `day`, `week`, `year` e `all`, além de filtros `--start` e `--end` em formato `AAAA-MM-DD`.

## Desenvolvimento e verificações

Instale as dependências de desenvolvimento e execute as verificações dos módulos alterados:

```bash
mise exec -- python -m pip install -e './python-analyzer[dev,ui]'
mise exec -- gradle -p java-collector test
mise exec -- python -m pytest python-analyzer/tests
```

O [processo de desenvolvimento](docs/processo-de-desenvolvimento.md) descreve requisitos, critérios de aceite, acessibilidade, testes e revisão de entrega.

## Limites atuais

- A cotação exibida é a última disponível no banco; não representa necessariamente o preço em tempo real.
- As janelas de 5 e 10 anos exibem somente os registros disponíveis. Lacunas e cobertura parcial não são preenchidas com dados artificiais.
- Fundamentos e Graham estão disponíveis no fluxo atual somente para ações. A estimativa exige insumos compatíveis e pode ficar ausente.
- O cálculo alternativo de EBITDA exige depreciação/amortização de 12 meses e EBIT (ou lucro líquido, tributos e despesas financeiras líquidas compatíveis). O banco atual não contém todos esses insumos; nesses casos o EBITDA continua ausente. Consulte as [regras do cálculo](docs/calculo-ebitda.md).
- A rota de demonstrações financeiras completas não é processada. Não há importação manual de CSV, integração com outras fontes ou preenchimento manual de contas financeiras.
- As coletas são síncronas e podem bloquear a interação da sessão durante sua execução. Atualização em segundo plano, backup, restauração e tela de opções permanecem pendentes.
- O SQLite usa um esquema inicial único, sem migrações automáticas. Bancos antigos incompatíveis exigem um novo arquivo; a aplicação não os converte.

O projeto tem finalidade educacional e analítica. O número de Graham é uma comparação matemática, sem promessa de valorização ou recomendação de compra e venda.

## Documentação

- [Estado do projeto e próximos passos](docs/estado-do-projeto.md)
- [Interface e comportamento das telas](docs/interface-mvp5.md)
- [Pesquisa, cobertura histórica e bases de preços](docs/tela-historico-ativos.md)
- [Coleta e comandos da API](docs/coleta-obm.md)
- [Política de fonte única](docs/fonte-unica-obm.md)
- [Cálculo alternativo de EBITDA e insumos necessários](docs/calculo-ebitda.md)
- [Configuração de versões com mise](docs/configuracao-mise.md)
