# Processo de desenvolvimento

Este documento adapta práticas de produto, UX, arquitetura e qualidade ao escopo atual: uma aplicação local, de usuário único, com coleta pela OBM, persistência SQLite, análise Python e interface Streamlit. Ele complementa o [estado do projeto](estado-do-projeto.md), a [política de fonte única](fonte-unica-obm.md) e a [documentação da interface](interface-mvp5.md).

## Princípios e limites do projeto

- Planejar o trabalho em incrementos pequenos, com objetivo, critérios de aceite e resultado demonstrável. O formato Scrum pode ser usado de maneira leve; não há necessidade de cerimônias ou papéis fixos em um projeto individual.
- Tratar a OBM como única API externa de dados financeiros. Java é o cliente/coletor CLI; a aplicação não expõe hoje uma API HTTP própria.
- Manter as fronteiras atuais: Java coordena coleta e gravação; SQLite é o contrato local; Python calcula análises; Streamlit apresenta e solicita operações.
- Usar OpenPencil para especificar mudanças relevantes de tela antes de implementá-las. Ajustes pequenos de texto, espaçamento ou correção visual podem seguir diretamente no Streamlit quando o comportamento e o padrão visual já estiverem definidos. A documentação e o código continuam sendo as fontes do comportamento real.
- Não apresentar fundamento publicado pela OBM como cálculo próprio, nem resultado matemático como recomendação de investimento.

## Priorização e planejamento do MVP

Priorize primeiro integridade dos dados, coleta utilizável e interpretação correta; depois conveniência e refinamentos visuais. Para cada incremento, classifique os itens:

| Prioridade | Significado neste projeto |
| --- | --- |
| Must | Sem isso, o fluxo principal ou a confiança nos dados falha. Ex.: validar resposta OBM, persistir sem corrupção, distinguir dado ausente de zero. |
| Should | Melhora importante, mas o fluxo central ainda funciona sem ela. Ex.: progresso da coleta ou melhor navegação entre ativos. |
| Could | Conveniência ou acabamento que pode esperar. Ex.: preferências visuais adicionais. |
| Won't this increment | Fora do incremento atual; registrar a razão e reavaliar no planejamento seguinte. |

O roadmap vigente está em [estado do projeto](estado-do-projeto.md). Não se deve declarar um MVP concluído apenas porque sua tela existe: seus requisitos Must precisam estar implementados e aceitos.

## Requisitos, casos de uso e aceite

Registre requisitos com identificadores estáveis (`RF-…` e `RNF-…`) quando iniciarem uma funcionalidade. Requisitos descrevem comportamento observável e evitam prescrever detalhes de implementação sem necessidade. Cada requisito deve apontar para um ou mais critérios verificáveis.

### Exemplo de caso de uso: pesquisar e coletar um ativo

- **Ator:** usuário local.
- **Pré-condições:** ambiente preparado; chave OBM configurada para atualizar dados; banco SQLite disponível ou passível de criação.
- **Fluxo principal:** usuário pesquisa por nome ou ticker; escolhe um resultado inequívoco; solicita o intervalo; o Java valida o ticker na OBM, percorre as páginas de preços e, para ações, coleta fundamentos; grava os dados e o resultado da coleta no SQLite; a interface atualiza a visualização.
- **Alternativas e falhas:** resultado vazio ou ambíguo; ticker fora da cobertura; chave inválida; limite da API; resposta inválida; falha parcial de rede; banco incompatível. A mensagem deve indicar a falha sem expor a chave e sem apresentar uma coleta incompleta como sucesso.
- **Pós-condição:** dados validados e rastreáveis estão persistidos, ou existe um erro de coleta identificável sem registros parciais tratados como completos.

### Requisitos funcionais atuais (resumo)

