# Interface local (MVP 5)

A aplicação Streamlit lê o mesmo SQLite do coletor e do analisador. Para preparar o ambiente na raiz do repositório:

```bash
mise install --locked java python gradle
mise exec -- python -m pip install -e './python-analyzer[dev,ui]'
mise exec -- gradle -p java-collector installDist
```

Crie o banco `data/obm.db` e colete um ticker conforme o [guia da OBM](coleta-obm.md), ou use os botões da interface após preparar o executável Java acima:

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/obm.db"
```

Depois inicie a interface na raiz:

```bash
mise exec -- streamlit run interface/app.py --server.address 127.0.0.1
```

Abra o endereço local mostrado no terminal (normalmente `http://127.0.0.1:8501`). A interface usa o banco padrão `data/obm.db`; o caminho não é exibido nem editável na tela. A interface informa quando o arquivo não existe ou tem esquema incompatível. Nesse caso, use um novo banco; não há migração automática.

## Referência visual

A interface foi refeita a partir de [analise-b3.fig](design/analise-b3.fig), exportado do OpenPencil em 13/12/2026. O arquivo contém páginas de telas e de componentes, com versões desktop, mobile e estados alternativos. A cópia no repositório preserva a referência usada nesta implementação; os números do desenho são ilustrativos. A aplicação exibe os dados do SQLite.

A reorganização por ativo de 19/12/2026 reutiliza esses componentes e tokens. O arquivo `.fig` mantém a navegação anterior; a hierarquia vigente é a descrita abaixo.

O tema usa Inter, servida localmente em `interface/static/fonts/`, com a licença OFL junto à fonte. A configuração de arquivos estáticos em `.streamlit/config.toml` serve somente a pasta `interface/static/`. Cores, bordas e espaçamentos seguem os tokens de `interface/styles.css`: fundo cinza claro, painéis e cartões brancos, texto escuro e intervalos de 8, 13, 21 e 34 px. Verde/vermelho permanecem associados à direção dos dados quando interpretável.

Os componentes compartilhados de marca, barra de contexto, identidade do ativo, contagens e estados vazios ficam em `interface/ui.py`. O histórico interativo continua em `interface/indicator_history.py` e `interface/history_table/`. A formatação comum permanece em `interface/indicator_format.py`. O rodapé global com a mensagem de recomendação de investimento foi removido das telas.

A navegação tem quatro entradas permanentes: **Visão geral**, **Ativos**, **Watchlist** e **Atualizações e logs**. Os detalhes são uma página interna de **Ativos**: selecionar abre o ativo; **Pesquisar outro ativo** ou escolher **Ativos** novamente na barra lateral retorna à pesquisa. Indicadores integra a página do ativo e compartilha com Cotações o cabeçalho e o seletor. No celular, a barra lateral fica acessível pelo botão de menu; as colunas se empilham, as abas deslizam e a tabela histórica mantém rolagem interna.

## Organização por ativo

```mermaid
flowchart TD
    A[Ativos] --> B[Pesquisar por nome ou ticker]
    A --> C[Ativos já coletados]
    B --> D[Página do ativo]
    C --> D
    D --> E[Cotações]
    D --> F[Indicadores de ações]
    F --> G[Principais]
    F --> H[Histórico completo]
    F --> I[Preço justo]
```

O caso de uso começa na pesquisa ou na seleção local, abre um único ativo e permite alternar análises sem escolhê-lo novamente. `show_asset_detail()` mantém a identidade e a seleção compartilhadas. Um controle segmentado escolhe **Cotações** ou **Indicadores**; apenas a área selecionada é executada. `_show_asset_indicators()` recebe a empresa e seus fundamentos, sem montar um segundo cabeçalho ou seletor.

As preferências de janela, base de preço, filtros fiscais e aba de indicadores são mantidas na sessão por ativo, mesmo quando seus controles saem da tela. As três abas internas de Indicadores acompanham a seleção e continuam renderizadas nessa área. BDRs, FIIs e ETFs mostram Cotações, pois o fluxo atual não coleta seus fundamentos.

Critérios de aceite verificados:

- O menu lateral tem quatro entradas, sem Indicadores separado.
- O ativo escolhido aparece uma única vez no cabeçalho e é compartilhado entre cotações, indicadores e Graham.
- Trocar de ativo atualiza todas as análises; alternar áreas preserva filtros e a aba interna escolhida.
- **Pesquisar outro ativo** retorna à pesquisa e à seleção local, sem iniciar coleta.
- **Coletar dados** executa cadastro/cotações e, para ações, fundamentos em seguida, com andamento por etapa. Uma falha nos fundamentos preserva os preços e oferece retomada só da etapa pendente.
- Coletas continuam explícitas. Navegar, trocar de ativo e alterar filtros não chama a API financeira.
- Dados ausentes e erros mantêm os tratamentos existentes; a unificação não altera contratos da API, cálculos ou SQLite.

