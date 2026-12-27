# Tela de pesquisa e histórico de ativos

Atualizado em 27/12/2026. A [interface atual](interface-mvp5.md) implementa busca por nome/ticker e gráficos históricos de preços. A [OBM continua sendo a única fonte externa](fonte-unica-obm.md). A tecnologia escolhida é **Python, Streamlit e ECharts**, com coleta em Java. A referência visual geral é [analise-b3.fig, do OpenPencil](design/analise-b3.fig); a busca segue a tela **09 · Busca de ativos · Desktop** de `/home/vnw/Apps/OpenPencil/modelos/financial.fig`.

## O que a pessoa deve conseguir fazer

1. Digitar o **nome ou ticker** de um ativo B3, acionar **Pesquisar** e escolher um resultado identificado por nome, ticker e classe (ação, BDR, FII ou ETF).
2. Consultar a última cotação **armazenada**, com data do pregão, moeda e tipo de preço. A origem permanece registrada no SQLite, sem exibir a URI na tela de preços. Não chamar de cotação em tempo real.
3. Ver os cálculos já disponíveis: média dos fechamentos, maior fechamento e maior máxima diária por período. Para ações, mostrar também as séries de `/fundamentals` como **métricas publicadas pela OBM**, separadas dos cálculos locais.
4. Comparar **5 a 10 anos de preços do mesmo ativo** em gráficos, com preferência pelo histórico mais recente disponível. O intervalo pode terminar em ano anterior ao atual se a última cotação da OBM for antiga.

## Pesquisa por nome