- **RF-01 — Descobrir ativo:** pesquisar na OBM por nome/ticker e permitir selecionar um resultado identificado por ticker e classe.
- **RF-02 — Coletar dados:** obter cadastro e preços paginados de ações, BDRs, FIIs e ETFs disponíveis à chave; obter fundamentos OBM para ações.
- **RF-03 — Persistir e rastrear:** armazenar dados validados no SQLite com período, moeda, origem, URI sem segredo, checksum e instante da coleta quando fornecidos/disponíveis.
- **RF-04 — Analisar preços:** calcular médias, máximas e séries históricas somente a partir dos preços armazenados, respeitando intervalo e base bruta/ajustada.
- **RF-05 — Consultar indicadores:** apresentar fundamentos OBM e seus períodos; distinguir ausente de zero e aplicar filtros sem alterar os dados persistidos.
- **RF-06 — Estimar Graham:** apresentar o cálculo apenas quando os dados e as datas forem compatíveis, identificando premissas e limites, sem promessa ou recomendação.
- **RF-07 — Registrar preferências locais:** permitir gerir a watchlist local sem tratá-la como fonte financeira ou recomendação.

Os requisitos completos devem ser expandidos quando o escopo correspondente for planejado; este resumo não substitui os contratos detalhados de [coleta OBM](coleta-obm.md), [histórico](tela-historico-ativos.md) e [interface](interface-mvp5.md).

### Requisitos não funcionais

- **RNF-01 — Integridade:** dinheiro permanece decimal exato; `NULL` é dado ausente; SQL usa parâmetros; falhas não deixam coleta parcial com aparência de completa.
- **RNF-02 — Segurança:** chave OBM vem de ambiente/`.env` local ignorado pelo Git; não aparece em argumentos, logs, URI gravada ou capturas compartilhadas.
- **RNF-03 — Rastreabilidade:** dados externos mantêm a proveniência disponível e erros de coleta são consultáveis.
- **RNF-04 — Uso local:** sem servidor, autenticação multiusuário ou dependência de rede para consultar dados já armazenados; rede é necessária para atualizar.
- **RNF-05 — Usabilidade e acessibilidade:** rótulos claros, navegação por teclado, foco perceptível, contraste legível, estados da interface explícitos e tabelas legíveis em diferentes larguras.
- **RNF-06 — Manutenibilidade:** respeitar separação Java/Python/SQLite/Streamlit, organização por domínio e funções/módulos coesos; evitar duplicar regras financeiras na interface.
- **RNF-07 — Versões reproduzíveis:** fixar ferramentas via `mise.toml` e `mise.lock`; seguir as instruções do [README](../README.md).

## Regras de negócio que orientam implementação e aceite

1. OBM é a única fonte externa de dados financeiros observados; não há fallback para CSV, CVM, B3 ou outra API.
2. A classe do ativo determina quais rotas e dados se aplicam. Fundamentos estão disponíveis no fluxo implementado somente para ações.
3. Preços brutos e ajustados são séries distintas. Máximas e médias precisam identificar a base e o intervalo usados; não se criam pregões artificiais.
4. Valores ausentes não viram zero e não devem desaparecer silenciosamente quando afetarem um cálculo.
5. Republicações e revisões não substituem silenciosamente a proveniência de uma resposta anterior.
6. O número de Graham é uma regra matemática limitada, requer entradas compatíveis e não equivale a análise completa nem recomendação.
7. A watchlist guarda uma preferência local do usuário; não representa consulta à API, disponibilidade de dados ou indicação de compra.

## Design de telas e critérios UX

Para uma tela ou fluxo relevante, documente objetivo, ator, entrada, saída, estados e critérios de aceite; então desenhe os estados no OpenPencil antes do código. O arquivo de design deve ser referenciado na tarefa/documentação, com componentes e tokens reutilizados. A proporção áurea/Fibonacci pode orientar ritmo e espaçamento quando fizer sentido visual; não é regra rígida nem substitui testes de leitura, responsividade ou acessibilidade.