## Seções

- **Visão geral:** três cartões de contagens locais, painel de ativos da watchlist com ação para abri-los e painel da última coleta com atalho para os logs.
- **Ativos:** a busca segue a tela **09 · Busca de ativos · Desktop** do modelo `financial.fig`, em `/home/vnw/Apps/OpenPencil/modelos`. O formulário ocupa a largura disponível e apresenta até 10 resultados por página, agrupados em Ações, FIIs, ETFs e BDRs. Cada linha mostra iniciais do ticker, nome, última cotação local com data, variação de 12 meses e botão **Ver ativo**. Sem dados suficientes, os valores aparecem como **—**; nenhuma cotação é coletada automaticamente. Os grupos internacionais do modelo e o filtro por tipo ficam fora desta etapa. O seletor de ativos já coletados fica em uma seção recolhível abaixo dos resultados. Escolher um ativo local ou confirmar um resultado abre a página **Detalhes do ativo**. No celular, os dados de cada resultado se reorganizam sem rolagem horizontal.
- **Detalhes do ativo:** cartões de altura uniforme exibem cotação, variação de 12 meses, P/L, P/VP e DY de 12 meses. Para ações, um sexto cartão mostra **EBITDA (12M)**, priorizando o publicado e usando o [cálculo alternativo](calculo-ebitda.md) quando houver insumos compatíveis. O valor monetário é abreviado; o tooltip informa valor completo, período e se ele foi calculado, ou explica a ausência. Ações sem preços também podem consultar esse resumo. No **Resumo do ativo**, a grade adapta o número de colunas à largura disponível e os cartões seguem a proporção de 1,618 de largura para 1 de altura. Os seis cartões das ações usam 6, 3, 2 ou 1 coluna conforme a largura do contêiner, mantendo linhas completas. A cotação mostra a variação diária abaixo do preço quando há um pregão anterior recente. A data do pregão, a base da variação anual e os períodos fiscais ficam disponíveis ao passar o ponteiro sobre o cartão correspondente e na descrição para leitores de tela. Os cartões usam os dados mais recentes armazenados; o gráfico de preços usa área preenchida, zoom e base bruta ou ajustada. Botões escolhem somente **5 anos** ou **10 anos** (padrão: 5), com data final selecionável. A comparação anual segue a janela escolhida. A página oferece troca direta para outro ativo coletado e retorno à lista. Resumo do ativo, evolução do preço, comparação anual e atualização têm controles independentes para recolher ou expandir. Os gráficos usam renderização SVG, fontes maiores e nomes completos na legenda. A tabela anual mostra os valores sem colunas de recorte, contagem de pregões ou fonte.
- **Indicadores do ativo:** área interna da página do ativo, reúne três abas para ações e mantém os períodos fiscais dos dados. Não possui entrada própria no menu lateral. O cabeçalho destaca ticker e empresa ao lado do seletor de ativo; o botão compacto **Atualizar** e o status da coleta ficam juntos ao lado do seletor. O status muda de cor após sete dias. O rótulo redundante de fonte e a descrição introdutória foram removidos. **Principais** agrupa as métricas em **Resultado**, **Rentabilidade** e **Valuation e liquidez**. Quando ROE e ROE 12M têm o mesmo valor e período, mostra só um; se um deles não existir, usa o disponível. A grade usa até três colunas em telas largas; grupos com dois indicadores ocupam duas colunas iguais, sem coluna vazia. No celular, os cartões se empilham. A base fiscal aparece uma vez na linha de contexto; quando há histórico, cada variação indica o mês/ano comparado. Valores monetários grandes são abreviados, com o valor completo no tooltip. **Histórico completo** agrupa indicadores por tema e compara os últimos 5 ou 10 anos. Valores monetários incluem unidade, abreviação, opção detalhada e tooltip com o valor completo. Anos sem dados ficam ocultos por padrão, e **Mostrar ausentes** os revela. Setas mostram a direção anual, e selecionar uma linha abre o gráfico do indicador. Os filtros fiscais por ano e mês exibem as datas exatas dos registros. A OBM não fornece médias setoriais para este histórico. Percentuais conhecidos são convertidos de razão decimal para porcentagem apenas na apresentação. **Preço justo** apresenta a cotação, o número de Graham e a diferença percentual para a ação selecionada. O cálculo usa o LPA dos últimos 12 meses e o VPA do fechamento fiscal. Quando não há insumos compatíveis, os cartões mostram Ausente; as regras do cálculo estão descritas nesta documentação. É uma regra matemática, não uma previsão ou recomendação. A proveniência permanece armazenada no SQLite.
- **Watchlist:** formulário para escolher um ativo já cadastrado e escrever nota de até 500 caracteres; a lista abaixo permite consultar anotações e remover itens. O formulário exige uma seleção explícita antes de salvar.
- **Atualizações e logs:** tabela com data, ativo, operação, situação e mensagem das coletas registradas pelo Java, com rótulos legíveis. Mensagens longas de erro também ficam disponíveis em um expansor; os registros de proveniência continuam no SQLite.