A [rota `GET /v1/search` da OBM](https://api.obm.com.br/docs/tag/busca/get-v1-search) aceita o parâmetro `q` para nome ou ticker e permite paginação. O coletor Java devolve JSON à interface através de um comando local. Como a resposta da busca traz identificador, nome e tipo, a confirmação de que o ativo é da B3 ocorre na rota de cadastro antes da coleta. A interface não recebe a chave da OBM no formulário nem faz requisições diretas à API; ela solicita a pesquisa ao coletor local.

- Pesquisar **somente ao enviar o formulário**, evitando uma chamada por tecla. A busca usa cache local de 5 minutos por consulta e página.
- Exibir até 10 resultados por página, com nome, ticker e classe; ordenar correspondência exata de ticker primeiro, mantendo resultados com nomes semelhantes distinguíveis. Oferecer próxima página quando a OBM informar mais resultados.
- Agrupar a página em Ações, FIIs, ETFs e BDRs, sem os grupos internacionais do modelo e sem filtro por tipo nesta etapa. Cada resultado oferece **Ver ativo** e mostra a última cotação local com data e a variação de 12 meses calculada pelo analisador. O tooltip da variação identifica período e base bruta ou ajustada. Dados ausentes ou histórico insuficiente aparecem como **—**; a pesquisa não inicia coleta de preços.
- A seção **Ativos** apresenta a pesquisa e a lista local sem abrir o histórico automaticamente. Escolher um ativo já coletado no seletor abre diretamente a página **Detalhes do ativo**; um resultado da busca também leva a ela após a confirmação. Nessa página, um único cabeçalho e seletor atendem a Cotações e Indicadores. A pessoa pode trocar diretamente para outro ativo coletado ou usar **Pesquisar outro ativo** para voltar à pesquisa.
- Após a seleção, usar o ticker exato para buscar cadastro, preços e, se for ação, fundamentos. O botão **Coletar dados** executa cadastro e cotações no intervalo escolhido e, para ações, coleta fundamentos automaticamente em seguida. O andamento indica a etapa atual; se fundamentos falharem, os preços ficam salvos e a pessoa pode retomar só essa etapa. O processo continua síncrono; progresso por página e execução em segundo plano ficam pendentes.
- Tratar resultado vazio, ativo fora das classes suportadas, falha de autenticação, cota excedida e indisponibilidade da OBM com mensagens claras. Nenhuma alternativa de dados externos é usada.

## Histórico e gráficos

O fim padrão do intervalo é a **data da última cotação disponível no SQLite** para o ativo, não necessariamente a data de hoje. Os botões do gráfico oferecem apenas **5 anos** e **10 anos**, com 5 anos inicialmente selecionados. A data final pode ser deslocada para datas anteriores. Se houver menos dados do que o período escolhido, mostrar a parte disponível com aviso explícito. Mostrar primeiro e último pregão e anos sem dados na janela. Não preencher dias sem negociação nem apresentar cobertura de 10 anos quando ela não existir. Os cartões usam sempre os dados mais recentes armazenados, independentemente da janela do gráfico.

| Elemento | Conteúdo e regra |
| --- | --- |
| Cabeçalho | Nome, ticker, classe, última cotação armazenada, data e moeda. |
| Cartões do ativo | Cotação bruta e variação frente ao pregão anterior recente; variação de 12 meses; P/L, P/VP e DY de 12 meses publicados pela OBM. Para ações, EBITDA de 12 meses publicado ou calculado com insumos compatíveis. Pregão/período, valor monetário completo e identificação do cálculo ficam no tooltip; mostrar **Ausente** com motivo quando faltar insumo. O resumo das ações também funciona sem cotações. |
| Série temporal | Fechamento ajustado quando disponível, com zoom, tooltip por pregão e área preenchida; fechamento bruto em opção separada. Nunca misturar bases na mesma linha. |
| Comparação anual | Média do fechamento **bruto**, maior fechamento bruto e maior máxima diária bruta por ano, usando `summarize_prices(..., "year")`. A tabela não exibe as colunas de recorte nem de número de pregões. Avisos de cobertura da janela continuam fora dela. Não sobrepor valores ajustados e brutos como se fossem equivalentes. |
| Resumo do intervalo | Média dos fechamentos, maior fechamento, maior máxima diária e suas datas quando disponíveis, calculados pelo Python sobre os pregões selecionados. |
| Fundamentos de ações | Cartões de indicadores principais e tabela histórica com rolagem interna. O histórico oferece filtros por ano ou mês fiscal e a opção de incluir valores ausentes. |

Os cálculos usam `Decimal` e todos os pregões disponíveis no intervalo. O gráfico pode otimizar a renderização, mas não deve alterar a série usada nas estatísticas. A tela mostra quando o fechamento ajustado ou a máxima diária estiverem ausentes; veja as [bases de preço armazenadas](coleta-obm.md). Médias e máximas brutas entre anos são valores nominais e podem ser afetadas por desdobramentos e outros eventos; a série ajustada é a referência visual para evolução de longo prazo. Os dados já coletados podem ser consultados mesmo sem conexão.

Na página do ativo, cada bloco pode ser recolhido individualmente, inclusive os dois gráficos. Os gráficos são renderizados em SVG, com eixos, legenda e tooltip em fonte maior. A comparação anual nomeia explicitamente a média dos fechamentos na legenda. A variação de 12 meses compara o último fechamento armazenado com o primeiro pregão até 14 dias após a data de um ano antes; usa dois preços ajustados quando ambos existem e, caso contrário, dois preços brutos. Sem essa cobertura, mostra **Ausente**. P/L e P/VP são mostrados como razões; DY é convertido da razão decimal da OBM para porcentagem somente na tela.

A tela atual reúne resumo, evolução do preço, comparação anual e atualização; não apresenta tabelas mensal ou diária. URI e data de coleta seguem preservadas no banco para rastreabilidade.

Na aba **Histórico completo**, os controles reúnem título, janela de 5 ou 10 anos, **Mostrar ausentes** e filtros por ano ou mês fiscal. O comparativo anual agrupa os indicadores por tema e deixa cada grupo recolhível. Valores monetários incluem unidade, formato abreviado ou detalhado e tooltip com o valor completo. A coluna **Atual** informa a data fiscal de referência. Setas e cores indicam a direção frente ao período fiscal comparável anterior; o tooltip mostra a variação percentual quando calculável. Anos sem dados são ocultados automaticamente, com a contagem abaixo da tabela, e **Mostrar ausentes** os revela. Selecionar uma linha abre o gráfico do indicador. A OBM não fornece médias setoriais para esses dados. Os filtros fiscais mostram as datas exatas e permitem ver todos os períodos disponíveis. A aba **Principais** mostra os cartões dos indicadores principais com valor disponível, agrupados por tema.

A aba **Preço justo**, em **Ativos → página do ativo → Indicadores**, mostra o número de Graham com os insumos compatíveis disponíveis no banco. Prioriza LPA de 12 meses e VPA publicados; pode calculá-los com lucro de 12 meses/média ponderada de ações e patrimônio/ações no fechamento. Quando esses insumos faltam, pode derivar os valores por ação de múltiplos e cotação compatíveis. As regras completas e motivos de indisponibilidade estão na [documentação da interface](interface-mvp5.md). O painel mostra três cartões; as regras e a origem dos insumos ficam documentadas sem reintroduzir legendas removidas da interface. Essa regra matemática não é previsão nem recomendação.

## Estado da implementação

**Barra de pesquisa em desenvolvimento e ainda incompleta.** A versão atual entrega o layout da tela 09 e a paginação de 10 resultados; o filtro por tipo de ativo permanece pendente para uma etapa futura.

1. **Implementado:** pesquisa paginada, seleção de ativo, coleta acionada pela tela, cartões de resumo, série temporal com zoom e comparação anual. Fundamentos OBM aparecem em tabela somente para ações.
2. **Implementado:** botões de 5 e 10 anos, data final selecionável, cartões de cotação e fundamentos, aviso para janela parcial e anos sem dados; bases bruta e ajustada em opções separadas no gráfico.
3. **Pendente:** coleta em segundo plano com progresso por página. A navegação desktop e mobile foi verificada em navegador em 13/12/2026; ampliar os casos de cobertura histórica e falhas de coleta real continua pendente.

## Tecnologia escolhida

| Opção | Linguagens e bibliotecas | Benefício neste projeto | Custo de mudança |
| --- | --- | --- | --- |
| **A — escolhida** | Python, [Streamlit](https://docs.streamlit.io/develop/api-reference) e [ECharts integrado ao Streamlit](https://docs.streamlit.io/1.66.0/develop/api-reference/charts/st.echarts_chart); Java existente para OBM | Reaproveita a tela, SQLite e analisador atuais. ECharts oferece zoom para séries longas sem acrescentar uma aplicação web separada. | Baixo; exige integrar a pesquisa Java à tela e cuidar da coleta demorada. |
| **B** | Python, [Dash](https://dash.plotly.com/) e [Plotly](https://plotly.com/python/time-series/); Java existente para OBM | Mais controle sobre interações e gráficos temporais, incluindo seletor de intervalo. | Médio; reescreve a interface Streamlit e adiciona dependências. |
| **C** | TypeScript, [React](https://react.dev/learn) e [Apache ECharts](https://echarts.apache.org/en/feature.html), com [FastAPI](https://fastapi.tiangolo.com/) em Python e coletor Java | Maior liberdade de layout, componentes e experiência de busca. | Alto; requer frontend, API local, processo de desenvolvimento adicional e versão de Node.js no `mise`. |

A escolha da biblioteca **não muda a fonte dos dados**: Java continua responsável pela OBM, SQLite guarda as observações e Python faz os cálculos. As opções B e C permanecem apenas como alternativas documentadas.
