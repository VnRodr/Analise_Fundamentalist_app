# Fonte única de dados: OBM

Atualizado em 19/12/2026. Este documento define o contrato de ingestão do projeto. O [estado do projeto](estado-do-projeto.md) registra o que já funciona no código.

## Decisão

A **API da OBM é a única integração externa para dados observados**. Cadastro de ativos, preços e fundamentos entram pelo JSON dessa API. Se forem adicionados outros dados no futuro, também deverão vir dela. Não há importação manual de arquivos, consulta direta à CVM/B3/brapi ou fallback para outra fonte. A OBM pode informar CVM ou B3 como origem primária; isso é metadado da resposta, não autorização para o aplicativo acessar esses serviços diretamente.

SQLite armazena as respostas validadas e o Python calcula estatísticas de preços a partir dos dados nele guardados. O aplicativo pode ser aberto sem rede para ler o que já foi coletado; atualizar dados exige a OBM.

O Python também calcula Graham e pode calcular [EBITDA de 12 meses](calculo-ebitda.md) quando o valor publicado estiver ausente e houver insumos compatíveis. Isso não introduz outra fonte externa: os dados observados continuam vindo exclusivamente da OBM. Resultados derivados são identificados como calculados e não substituem as observações no SQLite.

## Escopo por ticker

O coletor recebe um **ticker B3 em maiúsculas**. A [interface](tela-historico-ativos.md) permite pesquisar pelo nome ou ticker na OBM, selecionar um resultado e coletar pelo ticker exato escolhido. O coletor valida o ativo no catálogo da OBM, identifica sua classe e cadastra seus dados básicos antes de baixar o histórico. Não se exige que ele já exista no SQLite. A meta é aceitar qualquer ticker de **ação, BDR, FII ou ETF** que a chave possa consultar no catálogo OBM; ticker inexistente, ambíguo ou fora da cobertura recebe erro explícito. A fonte não garante a mesma profundidade histórica para todos os ativos.

| Classe | Cadastro e preços | Informação adicional implementada | Análise aplicável |
| --- | --- | --- | --- |
| Ação | `/v1/equities/{ticker}` e `/prices` | `/fundamentals` | Estatísticas de preços, fundamentos recebidos e cálculos locais quando há insumos compatíveis. |
| BDR | `/v1/bdrs/{ticker}` e `/prices` | Nenhuma | Estatísticas de preços. |
| FII | `/v1/fiis/{ticker}` e `/prices` | Nenhuma | Estatísticas de preços. |
| ETF | `/v1/etfs/{ticker}` e `/prices` | Nenhuma | Estatísticas de preços. |

A [busca `/v1/search`](https://api.obm.com.br/docs/tag/busca/get-v1-search) localiza ativos e suas classes; as [rotas de ações e BDRs](https://obm.com.br/api/acoes), [FIIs](https://obm.com.br/api/fiis) e [ETFs](https://obm.com.br/api/etfs) são distintas. O tipo da resposta controla quais informações ficam disponíveis na interface.

## Contrato de ingestão

1. Ler `OBM_API_KEY` de variável de ambiente ou `.env` local ignorado pelo Git. Nunca registrar a chave em URL, log, banco ou documentação.
2. Consultar o cadastro na OBM, exigir ticker exato e registrar classe, nome, moeda e campos realmente fornecidos. Dados ausentes permanecem nulos.
3. Coletar preços por intervalo com `start`, `end`, `page` e `page_size`, percorrendo todas as páginas. Confirmar `meta.total`, datas, duplicatas e a base dos preços. Preservar fechamento bruto e ajustado separadamente; `high` é bruto. [Contrato de preços](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-prices).
4. Para ações, consultar `/fundamentals` pela OBM. Valor ausente não vira zero. A origem **OBM** das métricas recebidas deve ser preservada no armazenamento, separada da identificação dos resultados calculados localmente.
5. Salvar URI sem credencial, instante da coleta, origem, `reference_date` quando fornecida e checksum do JSON. Cada coleta deve ser transacional e registrar sucesso ou erro. Uma resposta revisada não deve substituir silenciosamente a anterior.
6. Respeitar cotas e `Retry-After`, com mensagens claras para 401, 403, 404, 422, 429 e indisponibilidade. O [plano Free publicado](https://obm.com.br/api/planos) informa limites de 10 chamadas/minuto, 200/dia e 3.000/mês; verificar as condições vigentes antes de aumentar volume.

## Limites comprovados e regra para dados incompletos

Em 30/11/2026, uma consulta de WEGE3 entre 01/01/2016 e 30/11/2026 informou 2.709 pregões. A carga real de cinco anos gravou 1.248 preços. Isso confirma cobertura histórica para **WEGE3**, sem prometer dez anos para todo ticker.

Na mesma data, `/fundamentals` devolveu indicadores e séries calculadas pela OBM. O coletor guarda essas métricas com a origem indicada. `/statements` não faz parte do fluxo de coleta implementado.

## Estado da implementação

- **Concluído:** descoberta e cadastro pelo ticker, classificação em quatro tipos, preços paginados e fundamentos OBM para ações, com proveniência no SQLite.
- **Concluído:** remoção dos importadores de arquivos, dos cálculos contábeis legados e das migrações SQLite. O banco novo é criado a partir de `schema.sql`. Arquivos de bancos anteriores não são apagados; um esquema incompatível exige um arquivo novo.
- **Concluído:** pesquisa por nome/ticker e gráficos históricos de 5 a 10 anos na interface, a partir dos preços OBM persistidos no SQLite.
- **Pendente:** atualização em segundo plano e progresso da coleta na interface. A política de fonte única também se aplica a qualquer futura coleta adicional.

Consulte o [estado do projeto](estado-do-projeto.md) para a próxima tarefa.