Considere os seguintes estados, conforme aplicáveis à seção:

| Estado | Comportamento esperado |
| --- | --- |
| Vazio | Explicar por que não há dados e indicar uma próxima ação possível, como pesquisar ou coletar. |
| Carregando | Dar retorno imediato durante pesquisa/coleta; usar skeleton apenas para conteúdo que realmente está sendo carregado. Coleta longa deve informar progresso quando o fluxo assíncrono for implementado. |
| Sucesso | Mostrar resultado, período e unidade; informar quando uma atualização terminou. |
| Erro/limite | Explicar o problema e a ação de recuperação; preservar dados locais existentes. |
| Sem permissão | Explicar qual credencial ou acesso é necessário sem revelar segredo. Em operação local, não simular papéis de usuário inexistentes. |
| Muitos dados | Manter busca, filtros, rolagem/paginação e cabeçalhos legíveis; decidir paginação com base no volume e no desempenho observado. |

Use WCAG 2.2 nível AA como referência para contraste, teclado, foco, identificação e compreensão de controles. Não dependa apenas de cor para representar alta/queda/erro; associe texto ou ícone. Aplique heurísticas de Nielsen, sobretudo visibilidade do estado, correspondência com o vocabulário financeiro, prevenção/recuperação de erros, consistência e reconhecimento em vez de memorização. Use cores semânticas de forma consistente e verifique contraste também para vermelho e verde.

Componentize elementos que se repetem ou têm comportamento/estados próprios (por exemplo, cartão de indicador e seletor de período). Mantenha variações como propriedades explícitas. Animações são opcionais, discretas, não podem bloquear tarefas e devem respeitar preferência por movimento reduzido quando aplicável.

SEO não é requisito para a interface Streamlit local, que não é destinada à indexação pública. Reavalie apenas se o produto ganhar páginas públicas.

### Critérios de aceite para telas

- O fluxo corresponde aos requisitos e ao design aprovado para a tarefa; exceções são registradas.
- Vazio, carregamento, sucesso e erro estão cobertos; estado de permissão e grande volume são cobertos quando aplicáveis.
- Controles têm nomes compreensíveis, funcionam por teclado e mostram foco; informação não depende só de cor.
- Layout continua legível em larguras estreitas e com textos/dados longos; tabelas permitem localizar os dados sem esconder filtros importantes.
- Valores exibidos preservam período, moeda/unidade, semântica de ausência e contexto da base usada.

## Modelagem e implementação técnica

Antes de ampliar domínio, identifique entidades e casos de uso no fluxo existente e registre relações e invariantes. Como referência, os conceitos atuais incluem ativo, cotação, fundamento OBM, coleta/log e item da watchlist. O esquema SQLite em `java-collector/src/main/resources/schema.sql` é o contrato compartilhado; documente alterações de esquema, chaves, unicidade, nulabilidade e impacto em bancos existentes. Não introduza migrações automáticas sem requisito e decisão explícita.

No Java, mantenha os módulos por objeto/domínio (`model`, `repository`, `service`) e separe cliente HTTP, parser/validação, persistência e coordenação dos casos de uso. Em Python, mantenha cálculos e consultas fora da camada Streamlit. A interface não deve duplicar regras de domínio.

Use princípios de DDD de forma proporcional: vocabulário consistente, regras junto ao domínio apropriado e limites claros entre coleta, persistência, análise e apresentação. Aplique SOLID e Clean Code como guias para coesão, dependências explícitas e mudanças localizadas, sem criar abstrações genéricas sem caso de uso. Valide dados externos na fronteira, use timeouts e tratamento explícito de limites/erros, minimize dados sensíveis e evite registrar credenciais.

### Contrato HTTP e documentação

