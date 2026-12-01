# Fonte única de dados: OBM

Atualizado em 30/11/2026. Este documento define o contrato de ingestão do projeto a partir desta decisão. O [estado do projeto](estado-do-projeto.md) registra o que já funciona no código.

## Decisão

A **API da OBM é a única integração externa para dados observados**. Cadastro de ativos, preços, proventos, indicadores e demonstrativos só podem entrar pelo JSON dessa API. Não haverá importação manual de TSV/CSV, leitura de ZIP, consulta direta à CVM/B3/brapi ou fallback silencioso para outra fonte. A OBM pode informar CVM ou B3 como origem primária; isso é metadado da resposta, não autorização para o aplicativo acessar esses serviços diretamente.

SQLite continua sendo o armazenamento local e o Python continua calculando estatísticas e cenários a partir dos dados nele guardados. Premissas de valuation fornecidas pelo usuário são parâmetros de análise, não uma fonte externa de dados observados. O aplicativo pode ser aberto sem rede para ler o que já foi coletado; atualizar dados exige a OBM.

## Escopo por ticker

O usuário informa um **ticker B3 em maiúsculas**. O coletor o valida no catálogo da OBM, identifica a classe do ativo e cadastra seus dados básicos antes de baixar o histórico. Não se exige que ele já exista no SQLite. A meta é aceitar qualquer ticker de **ação, BDR, FII ou ETF** que a chave possa consultar no catálogo OBM; ticker inexistente, ambíguo ou fora da cobertura recebe erro explícito. A fonte não garante a mesma profundidade histórica para todos os ativos.

| Classe | Cadastro e preços | Informação adicional | Análise aplicável |
| --- | --- | --- | --- |
| Ação | `/v1/equities/{ticker}` e `/prices` | `/fundamentals`, `/statements`, `/corporate-events` | Preços, indicadores com origem identificada e DCF somente com insumos suficientes. |
| BDR | `/v1/bdrs/{ticker}` e `/prices` | Dados disponíveis da própria classe | Preços; não tratar como demonstrações da empresa estrangeira. |
| FII | `/v1/fiis/{ticker}` e `/prices` | Rendimentos e informes próprios da classe | Preços e métricas próprias; não aplicar DCF de empresa industrial. |
| ETF | `/v1/etfs/{ticker}` e `/prices` | Carteira e índice quando disponíveis | Preços e métricas próprias; não aplicar DCF de empresa. |

A [busca `/v1/search`](https://api.obm.com.br/docs/tag/busca/get-v1-search) localiza ativos e suas classes; as [rotas de ações e BDRs](https://obm.com.br/api/acoes), [FIIs](https://obm.com.br/api/fiis) e [ETFs](https://obm.com.br/api/etfs) são distintas. O tipo da resposta deve controlar quais seções da interface e quais cálculos ficam habilitados.

## Contrato de ingestão

1. Ler `OBM_API_KEY` de variável de ambiente ou `.env` local ignorado pelo Git. Nunca registrar a chave em URL, log, banco ou documentação.
2. Consultar o cadastro na OBM, exigir ticker exato e registrar classe, nome, moeda e campos realmente fornecidos. Dados ausentes permanecem nulos.
3. Coletar preços por intervalo com `start`, `end`, `page` e `page_size`, percorrendo todas as páginas. Confirmar `meta.total`, datas, duplicatas e a base dos preços. Preservar fechamento bruto e ajustado separadamente; `high` é bruto. [Contrato de preços](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-prices).
4. Para ações, consultar fundamentos e demonstrativos pela OBM. Valor ou conta ausente não vira zero; demonstrativo com `lines: []` não gera contas artificiais. Indicadores calculados pela OBM devem ser identificados como **OBM**, separados dos calculados localmente.
5. Salvar URI sem credencial, instante da coleta, `source`, `reference_date`, checksum do JSON e, quando fornecidos, URL e hash do documento original. Cada coleta deve ser transacional e registrar sucesso ou erro. Uma resposta revisada não deve substituir silenciosamente a anterior.
6. Respeitar cotas e `Retry-After`, com mensagens claras para 401, 403, 404, 422, 429 e indisponibilidade. O [plano Free publicado](https://obm.com.br/api/planos) informa limites de 10 chamadas/minuto, 200/dia e 3.000/mês; verificar as condições vigentes antes de aumentar volume.

## Limites comprovados e regra para dados incompletos

Em 30/11/2026, uma consulta de WEGE3 entre 01/01/2016 e 30/11/2026 informou 2.709 pregões. A carga real de cinco anos gravou 1.248 preços. Isso confirma cobertura histórica para **WEGE3**, sem prometer dez anos para todo ticker.

Na mesma data, `/v1/equities/WEGE3/statements?period=2025-12-31` devolveu duas DFPs com links de origem, porém `lines` vazio. `/fundamentals` devolveu indicadores e séries calculadas pela OBM. Assim, **demonstrativos detalhados e cálculos locais que dependem das contas ficam indisponíveis** até a OBM devolver linhas verificáveis para aquele ticker/período. O aplicativo deve mostrar essa ausência, sem recorrer a CSV/TSV ou à CVM diretamente. Premissas de DCF não substituem demonstrações ausentes.

## Estado da migração

- **Concluído:** descoberta e cadastro pelo ticker, classificação em quatro tipos, preços paginados e fundamentos OBM para ações, com proveniência no SQLite.
- **Concluído:** remoção do comando `import-tsv`, parsers, script de preparação da CVM e dados tabulares versionados. Interface e analisador ignoram observações antigas de outros provedores. Bancos locais anteriores não são apagados pela migração.
- **Pendente:** ingestão de linhas de demonstrativos OBM quando a rota fornecer contas verificáveis, incluindo unidade, revisão e documentos originais. Até lá, indicadores locais e DCF ficam indisponíveis em bancos novos.
- **Pendente:** ingestão de proventos e eventos corporativos da OBM; a política de fonte única já se aplica a essas futuras funções.

Consulte o [estado do projeto](estado-do-projeto.md) para a próxima tarefa.
