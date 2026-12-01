# Orientações para agentes — Análise Fundamentalista

## Comunicação e fontes

- Responda em português do Brasil. Use inglês para código, nomes de classes, funções, variáveis e colunas já definidos.
- Seja direto. Explique o que mudou, como verificou e qualquer limitação relevante.
- A [política de fonte única](docs/fonte-unica-obm.md) define a arquitetura de ingestão atual. O `README.md` descreve os comandos executáveis. `documentacao_analise_fundamentalista_v1.docx` é o escopo histórico; suas referências a outras fontes foram substituídas pela política OBM.
- `docs/estado-do-projeto.md` registra o estágio e a próxima tarefa. Compare-o com o código antes de trabalhar e atualize-o quando uma etapa mudar.
- Se o código, o README e a política OBM divergirem, identifique a divergência e corrija a parte apropriada à tarefa. Não invente uma decisão financeira para esconder uma ambiguidade.
- Crie ou altere os arquivos necessários para a tarefa solicitada; evite arquivos e abstrações sem uso concreto.
- Use `mise.toml` e `mise.lock` como fonte das versões de Java, Python e Gradle. Prepare o ambiente com `mise install --locked java python gradle` e execute ferramentas via `mise exec --`.

## Objetivo e estágio do projeto

- Aplicação **local, para um usuário**, que consulta tickers B3 disponíveis na OBM, preserva preços e fundamentos recebidos e calcula apenas análises sustentadas pelos dados presentes.
- Ferramenta educacional e analítica. Não gere recomendação automática de compra ou venda nem apresente valor estimado como preço garantido.
- O coletor Java descobre ações, BDRs, FIIs e ETFs por `/v1/search`, lê cadastro e preços da OBM e registra origem, paginação, erros e `request_uri`; veja `docs/coleta-obm.md`. Para ações, lê também `/fundamentals` e guarda as séries fornecidas pela OBM separadas dos cálculos locais.
- O parser manual de TSV/CSV, o piloto preparado de arquivos CVM e o comando `import-tsv` foram removidos. A OBM é a **única integração externa para dados observados**; não crie fallback para CVM, B3, brapi, arquivos ou entrada manual de contas financeiras.
- O analisador Python ainda contém cinco fórmulas locais e DCF, mas eles exigem contas contábeis verificáveis. A resposta de WEGE3/2025 em `/statements` veio com `lines` vazio; nesse caso mostre ausência de dados. Bancos, seguradoras, BDRs, FIIs e ETFs ficam fora do DCF de empresa industrial.

## Fronteiras da arquitetura

- **Java 21 + Gradle (`java-collector/`)**: cliente OBM, validação do JSON, escrita dos dados observados e logs. Não calcula indicadores ou valuation.
- No coletor Java, organize cada objeto em `modules/` com pacote próprio, como `modules/datasource/{model,repository,service}`. Use nomes de pacote em minúsculas. Repositórios concentram SQL da entidade; serviços coordenam casos de uso e transações; parsers transformam JSON da OBM em objetos de domínio. Mantenha `.gitkeep` nas subpastas ainda sem implementação e não crie classes vazias para funcionalidades futuras.
- **SQLite (`database/migrations/`, `data/`)**: contrato local compartilhado entre Java e Python. Uma única sequência de migrações versiona o esquema; hoje `MigrationService` no coletor as aplica.
- **Python (`python-analyzer/`)**: lê dados observados, calcula indicadores, comparações e valuation, e grava resultados derivados, execuções de análise e preferências locais da watchlist. Não chama APIs financeiras externas.
- **Streamlit (`interface/`)**: apresenta dados e recebe parâmetros. Aciona funções locais do analisador Python; regras financeiras ficam no analisador.
- A integração é por banco SQLite e processos locais. Não introduza servidor HTTP, autenticação multiusuário, Docker ou microsserviços sem novo requisito.
- A interface planejada é Streamlit; tarefas de banco, coleta ou análise não dependem de desenho prévio de telas.

## Dados e regras financeiras

- Preserve fonte, URI, checksum, data de coleta, período, publicação, escopo, moeda, unidade e revisão. Uma republicação não substitui silenciosamente a versão anterior.
- Mantenha valores financeiros em representação decimal exata: texto decimal no SQLite e `BigDecimal`/`Decimal` nos cálculos. `NULL` significa dado ausente, nunca zero. Não use `float` para dinheiro.
- Use datas ISO 8601, chaves estrangeiras, índices e restrições apropriadas. Habilite `foreign_keys`, WAL e `busy_timeout` nas conexões conforme o contrato existente.
- Valide respostas da OBM antes de gravar. Use parâmetros vinculados em SQL e transações para que falhas não deixem dados parciais com aparência de completos.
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
