# Orientações para agentes — Análise Fundamentalista

## Comunicação e fontes

- Responda em português do Brasil. Use inglês para código, nomes de classes, funções, variáveis e colunas já definidos.
- Seja direto. Explique o que mudou, como verificou e qualquer limitação relevante.
- A especificação funcional e técnica está em `documentacao_analise_fundamentalista_v1.docx`. O `README.md` descreve os comandos executáveis. Consulte ambos antes de mudar arquitetura, modelo de dados ou escopo.
- Se o código, o README e a especificação divergirem, identifique a divergência e corrija a parte apropriada à tarefa. Não invente uma decisão financeira para esconder uma ambiguidade.
- Crie ou altere os arquivos necessários para a tarefa solicitada; evite arquivos e abstrações sem uso concreto.
- Use `mise.toml` e `mise.lock` como fonte das versões de Java, Python e Gradle. Prepare o ambiente com `mise install --locked java python gradle` e execute ferramentas via `mise exec --`.

## Objetivo e estágio do projeto

- Aplicação **local, para um usuário**, que preserva demonstrações financeiras e preços históricos, calcula indicadores, compara empresas e estima valuation com premissas explícitas.
- Ferramenta educacional e analítica. Não gere recomendação automática de compra ou venda nem apresente valor estimado como preço garantido.
- O MVP 1 contém estrutura, migração SQLite, importação manual Java de TSV, leitura Python, testes e um piloto com a DFP consolidada de 2025 da WEG, documentado em `docs/piloto-cvm-wege3.md`. O arquivo `data/sample_financials.tsv` continua sendo um exemplo fictício.
- O MVP 2 inclui coleta Java de preços históricos diários pela brapi, com logs, retries e `request_uri`, e resumo Python de fechamentos e máximas por período; veja `docs/coleta-brapi.md`. O MVP 3 calcula cinco indicadores Python a partir do piloto CVM; veja `docs/indicadores-mvp3.md`. O MVP 4 calcula três cenários DCF com premissas explícitas e sensibilidade; veja `docs/valuation-mvp4.md`. O MVP 5 oferece interface Streamlit, comparador e watchlist; veja `docs/interface-mvp5.md`. O MVP 6 (atualização coordenada e backup) ainda está no roadmap.
- O piloto real usa uma empresa não financeira e dados oficiais. Bancos e seguradoras ficam fora do DCF tradicional do MVP.

## Fronteiras da arquitetura

- **Java 21 + Gradle (`java-collector/`)**: clientes de fontes externas, importação de arquivos, validação estrutural, escrita dos dados observados e logs. Não calcula indicadores ou valuation.
- No coletor Java, organize cada objeto em `modules/` com pacote próprio, como `modules/datasource/{model,repository,service}`. Use nomes de pacote em minúsculas. Repositórios concentram SQL da entidade; serviços coordenam casos de uso e transações; parsers transformam arquivos em objetos de domínio. Mantenha `.gitkeep` nas subpastas ainda sem implementação e não crie classes vazias para funcionalidades futuras.
- **SQLite (`database/migrations/`, `data/`)**: contrato local compartilhado entre Java e Python. Uma única sequência de migrações versiona o esquema; hoje `MigrationService` no coletor as aplica.
- **Python (`python-analyzer/`)**: lê dados observados, calcula indicadores, comparações e valuation, e grava resultados derivados, execuções de análise e preferências locais da watchlist. Não chama APIs financeiras externas.
- **Streamlit (`interface/`)**: apresenta dados e recebe parâmetros. Aciona funções locais do analisador Python; regras financeiras ficam no analisador.
- A integração é por banco SQLite e processos locais. Não introduza servidor HTTP, autenticação multiusuário, Docker ou microsserviços sem novo requisito.
- A interface planejada é Streamlit; tarefas de banco, coleta ou análise não dependem de desenho prévio de telas.

## Dados e regras financeiras

- Preserve fonte, URI, checksum, data de coleta, período, publicação, escopo, moeda, unidade e revisão. Uma republicação não substitui silenciosamente a versão anterior.
- Mantenha valores financeiros em representação decimal exata: texto decimal no SQLite e `BigDecimal`/`Decimal` nos cálculos. `NULL` significa dado ausente, nunca zero. Não use `float` para dinheiro.
- Use datas ISO 8601, chaves estrangeiras, índices e restrições apropriadas. Habilite `foreign_keys`, WAL e `busy_timeout` nas conexões conforme o contrato existente.
- Valide arquivos externos antes de gravar. Use parâmetros vinculados em SQL e transações para que falhas não deixem períodos parciais com aparência de completos.
- Indicadores devem registrar fórmula, versão, unidade, período e sinalizadores de qualidade. Trate denominador nulo ou não positivo, lucro negativo e períodos não comparáveis explicitamente.
- DCF exige premissas reproduzíveis; valor terminal por crescimento perpétuo só é válido com WACC maior que `g`. Registre cenário, data de referência, versões e limites do modelo.
- Segredos e tokens de API ficam em variáveis de ambiente ou arquivo local ignorado pelo Git. Nunca os registre em logs ou exemplos versionados.

## Fluxo de trabalho

1. Leia o trecho relevante da especificação, o README e os arquivos afetados. Identifique o requisito funcional e a etapa do roadmap que a tarefa atende.
2. Implemente a menor mudança que entregue o comportamento solicitado de ponta a ponta, respeitando as fronteiras dos módulos e o esquema versionado.
3. Adicione testes quando verificarem uma regra financeira, integridade de dados, importação, migração ou contrato entre módulos. Use casos nulos, negativos e revisões quando forem relevantes.
4. Execute as verificações relacionadas à mudança. Para Java: em `java-collector`, `mise exec -- gradle test`. Para Python: em `python-analyzer`, `mise exec -- python -m pytest`. Se alterar o contrato SQLite, verifique o fluxo Java → SQLite → Python com banco temporário.
5. Entregue um resumo do que foi feito, dos testes executados e do que permaneceu sem validação. Não declare um fluxo concluído se não conseguiu executá-lo.

## Interface

- Ao implementar Streamlit, mostre fonte, período, moeda, unidade, fórmula e avisos de qualidade junto aos dados apresentados.
- Trate estados de ausência de dados, atualização em andamento e erro com mensagens claras. Mantenha navegação e formulários acessíveis por teclado e com rótulos compreensíveis.
- A interface não deve recalcular indicadores ou valuation; exiba os resultados produzidos pelo módulo Python.