O projeto consome a API OBM; seus endpoints, parâmetros, paginação, autenticação, limites e tratamento de erros são documentados em [coleta OBM](coleta-obm.md) e na documentação oficial da OBM. OpenAPI/Swagger passa a ser critério se o projeto criar uma API HTTP própria; não se deve criar um servidor apenas para cumprir esse item.

## Testes e verificação

Cada requisito implementado deve ter evidência de verificação adequada. Preferir testes automatizados para cálculos, validação, persistência e contratos; manter cenários negativos e dados ausentes. Categorias aplicáveis:

- Unitários: regras financeiras, conversões e validações.
- Integração: cliente OBM com respostas controladas, repositórios SQLite e transações.
- Contrato/API: parâmetros, paginação, limites e parsing; não depender de chamada real à OBM em testes comuns.
- Interface: comportamento dos filtros, estados e componentes relevantes.
- E2E: fluxo pesquisa → coleta → SQLite → análise → tela, quando houver ambiente automatizável.
- Responsividade e acessibilidade: larguras representativas, navegação por teclado, foco, contraste e nomes acessíveis.
- Permissões/segurança: configuração ausente/inválida, proteção de segredo e acesso local efetivamente existente.
- Negativos e regressão: falha de rede, 401/403/404/422/429, JSON inválido, coleta parcial, banco incompatível, ticker sem dados e regressões já corrigidas.

Nem toda alteração requer todas as categorias. O autor declara quais executou e quais não se aplicavam. Antes de publicar mudança de código, realizar pelo menos as verificações de build/compilação e testes pertinentes à área modificada; não afirmar sucesso se a execução falhar ou não for possível.

## Revisão e entrega

Use esta lista por mudança destinada ao remoto; adapte-a ao risco e descreva exceções na revisão:

1. Code review: conferir escopo, requisitos, arquitetura, legibilidade, regressões e documentação.
2. Build: confirmar compilação/empacotamento dos módulos tocados.
3. Análise estática: executar os linters/analisadores configurados; registrar se ainda não há ferramenta configurada para aquela linguagem.
4. Segurança: procurar segredo exposto, SQL inseguro, dados sensíveis em logs e validação insuficiente de entrada externa.
5. Testes: executar unitários e integração pertinentes; executar E2E, responsividade e acessibilidade para mudanças de tela/fluxo quando houver suporte.
6. Aprovação: revisar a mudança e aguardar aprovação humana quando o fluxo de colaboração ou publicação exigir. Não fazer push/deploy em nome do usuário sem autorização correspondente.
7. Monitoramento/logs: como o app é local e ainda não tem monitoramento remoto, conferir logs de coleta, mensagens de erro e ausência de segredos; definir monitoramento quando surgir serviço hospedado.

O histórico de commits deve usar mensagens claras e convencionais, por exemplo `feat(indicators): add fiscal period filter`, `fix(ui): prevent indicator labels from truncating` e `docs: define development workflow`.

## Papéis de trabalho

As responsabilidades abaixo são funções de revisão, não exigência de uma equipe ou de agentes separados. Em trabalho individual, a mesma pessoa pode cobri-las em sequência; delegação só faz sentido quando reduz risco ou paraleliza tarefas independentes.

| Papel | Responsabilidade no contexto atual |
| --- | --- |
| Produto | Objetivo, usuário, prioridade, requisitos e critérios de aceite. |
| Arquitetura | Fronteiras Java/Python/SQLite/Streamlit, modelo de dados, segurança e decisões técnicas. |
| UX/UI | Fluxos, OpenPencil, estados, acessibilidade, consistência visual e responsividade. |
| Backend/coleta | Integração OBM, validação, domínio, SQL e logs no coletor Java. |
| Análise/frontend | Consultas e cálculos Python, interface Streamlit e estados reativos. |
| QA | Estratégia de teste, cenários negativos, regressão, acessibilidade e evidências de aceite. |

Não são necessários agentes autônomos, infraestrutura de permissões multiusuário ou uma API própria por causa desta divisão de responsabilidades.