Na aba **Principais**, os cartões aparecem logo após a base fiscal e mostram o valor mais recente disponível de cada indicador principal. Eles têm altura uniforme, rótulos menores e valores alinhados na base; a variação histórica tem contraste suficiente e usa cores semânticas somente quando a direção é interpretável. Liquidez, P/L e dividend yield usam cor neutra para a variação.

Uma futura tela de **Opções** poderá reunir preferências da interface, incluindo escolha do banco SQLite, tema claro/escuro e outras configurações. Essa tela ainda não foi implementada.

Na barra lateral, `main()` em `interface/app.py` monta a marca compartilhada e o seletor **Seção** (`st.sidebar.radio`), estilizado como navegação; o dicionário `pages` liga cada opção à função da tela correspondente. Os estilos em `interface/styles.css` controlam o intervalo entre blocos, divisores e opções do seletor para manter a navegação compacta.

O cabeçalho e a barra de ferramentas nativos do Streamlit não interceptam cliques sobre os controles da aplicação. O botão de abrir a barra lateral mantém os eventos de ponteiro habilitados. Essa correção resolve a sobreposição invisível que impedia clicar em **Trocar ativo**, na área **Indicadores**, dentro de **Ativos**.

Os valores financeiros permanecem decimais no SQLite; a tela arredonda apenas para leitura. ECharts recebe números somente na camada visual. A pesquisa e a coleta são chamadas pela CLI Java, que usa `OBM_API_KEY` do ambiente ou do `.env` local; os dados de preços são gravados no SQLite antes de os gráficos serem calculados pelo Python. A série ajustada e a série bruta não se misturam. Verde indica alta entre o primeiro e o último preço da janela; vermelho indica queda; cinza indica estabilidade. Barras de preços anuais são neutras, pois preço positivo não significa desempenho positivo.

A URI da fonte e a data da coleta permanecem no SQLite para rastreabilidade, sem aparecer na visualização de preços. Os cartões indicam o pregão ou período fiscal usado; dados ausentes aparecem como **Ausente**. Os avisos de cobertura da janela continuam visíveis. A variação de 12 meses compara dois fechamentos próximos de um ano entre si, preferindo a base ajustada quando ambos têm esse valor; P/L, P/VP e DY são métricas publicadas pela OBM. O DY, armazenado como razão decimal, é convertido em porcentagem apenas na apresentação.

O tema usa fonte Inter com base de 16 px, valores dos indicadores em 24 px e rótulos dos gráficos em 15 px. Os controles mantêm bordas visíveis, foco por teclado e contraste; os cartões usam valores tabulares e tooltips para precisão sem legendas repetidas. Os nomes amigáveis afetam somente a apresentação; o código original de cada indicador permanece no banco.

A seleção dos indicadores principais é uma escolha de navegação, sem classificação de qualidade ou recomendação financeira. A opção de exibir valores ausentes também altera apenas a visualização: registros com `NULL` permanecem no SQLite.

No filtro de **Ano** ou **Mês** do histórico, a tabela mostra as datas fiscais exatas. Para um ano, aparece por padrão o período mais recente de cada indicador. **Mostrar todos os períodos do ano** inclui os recortes restantes. No comparativo anual, a coluna **Atual** usa o período mais recente de cada indicador; sua data aparece na célula quando difere da data base do ativo. Cada coluna anual usa o último período fiscal daquele ano.

Na aba **Preço justo** de **Indicadores**, o número de Graham é `√(22,5 × LPA × VPA)`. O app usa primeiro os valores por ação publicados pela OBM no recorte fiscal mais recente. Se faltar um deles, aplica as seguintes regras aos dados armazenados:

