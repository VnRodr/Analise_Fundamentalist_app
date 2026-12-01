# Estado do projeto

Atualizado em 30/11/2026. A [política de fonte única](fonte-unica-obm.md) governa toda coleta de dados observados.

## Fluxo atual

**OBM → coletor Java → SQLite → analisador Python → interface Streamlit.** O coletor busca um ticker exato no catálogo OBM, identifica se é ação, BDR, FII ou ETF, registra o ativo e coleta preços paginados. Para ações, também armazena as séries de `/fundamentals`, com origem e período. O Python calcula médias e máximas dos preços. A interface lê o banco local.

| Parte | Situação |
| --- | --- |
| Banco SQLite | Migrações até `V007__obm_fundamentals.sql`, com cadastro, preços, fundamentos, resultados e logs. |
| Coleta OBM | Cadastro e preços para ações, BDRs, FIIs e ETFs; fundamentos para ações. Consulte [coleta OBM](coleta-obm.md). |
| Indicadores locais | Cinco fórmulas preservadas; só executam quando houver contas contábeis verificáveis da OBM. Consulte [MVP 3](indicadores-mvp3.md). |
| DCF | Motor de três cenários preservado; depende de DRE e dívida líquida calculada a partir de contas OBM. Consulte [MVP 4](valuation-mvp4.md). |
| Interface | Cadastro, preços, fundamentos OBM, indicadores locais disponíveis, valuation, watchlist e logs. Consulte [MVP 5](interface-mvp5.md). |
| MVP 6 | Atualização coordenada, backup e restauração ainda pendentes. |

O importador manual, os dados tabulares de exemplo e o piloto preparado da CVM foram removidos. Bancos locais criados antes dessa mudança são preservados, mas a interface e as novas análises ignoram observações que não vieram da OBM. Para começar sem dados antigos, crie `data/obm.db` conforme o [README](../README.md).

## Limite atual

Em 30/11/2026, a OBM informou 2.709 pregões de WEGE3 desde 2016; uma coleta de cinco anos registrou 1.248 preços. Isso comprova cobertura para esse ticker, não para todos. A rota `/statements` de WEGE3/2025 retornou `lines: []`; portanto, não há contas para os indicadores locais ou DCF nesse período. A rota `/fundamentals` retornou métricas da OBM e elas aparecem com essa identificação.

## Próxima tarefa

Validar a cobertura de `/statements` em ações e períodos adicionais. Se a OBM entregar linhas contábeis completas, implementar a ingestão com unidade, revisão, origem e testes de reconciliação. Enquanto isso, ampliar apenas os recursos que a OBM efetivamente fornece, como proventos e eventos corporativos, respeitando as cotas do plano.
