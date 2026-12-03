# Tela de pesquisa e histórico de ativos

Atualizado em 02/12/2026. A [interface atual](interface-mvp5.md) implementa busca por nome/ticker e gráficos históricos de preços. A [OBM continua sendo a única fonte externa](fonte-unica-obm.md). A tecnologia escolhida é **Python, Streamlit e ECharts**, com coleta em Java.

## O que a pessoa deve conseguir fazer

1. Digitar o **nome ou ticker** de um ativo B3, acionar **Pesquisar** e escolher um resultado identificado por nome, ticker e classe (ação, BDR, FII ou ETF).
2. Consultar a última cotação **armazenada**, com data do pregão, moeda e tipo de preço. A origem permanece registrada no SQLite, sem exibir a URI na tela de preços. Não chamar de cotação em tempo real.
3. Ver os cálculos já disponíveis: média dos fechamentos, maior fechamento e maior máxima diária por período. Para ações, mostrar também as séries de `/fundamentals` como **métricas publicadas pela OBM**, separadas dos cálculos locais.
4. Comparar **5 a 10 anos de preços do mesmo ativo** em gráficos, com preferência pelo histórico mais recente disponível. O intervalo pode terminar em ano anterior ao atual se a última cotação da OBM for antiga.

## Pesquisa por nome

A [rota `GET /v1/search` da OBM](https://api.obm.com.br/docs/tag/busca/get-v1-search) aceita o parâmetro `q` para nome ou ticker e permite paginação. O coletor Java devolve JSON à interface através de um comando local. Como a resposta da busca traz identificador, nome e tipo, a confirmação de que o ativo é da B3 ocorre na rota de cadastro antes da coleta. A interface não recebe a chave da OBM no formulário nem faz requisições diretas à API; ela solicita a pesquisa ao coletor local.

- Pesquisar **somente ao enviar o formulário**, evitando uma chamada por tecla. A busca usa cache local de 5 minutos por consulta e página.
- Exibir nome, ticker e classe; ordenar correspondência exata de ticker primeiro, mantendo resultados com nomes semelhantes distinguíveis. Oferecer próxima página quando a OBM informar mais resultados.
- Após a seleção, usar o ticker exato para buscar cadastro, preços e, se for ação, fundamentos. Se os dados ainda não estiverem no SQLite, oferecer a coleta de um intervalo escolhido. A coleta atual mostra estado de espera e erro, mas bloqueia essa sessão até o processo Java terminar; progresso por página e execução em segundo plano ficam pendentes.
- Tratar resultado vazio, ativo fora das classes suportadas, falha de autenticação, cota excedida e indisponibilidade da OBM com mensagens claras. Nenhuma alternativa de dados externos é usada.

## Histórico e gráficos

O fim padrão do intervalo é a **data da última cotação disponível no SQLite** para o ativo, não necessariamente a data de hoje. Oferecer opções de **5 anos**, **10 anos** e um intervalo personalizado de 5 a 10 anos, que possa ser deslocado para datas anteriores. Tentar primeiro os 10 anos mais recentes. Se houver somente 5 a 9 anos, mostrar o período real; se houver menos de 5, permitir a visualização parcial com aviso explícito. Mostrar primeiro e último pregão, anos sem dados e número total de pregões na janela. Não preencher dias sem negociação nem apresentar cobertura de 10 anos quando ela não existir.

| Elemento | Conteúdo e regra |
| --- | --- |
| Cabeçalho | Nome, ticker, classe, última cotação armazenada, data e moeda. |
| Série temporal | Fechamento ajustado quando disponível, com zoom e tooltip por pregão; fechamento bruto em opção separada. Nunca misturar bases na mesma linha. |
| Comparação anual | Média do fechamento **bruto**, maior fechamento bruto e maior máxima diária bruta por ano, usando `summarize_prices(..., "year")`. A tabela não exibe as colunas de recorte nem de número de pregões. Avisos de cobertura da janela continuam fora dela. Não sobrepor valores ajustados e brutos como se fossem equivalentes. |
| Resumo do intervalo | Média dos fechamentos, maior fechamento, maior máxima diária e suas datas quando disponíveis, calculados pelo Python sobre os pregões selecionados. |
| Fundamentos de ações | Tabela das séries OBM por métrica e período. Um gráfico de fundamentos só entra após confirmar unidade e significado de cada métrica; não comparar códigos com unidades desconhecidas. |

Os cálculos usam `Decimal` e todos os pregões disponíveis no intervalo. O gráfico pode otimizar a renderização, mas não deve alterar a série usada nas estatísticas. A tela mostra quando o fechamento ajustado ou a máxima diária estiverem ausentes; veja as [bases de preço armazenadas](coleta-obm.md). Médias e máximas brutas entre anos são valores nominais e podem ser afetadas por desdobramentos e outros eventos; a série ajustada é a referência visual para evolução de longo prazo. Os dados já coletados podem ser consultados mesmo sem conexão.

O resumo mensal também omite a contagem de pregões; a tabela de cotações diárias não exibe a coluna de fonte. URI e data de coleta seguem preservadas no banco para rastreabilidade.

## Estado da implementação

1. **Implementado:** pesquisa paginada, seleção de ativo, coleta acionada pela tela, cartões de resumo, série temporal com zoom e comparação anual. Fundamentos OBM aparecem em tabela somente para ações.
2. **Implementado:** seleção de 5, 10 ou período personalizado de 5 a 10 anos; aviso para janela parcial e anos sem dados; bases bruta e ajustada em gráficos separados.
3. **Pendente:** coleta em segundo plano com progresso por página. Verificação visual em navegador e cobertura com ativos reais de diferentes profundidades históricas também permanecem pendentes.

## Tecnologia escolhida

| Opção | Linguagens e bibliotecas | Benefício neste projeto | Custo de mudança |
| --- | --- | --- | --- |
| **A — escolhida** | Python, [Streamlit](https://docs.streamlit.io/develop/api-reference) e [ECharts integrado ao Streamlit](https://docs.streamlit.io/1.66.0/develop/api-reference/charts/st.echarts_chart); Java existente para OBM | Reaproveita a tela, SQLite e analisador atuais. ECharts oferece zoom para séries longas sem acrescentar uma aplicação web separada. | Baixo; exige integrar a pesquisa Java à tela e cuidar da coleta demorada. |
| **B** | Python, [Dash](https://dash.plotly.com/) e [Plotly](https://plotly.com/python/time-series/); Java existente para OBM | Mais controle sobre interações e gráficos temporais, incluindo seletor de intervalo. | Médio; reescreve a interface Streamlit e adiciona dependências. |
| **C** | TypeScript, [React](https://react.dev/learn) e [Apache ECharts](https://echarts.apache.org/en/feature.html), com [FastAPI](https://fastapi.tiangolo.com/) em Python e coletor Java | Maior liberdade de layout, componentes e experiência de busca. | Alto; requer frontend, API local, processo de desenvolvimento adicional e versão de Node.js no `mise`. |

A escolha da biblioteca **não muda a fonte dos dados**: Java continua responsável pela OBM, SQLite guarda as observações e Python faz os cálculos. As opções B e C permanecem apenas como alternativas documentadas.
