# Orientações para agentes — Análise Fundamentalista

## Comunicação e fontes

- Responda em português do Brasil. Use inglês para código, nomes de classes, funções, variáveis e colunas já definidos.
- Seja direto. Explique o que mudou, como verificou e qualquer limitação relevante.
- A [política de fonte única](docs/fonte-unica-obm.md) define a arquitetura de ingestão atual. O `README.md` descreve os comandos executáveis. `documentacao_analise_fundamentalista_v1.docx` é o escopo histórico; suas referências a outras fontes foram substituídas pela política OBM.
- `docs/estado-do-projeto.md` registra o estágio e a próxima tarefa. Compare-o com o código antes de trabalhar e atualize-o quando uma etapa mudar.
- `docs/processo-de-desenvolvimento.md` define como adaptar requisitos, critérios de aceite, UX, arquitetura, testes e revisão ao escopo local deste repositório.
- Se o código, o README e a política OBM divergirem, identifique a divergência e corrija a parte apropriada à tarefa. Não invente uma decisão financeira para esconder uma ambiguidade.
- Crie ou altere os arquivos necessários para a tarefa solicitada; evite arquivos e abstrações sem uso concreto.
- Use `mise.toml` e `mise.lock` como fonte das versões de Java, Python e Gradle. Prepare o ambiente com `mise install --locked java python gradle` e execute ferramentas via `mise exec --`.

## Objetivo e estágio do projeto

- Aplicação **local, para um usuário**, que consulta tickers B3 disponíveis na OBM, preserva preços e fundamentos recebidos e calcula apenas análises sustentadas pelos dados presentes.
- Ferramenta educacional e analítica. Não gere recomendação automática de compra ou venda nem apresente valor estimado como preço garantido.
- O coletor Java descobre ações, BDRs, FIIs e ETFs por `/v1/search`, lê cadastro e preços da OBM e registra origem, paginação, erros e `request_uri`; veja `docs/coleta-obm.md`. Para ações, lê também `/fundamentals` e guarda as séries fornecidas pela OBM.
- O parser manual de TSV/CSV, o piloto preparado de arquivos CVM e o comando `import-tsv` foram removidos. A OBM é a **única integração externa para dados observados**; não crie fallback para CVM, B3, brapi, arquivos ou entrada manual de contas financeiras.
- O analisador Python calcula médias e máximas a partir dos preços OBM guardados no SQLite, além de Graham e EBITDA quando há insumos compatíveis. Preserve a distinção entre valores publicados e calculados; veja `docs/calculo-ebitda.md`. Ausência de contas não autoriza inventar valores nem buscar outra fonte.

## Fronteiras da arquitetura

- **Java 21 + Gradle (`java-collector/`)**: cliente OBM, validação do JSON, escrita dos dados observados e logs.
- No coletor Java, organize cada objeto em `modules/` com pacote próprio, como `modules/datasource/{model,repository,service}`. Use nomes de pacote em minúsculas. Repositórios concentram SQL da entidade; serviços coordenam casos de uso e transações; parsers transformam JSON da OBM em objetos de domínio. Mantenha `.gitkeep` nas subpastas ainda sem implementação e não crie classes vazias para funcionalidades futuras.
- **SQLite (`java-collector/src/main/resources/schema.sql`, `data/`)**: contrato local compartilhado entre Java e Python. `SchemaInitializer` cria o esquema inicial; não há migrações automáticas. Bancos incompatíveis exigem um novo arquivo.
- **Python (`python-analyzer/`)**: lê observações, calcula estatísticas de preços, Graham e o EBITDA alternativo, e mantém as preferências locais da watchlist. Não chama APIs financeiras externas.
- **Streamlit (`interface/`)**: apresenta dados e recebe parâmetros. Aciona funções locais do analisador Python; regras financeiras ficam no analisador.
- A integração é por banco SQLite e processos locais. Não introduza servidor HTTP, autenticação multiusuário, Docker ou microsserviços sem novo requisito.
- A interface planejada é Streamlit; tarefas de banco, coleta ou análise não dependem de desenho prévio de telas.

## Dados e regras financeiras

- Preserve fonte, URI, checksum, data de coleta, período e moeda disponíveis nas respostas. Uma republicação não substitui silenciosamente a versão anterior.
- Mantenha valores financeiros em representação decimal exata: texto decimal no SQLite e `BigDecimal`/`Decimal` nos cálculos. `NULL` significa dado ausente, nunca zero. Não use `float` para dinheiro.
- Use datas ISO 8601, chaves estrangeiras, índices e restrições apropriadas. Habilite `foreign_keys`, WAL e `busy_timeout` nas conexões conforme o contrato existente.
- Valide respostas da OBM antes de gravar. Use parâmetros vinculados em SQL e transações para que falhas não deixem dados parciais com aparência de completos.
- Estatísticas de preços devem deixar clara a base usada (bruta ou ajustada), o intervalo e os pregões presentes. Não invente preços em dias sem negociação.
- Segredos e tokens de API ficam em variáveis de ambiente ou arquivo local ignorado pelo Git. Nunca os registre em logs ou exemplos versionados.

## Fluxo de trabalho

1. Leia o trecho relevante da especificação, o README e os arquivos afetados. Identifique o requisito funcional e a etapa do roadmap que a tarefa atende.
2. Implemente a menor mudança que entregue o comportamento solicitado de ponta a ponta, respeitando as fronteiras dos módulos e o esquema inicial.
3. Adicione testes quando verificarem uma regra de cálculo, integridade de dados, coleta ou contrato entre módulos. Use casos nulos, negativos e revisões quando forem relevantes.
4. Execute as verificações relacionadas à mudança. Para Java: em `java-collector`, `mise exec -- gradle test`. Para Python: em `python-analyzer`, `mise exec -- python -m pytest`. Se alterar o contrato SQLite, verifique o fluxo Java → SQLite → Python com banco temporário.
5. Entregue um resumo do que foi feito, dos testes executados e do que permaneceu sem validação. Não declare um fluxo concluído se não conseguiu executá-lo.
6. Ao final de tudo documente o que foi feito, mas apenas no final. Não documente durante a implementação do código.

## Interface

- A interface implementada usa Streamlit com ECharts; consulte [pesquisa e histórico de ativos](docs/tela-historico-ativos.md). A busca por nome/ticker chama o coletor Java, os preços são persistidos no SQLite e o Python calcula as estatísticas antes da visualização. Execute `mise exec -- gradle -p java-collector installDist` para preparar o executável usado pela tela.
- Ao implementar Streamlit, mostre período, moeda e avisos de qualidade junto aos dados apresentados. Preserve a fonte e a URI no SQLite para rastreabilidade, sem exibi-las nas tabelas de preços; a seção de logs pode mostrar a origem das coletas.
- Trate estados de ausência de dados, atualização em andamento e erro com mensagens claras. Mantenha navegação e formulários acessíveis por teclado e com rótulos compreensíveis.
- A interface apresenta as análises produzidas pelo Python e os fundamentos recebidos. Identifique resultados calculados no contexto apropriado, sem reintroduzir rótulos de fornecedor ou legendas redundantes removidos pelo usuário.