- **LPA de 12 meses:** lucro acumulado de 12 meses dividido pela média ponderada de ações no mesmo intervalo.
- **VPA:** patrimônio líquido dividido pelas ações em circulação no fechamento fiscal. O VPA representa o saldo nessa data.
- **Alternativa por múltiplos:** quando faltam os dados para calcular um dos valores, usa a cotação bruta de referência dividida pelo P/L de 12 meses ou pelo P/VP, respectivamente. A cotação precisa ser da mesma moeda e estar até sete dias antes da referência da OBM.

O analista reconhece LPA de 12 meses em `earnings_per_share_ltm`, `eps_ltm` ou `lpa_ltm`, e VPA em `book_value_per_share`, `bvps` ou `vpa`. Os insumos do cálculo local são `net_income_ltm`, `weighted_average_shares_ltm`, `shareholders_equity` e `shares_outstanding`, conforme disponíveis no SQLite. A quantidade de ações no fechamento serve ao VPA. O LPA precisa da média ponderada, compatível com o lucro do período.

As origens usadas no cálculo ficam nos metadados do analisador. A última cotação compatível serve para a comparação percentual. Quando o app dispõe de LPA e VPA, a falta de cotação não impede o cálculo de Graham. Lucro ou patrimônio igual a zero ou negativo torna a estimativa indisponível. Sem insumos válidos, o resultado permanece ausente. [Método de Graham](https://grahammethod.com/graham-method).

Os três cartões do preço justo usam recuo interno e intervalos inspirados na proporção áurea (1:1,618), com espaçamento menor em telas estreitas, para não encostar nas bordas do painel.

Uma coleta longa ainda executa de forma síncrona e bloqueia a interação com essa sessão da tela até terminar. A duração depende das páginas e da cota da OBM. Atualização em segundo plano, progresso por página e backup pertencem a uma próxima etapa.

Para verificar os módulos e as telas sem navegador:

```bash
cd python-analyzer
mise exec -- python -m pytest
```

A implementação usa a API de formulários e componentes da [documentação oficial do Streamlit](https://docs.streamlit.io/develop/api-reference).

As regras de cobertura e bases dos gráficos estão em [Tela de pesquisa e histórico de ativos](tela-historico-ativos.md).

## Verificação da reformulação visual

Em 13/12/2026, a suíte Python passou com **31 testes**, incluindo navegação entre ativos, consulta dos indicadores, filtros fiscais, seleção de 5/10 anos, origem dos insumos de Graham e apresentação dos logs. O navegador foi usado no Streamlit local para verificar as oito telas desktop em 1440 px, seleção de uma linha do histórico para abrir seu gráfico, as três abas dos indicadores em 390 px e navegação pelo menu mobile. Nessas larguras, a página não apresentou rolagem horizontal externa; a tabela histórica mantém a sua rolagem interna. Os cinco cartões do resumo mediram aproximadamente 211 × 130 px, com alturas iguais e proporção de 1,618.

A verificação visual usou os dados já armazenados. Não executou coleta real na OBM nem constitui auditoria completa de acessibilidade. Pesquisa, estados negativos e cálculos também são exercitados com dados controlados nos testes. A coleta em segundo plano continua pendente.

Em 19/12/2026, a troca de ativo em **Indicadores** foi reproduzida no navegador antes da correção: a barra nativa interceptava o clique no seletor. Após o ajuste, o aplicativo já aberto permitiu trocar repetidamente e manter a seleção ao alterar filtros em 1440, 900 e 390 px; abrir e fechar o menu lateral no celular também funcionou. Um teste AppTest com dois ativos confere título, cartões, histórico, Graham e o botão de atualização correspondentes à seleção. A suíte Python passou com 78 cenários, excluindo dois cenários anteriores de Graham que ainda exigem legendas removidas.

Antes da publicação desta versão, as verificações de Graham foram alinhadas à remoção das legendas, preservando a conferência dos três valores exibidos. A suíte Python passou com **80 testes, sem exclusões**.

Após a unificação de Ativos e Indicadores, a suíte passou com **86 testes, sem exclusões**. Os novos cenários verificam preservação de filtros/aba, execução das estatísticas somente na área Cotações, troca de ações para BDR/FII/ETF, primeira coleta com respostas controladas e recuperação de uma seção antiga da sessão. No aplicativo já aberto, o navegador verificou seleção, alternância, filtros, retorno à pesquisa e menu lateral em 1440, 900 e 390 px, sem rolagem horizontal externa. A verificação em navegador usou dados armazenados e não executou coleta financeira real.

Depois da fusão dos botões de coleta, a suíte passou com **106 testes, sem exclusões**. A primeira coleta passa a executar as duas etapas com um clique; o intervalo escolhido é mantido na sessão e validado antes de começar. Um painel de status apresenta cotações e fundamentos, e falhas parciais abrem o painel de atualização com a opção de retomar apenas fundamentos. A coordenação fica em `interface/collection_flow.py`; comandos, transações e logs Java continuam separados por etapa. No navegador, o painel mostrou apenas **Coletar dados** em 1440 e 390 px, sem rolagem horizontal externa. Um teste real da operação, com PETR4 e um único pregão em banco temporário, concluiu ambas as etapas e gravou os dois logs de sucesso. Consulte [coleta por etapas](coleta-obm.md#coleta-por-etapas-na-interface).

## Responsividade e zoom do navegador

Em 16/12/2026, o CSS foi ajustado com base no [artigo de CSS Grid da freeCodeCamp](https://www.freecodecamp.org/portuguese/news/como-tornar-seu-html-responsivo-adicionando-uma-unica-linha-de-css/). As grades usam `repeat(auto-fit, minmax(..., 1fr))`: o navegador escolhe quantas colunas cabem na largura disponível e divide o espaço restante entre elas. O mínimo também é limitado a `100%` do contêiner para evitar transbordamento em telas menores que a largura mínima de um cartão.

O conteúdo principal ocupa toda a área disponível, com margens internas fluidas, sem o limite anterior de 1600 px. Cartões de resumo, indicadores, contagens, Graham e colunas dos formulários se reorganizam conforme o espaço do contêiner; os controles da pesquisa podem quebrar para a linha seguinte. A tipografia acompanha o zoom normal do navegador. As media queries restantes tratam a navegação e o cabeçalho mobile, sem fixar a quantidade de colunas dos cartões. A barra lateral acompanha a altura disponível sem sobrepor os itens de navegação.

As tabelas extensas preservam rolagem interna, cabeçalho fixo e primeira coluna fixa. O CSS da tabela histórica limita seu contêiner à largura disponível, mantendo as colunas acessíveis sem alargar a página.

A validação em Chromium usou zoom real de **50%, 80%, 100%, 125%, 150% e 200%** em uma janela de 1920 px: foram concluídas 39 combinações entre zoom e as oito telas. Outros 17 cenários cobriram larguras de **320, 390, 768, 1024, 1440 e 2560 px** nos indicadores, histórico, Graham e detalhes do ativo. As medições não encontraram transbordamento horizontal externo nem conteúdo cortado nos cartões ou seletores verificados. Foram usados apenas dados locais, sem chamadas de coleta à OBM. Essa verificação visual não substitui uma auditoria completa de acessibilidade ou testes em outros navegadores.

## Textos da interface

Os cabeçalhos e a barra lateral não exibem a marca da fonte, o selo de dados locais ou descrições de armazenamento. As páginas usam títulos diretos, sem parágrafos de apresentação, com exceção da Watchlist. Os cartões de contagem e os demais estados vazios também dispensam descrições redundantes. Textos como “Selecione para abrir o histórico” e instruções auxiliares dos botões e seletores foram removidos.

O nome da página atual foi omitido do breadcrumb para evitar sua repetição acima do título. Como a barra superior não possui outros níveis de navegação, ela fica oculta no desktop. No celular, permanece o cabeçalho com “Análise B3” e o acesso ao menu.

Na Watchlist, permanecem a apresentação “Uma lista escolhida por você, com suas anotações.” e a orientação da lista vazia: “Escolha um ativo coletado e salve uma nota para acompanhá-lo.” O texto “Adicionado somente ao salvar.” foi removido.

O campo de pesquisa oculta a dica automática “Press Enter to submit form” do Streamlit. O contador de caracteres e o envio pelo teclado continuam disponíveis.

Os controles de atualização usam rótulos neutros, como **Coletar histórico** e **Atualizar dados deste ativo**. Mensagens e logs são apresentados sem o nome ou o endereço do fornecedor; os registros originais, a proveniência e a integração continuam preservados. Datas, unidades, base de preços e avisos de ausência ou cobertura parcial permanecem associados aos dados.

A limpeza foi verificada com compilação dos módulos e dez testes existentes de navegação, pesquisa, indicadores e logs. Não exigiu uma nova coleta externa.
