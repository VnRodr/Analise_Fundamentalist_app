# Estado do projeto

Atualizado em 19/12/2026. A [política de fonte única](fonte-unica-obm.md) governa toda coleta de dados observados.

## Fluxo atual

**OBM → coletor Java → SQLite → analisador Python → interface Streamlit.** O coletor busca um ticker exato no catálogo OBM, identifica se é ação, BDR, FII ou ETF, registra o ativo e coleta preços paginados. Para ações, também armazena as séries de `/fundamentals`, com origem e período. O Python calcula médias e máximas dos preços. A interface lê o banco local.

| Parte | Situação |
| --- | --- |
| Banco SQLite | Esquema inicial único em `java-collector/src/main/resources/schema.sql`, com cadastro, preços, fundamentos OBM, logs e watchlist. Sem migrações automáticas. |
| Coleta OBM | Cadastro e preços para ações, BDRs, FIIs e ETFs; fundamentos para ações. Consulte [coleta OBM](coleta-obm.md). |
| Análise local | Médias e máximas de preços, cobertura histórica, número de Graham com dados compatíveis e cálculo alternativo de EBITDA de 12 meses quando há insumos suficientes. |
| Interface | Busca por nome/ticker, coleta pela CLI Java, histórico de 5 ou 10 anos em ECharts, comparação anual, indicadores principais em cartões, tabela histórica com rolagem, aba de preço justo, watchlist e logs. Telas refeitas com a referência OpenPencil, Inter local, painéis claros e navegação responsiva. Consulte [MVP 5](interface-mvp5.md). |
| MVP 6 | Atualização coordenada, backup e restauração ainda pendentes. |

O importador manual, os dados tabulares de exemplo, o piloto preparado da CVM, os cálculos contábeis legados e as migrações SQLite foram removidos. Os cálculos atuais usam apenas observações recebidas pela OBM. Bancos locais antigos não são apagados, mas um banco com esquema incompatível não pode ser usado diretamente. Crie um novo arquivo conforme o [README](../README.md).

## Limite atual

Em 30/11/2026, a OBM informou 2.709 pregões de WEGE3 desde 2016; uma coleta de cinco anos registrou 1.248 preços. Isso comprova cobertura para esse ticker, não para todos. A rota `/fundamentals` retornou métricas cujas origens são preservadas no SQLite. A rota `/statements` não é processada pelo aplicativo.

O [cálculo alternativo de EBITDA](calculo-ebitda.md) está integrado ao histórico e ao resumo das ações em **Ativos**, preservando as observações originais. O cartão funciona mesmo sem preços e informa valor completo, período e origem calculada no tooltip. A grade de seis cartões foi verificada no aplicativo aberto em 1920, 1440, 900 e 390 px, com linhas completas e sem rolagem horizontal. Na verificação de 19/12/2026, o banco não continha EBIT nem depreciação/amortização LTM separados; os EBITDA sem esses insumos continuam ausentes. Coletar e normalizar demonstrações da própria OBM é uma etapa adicional necessária para ampliar essa cobertura.

## Próxima tarefa

Evoluir a coleta da interface para execução em segundo plano com progresso por página, mantendo a leitura de outros ativos disponível durante a atualização. A reformulação visual já foi verificada em navegador nas larguras de 1440 e 390 px. A próxima etapa deve ampliar os cenários de cobertura histórica e os estados negativos da coleta real. A [especificação da tela](tela-historico-ativos.md) registra os detalhes.
