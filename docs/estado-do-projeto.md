# Estado do projeto

Atualizado em 27/12/2026. A [política de fonte única](fonte-unica-obm.md) governa toda coleta de dados observados.

## Fluxo atual

**OBM → coletor Java → SQLite → analisador Python → interface Streamlit.** O coletor busca um ticker exato no catálogo OBM, identifica se é ação, BDR, FII ou ETF, registra o ativo e coleta preços paginados. Para ações, também armazena as séries de `/fundamentals`, com origem e período. O Python calcula médias e máximas dos preços. A interface lê o banco local.

| Parte | Situação |
| --- | --- |
| Banco SQLite | Esquema inicial único em `java-collector/src/main/resources/schema.sql`, com cadastro, preços, fundamentos OBM, logs e watchlist. Sem migrações automáticas. |
| Coleta OBM | Cadastro e preços para ações, BDRs, FIIs e ETFs; fundamentos para ações. Consulte [coleta OBM](coleta-obm.md). |
| Análise local | Médias e máximas de preços, cobertura histórica, número de Graham com dados compatíveis e cálculo alternativo de EBITDA de 12 meses quando há insumos suficientes. |
| Interface | Ativos centraliza pesquisa, seleção e análises. Cada página compartilha ativo e cabeçalho entre Cotações e Indicadores; ações têm Principais, Histórico completo e Preço justo. Filtros e a aba selecionada são preservados ao alternar as áreas. Watchlist e logs seguem independentes. Consulte [MVP 5](interface-mvp5.md). |
| MVP 6 | Coleta em etapas disponível. Execução em segundo plano, progresso por página, backup e restauração ainda pendentes. |

O importador manual, os dados tabulares de exemplo, o piloto preparado da CVM, os cálculos contábeis legados e as migrações SQLite foram removidos. Os cálculos atuais usam apenas observações recebidas pela OBM. Bancos locais antigos não são apagados, mas um banco com esquema incompatível não pode ser usado diretamente. Crie um novo arquivo conforme o [README](../README.md).

Em 19/12/2026, Indicadores foi incorporado à página do ativo. O menu lateral tem quatro entradas: Visão geral, Ativos, Watchlist e Atualizações e logs. A busca de novos ativos continua na entrada de Ativos, acessível também por **Pesquisar outro ativo** nos detalhes. Só a área Cotações ou Indicadores selecionada é executada. A suíte dessa reorganização passou com 86 testes e o navegador verificou troca de ativos, preservação de filtros/aba, retorno à busca e menu móvel em 1440, 900 e 390 px.

O botão **Coletar dados** agora coordena as etapas de cotações e fundamentos usando os comandos Java existentes. Para ações, a segunda etapa começa após cadastrar o ativo e salvar seus preços. Outras classes executam apenas cotações. Falhas parciais preservam os preços e permitem retomar só fundamentos; cada etapa mantém seus logs e transação. A suíte passou com 106 testes. Uma coleta real de PETR4 para um pregão, em banco temporário, gravou uma cotação, 330 pontos de fundamentos e dois logs de sucesso. O botão único foi verificado no aplicativo aberto em desktop e celular. A coleta continua síncrona.

Em 26/12/2026, a pesquisa passou a seguir a tela **09 · Busca de ativos · Desktop** do modelo `financial.fig`: formulário amplo, até 10 resultados por página e grupos de Ações, FIIs, ETFs e BDRs com cotação local, variação de 12 meses e ação **Ver ativo**. Classes internacionais e filtro por tipo não fazem parte desta etapa. A suíte Python passou com 110 testes. A conferência no navegador usou banco temporário e respostas de pesquisa controladas, sem chamadas à API: 10 resultados na primeira página, três na segunda, abertura por teclado e layouts de 1440 e 390 px sem rolagem horizontal.

## Limite atual

A barra de pesquisa ainda está incompleta e permanece em desenvolvimento. O filtro por tipo de ativo está pendente para outra etapa; o layout e a paginação atuais não representam a conclusão dessa funcionalidade.

Em 30/11/2026, a OBM informou 2.709 pregões de WEGE3 desde 2016; uma coleta de cinco anos registrou 1.248 preços. Isso comprova cobertura para esse ticker, não para todos. A rota `/fundamentals` retornou métricas cujas origens são preservadas no SQLite. A rota `/statements` não é processada pelo aplicativo.

Em 19/12/2026, [19 chamadas reais de cobertura](diagnostico-historico-2021-2023.md) retornaram HTTP 200. BBAS3, PETR4, SOJA3 e TASA4 tinham cotações em 2021–2023, mas os fundamentos publicados vieram apenas de 31/03/2023 a 30/09/2026, mesmo solicitando o máximo de 80 períodos. Os 330 pontos de cada resposta foram integralmente processados pelo parser Java. As DREs anuais de PETR4 retornaram zero registros em 2021/2022 e dois em 2023. Essa limitação observada na API não é resolvida pela janela de cinco/dez anos da interface.

O [cálculo alternativo de EBITDA](calculo-ebitda.md) está integrado ao histórico e ao resumo das ações em **Ativos**, preservando as observações originais. O cartão funciona mesmo sem preços e informa valor completo, período e origem calculada no tooltip. A grade de seis cartões foi verificada no aplicativo aberto em 1920, 1440, 900 e 390 px, com linhas completas e sem rolagem horizontal. Na verificação de 19/12/2026, o banco não continha EBIT nem depreciação/amortização LTM separados; os EBITDA sem esses insumos continuam ausentes. Coletar e normalizar demonstrações da própria OBM é uma etapa adicional necessária para ampliar essa cobertura.

## Próxima tarefa

Evoluir a coleta da interface para execução em segundo plano com progresso por página, mantendo a leitura de outros ativos disponível durante a atualização. A reformulação visual já foi verificada em navegador nas larguras de 1440 e 390 px. A próxima etapa deve ampliar os cenários de cobertura histórica e os estados negativos da coleta real. A [especificação da tela](tela-historico-ativos.md) registra os detalhes.
