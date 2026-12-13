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

O tema usa Inter, servida localmente em `interface/static/fonts/`, com a licença OFL junto à fonte. A configuração de arquivos estáticos em `.streamlit/config.toml` serve somente a pasta `interface/static/`. Cores, bordas e espaçamentos seguem os tokens de `interface/styles.css`: fundo cinza claro, painéis e cartões brancos, texto escuro e intervalos de 8, 13, 21 e 34 px. Verde/vermelho permanecem associados à direção dos dados quando interpretável.

Os componentes compartilhados de marca, barra de contexto, identidade do ativo, contagens, estados vazios e rodapé ficam em `interface/ui.py`. O histórico interativo continua em `interface/indicator_history.py` e `interface/history_table/`. A formatação comum permanece em `interface/indicator_format.py`.

A navegação tem cinco entradas permanentes. Os detalhes são uma página interna de **Ativos**: selecionar abre o ativo; **Voltar aos ativos** ou escolher **Ativos** novamente na barra lateral retorna à lista. No celular, a barra lateral fica acessível pelo botão de menu; as colunas se empilham, as abas deslizam e a tabela histórica mantém rolagem interna.

## Seções

- **Visão geral:** três cartões de contagens locais, painel de ativos da watchlist com ação para abri-los e painel da última coleta com atalho para os logs.
- **Ativos:** pesquisa por nome/ticker na OBM e seleção de ativos já coletados. Pesquisa e seletor local aparecem lado a lado no desktop. Resultados ficam em um painel abaixo, com ticker, nome, classe, botão **Abrir ativo** por resultado e paginação. A lista abre sem gráficos ou cotações; escolher um ativo local no seletor ou confirmar um resultado da busca leva à página **Detalhes do ativo**.
- **Detalhes do ativo:** cinco cartões de altura uniforme exibem cotação, variação de 12 meses, P/L, P/VP e DY de 12 meses. No **Resumo do ativo**, a grade adapta o número de colunas à largura disponível e os cartões seguem a proporção de 1,618 de largura para 1 de altura. A cotação mostra a variação diária abaixo do preço quando há um pregão anterior recente. A data do pregão, a base da variação anual e os períodos fiscais ficam disponíveis ao passar o ponteiro sobre o cartão correspondente e na descrição para leitores de tela. Os cartões usam os dados mais recentes armazenados; o gráfico de preços usa área preenchida, zoom e base bruta ou ajustada. Botões escolhem somente **5 anos** ou **10 anos** (padrão: 5), com data final selecionável. A comparação anual segue a janela escolhida. A página oferece troca direta para outro ativo coletado e retorno à lista. Resumo do ativo, evolução do preço, comparação anual e atualização têm controles independentes para recolher ou expandir. Os gráficos usam renderização SVG, fontes maiores e nomes completos na legenda. A tabela anual mostra os valores sem colunas de recorte, contagem de pregões ou fonte.
- **Indicadores:** reúne três abas para ações, com períodos fiscais e origem primária OBM. O cabeçalho destaca ticker e empresa ao lado do seletor de ativo; o botão compacto **Atualizar** e o status da coleta ficam juntos ao lado do seletor. O status muda de cor após sete dias. O rótulo redundante de fonte e a descrição introdutória foram removidos. **Principais** agrupa as métricas em **Resultado**, **Rentabilidade** e **Valuation e liquidez**. Quando ROE e ROE 12M têm o mesmo valor e período, mostra só um; se um deles não existir, usa o disponível. A grade usa até três colunas em telas largas; grupos com dois indicadores ocupam duas colunas iguais, sem coluna vazia. No celular, os cartões se empilham. A base fiscal aparece uma vez na linha de contexto; quando há histórico, cada variação indica o mês/ano comparado. Valores monetários grandes são abreviados, com o valor completo no tooltip. **Histórico completo** agrupa indicadores por tema e compara os últimos 5 ou 10 anos. Valores monetários incluem unidade, abreviação, opção detalhada e tooltip com o valor completo. Anos sem dados ficam ocultos por padrão, e **Mostrar ausentes** os revela. Setas mostram a direção anual, e selecionar uma linha abre o gráfico do indicador. Os filtros fiscais por ano e mês exibem as datas exatas dos registros. A OBM não fornece médias setoriais para este histórico. Percentuais conhecidos são convertidos de razão decimal para porcentagem apenas na apresentação. **Preço justo** apresenta a cotação, o número de Graham e a diferença percentual para a ação selecionada. O cálculo usa o LPA dos últimos 12 meses e o VPA do fechamento fiscal. A tela informa a origem dos insumos e o motivo quando a estimativa está indisponível. É uma regra matemática, não uma previsão ou recomendação. A proveniência permanece armazenada no SQLite.
- **Watchlist:** formulário para escolher um ativo já cadastrado e escrever nota de até 500 caracteres; a lista abaixo permite consultar anotações e remover itens. O formulário exige uma seleção explícita antes de salvar.
- **Atualizações e logs:** tabela com data, ativo, operação, situação e mensagem das coletas registradas pelo Java, com rótulos legíveis. Mensagens longas de erro também ficam disponíveis em um expansor; os registros de proveniência continuam no SQLite.

Na aba **Principais**, os cartões aparecem logo após a base fiscal e mostram o valor mais recente disponível de cada indicador principal. Eles têm altura uniforme, rótulos menores e valores alinhados na base; a variação histórica tem contraste suficiente e usa cores semânticas somente quando a direção é interpretável. Liquidez, P/L e dividend yield usam cor neutra para a variação.

Uma futura tela de **Opções** poderá reunir preferências da interface, incluindo escolha do banco SQLite, tema claro/escuro e outras configurações. Essa tela ainda não foi implementada.

Na barra lateral, `main()` em `interface/app.py` monta a marca compartilhada e o seletor **Seção** (`st.sidebar.radio`), estilizado como navegação; o dicionário `pages` liga cada opção à função da tela correspondente. Os estilos em `interface/styles.css` controlam o intervalo entre blocos, divisores e opções do seletor para manter a navegação compacta.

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

A tela indica a origem de cada valor. A última cotação compatível serve para a comparação percentual. Quando o app dispõe de LPA e VPA, a falta de cotação não impede o cálculo de Graham. Lucro ou patrimônio igual a zero ou negativo torna a estimativa indisponível. O app informa o motivo e mantém o recorte fiscal selecionado para a avaliação. [Método de Graham](https://grahammethod.com/graham-method).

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
