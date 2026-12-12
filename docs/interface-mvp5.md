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

## Seções

- **Visão geral:** contagens locais, última coleta OBM e ativos da watchlist.
- **Ativos:** pesquisa por nome/ticker na OBM e seleção de ativos já coletados. A lista abre sem gráficos ou cotações; escolher um ativo local no seletor ou confirmar um resultado da busca leva à página **Detalhes do ativo**.
- **Detalhes do ativo:** cinco cartões de altura uniforme exibem cotação, variação de 12 meses, P/L, P/VP e DY de 12 meses. A cotação também mostra a variação frente ao pregão anterior recente. Os cartões usam os dados mais recentes armazenados; o gráfico de preços usa área preenchida, zoom e base bruta ou ajustada. Botões escolhem somente **5 anos** ou **10 anos** (padrão: 5), com data final selecionável. A comparação anual, o resumo mensal e a tabela diária seguem a janela escolhida. A página oferece troca direta para outro ativo coletado e retorno à lista. Resumo do ativo, evolução do preço, comparação anual, resumo mensal, cotações diárias e atualização têm controles independentes para recolher ou expandir. Os gráficos usam renderização SVG, fontes maiores e nomes completos na legenda. As tabelas anual e mensal mostram os valores sem colunas de recorte ou contagem de pregões; a tabela diária omite a URI da fonte.
- **Indicadores:** reúne três abas para ações, com períodos fiscais e origem primária OBM. O cabeçalho destaca ticker e empresa ao lado do seletor de ativo; o botão compacto **Atualizar** e o status da coleta ficam juntos ao lado do seletor. O status muda de cor após sete dias. O rótulo redundante de fonte e a descrição introdutória foram removidos. **Principais** agrupa as métricas em **Resultado**, **Rentabilidade** e **Valuation e liquidez**. Quando ROE e ROE 12M têm o mesmo valor e período, mostra só um; se um deles não existir, usa o disponível. Os cartões usam três colunas em telas largas e reduzem a quantidade em telas menores. A base fiscal aparece uma vez na linha de contexto; quando há histórico, cada variação indica o mês/ano comparado. Valores monetários grandes são abreviados, com o valor completo no tooltip. **Personalizar painel** reúne filtros fiscais, opção de mostrar indicadores ausentes e seletores de grupos/métricas, sem ocupar espaço antes dos cartões quando recolhido. Escolher Ano ou Mês abre um seletor correspondente. **Histórico completo** mostra uma tabela com rolagem interna, o registro atual e colunas anuais dos últimos 5 ou 10 anos. Os filtros por ano e mês mostram as datas exatas dos registros. Valores ausentes ficam ocultos por padrão nas abas de indicadores e podem ser incluídos. Percentuais conhecidos são convertidos de razão decimal para porcentagem apenas na apresentação. **Preço justo** apresenta a cotação, o número de Graham e a diferença percentual para a ação selecionada. O cálculo usa o LPA dos últimos 12 meses e o VPA do fechamento fiscal. A tela informa a origem dos insumos e o motivo quando a estimativa está indisponível. É uma regra matemática, não uma previsão ou recomendação. A proveniência permanece armazenada no SQLite.
- **Watchlist:** inclusão, anotação e remoção de empresas cadastradas no banco.
- **Atualizações e logs:** histórico das coletas e falhas registradas pelo Java.

Na aba **Principais**, a personalização fica recolhida no expansor **Personalizar painel**. Os filtros e seletores ficam dentro dele, com placeholders em português. Os cartões têm altura uniforme, rótulos menores e valores alinhados na base; a variação histórica tem contraste suficiente e usa cores semânticas somente quando a direção é interpretável. Liquidez, P/L e dividend yield usam cor neutra para a variação.

Uma futura tela de **Opções** poderá reunir preferências da interface, incluindo escolha do banco SQLite, tema claro/escuro e outras configurações. Essa tela ainda não foi implementada.

Na barra lateral, `main()` em `interface/app.py` monta o título, a descrição e o seletor **Seção** (`st.sidebar.radio`); o dicionário `pages` liga cada opção à função da tela correspondente. Os estilos em `interface/styles.css` controlam o intervalo entre blocos, divisores e opções do seletor para manter a navegação compacta.

Os valores financeiros permanecem decimais no SQLite; a tela arredonda apenas para leitura. ECharts recebe números somente na camada visual. A pesquisa e a coleta são chamadas pela CLI Java, que usa `OBM_API_KEY` do ambiente ou do `.env` local; os dados de preços são gravados no SQLite antes de os gráficos serem calculados pelo Python. A série ajustada e a série bruta não se misturam. Verde indica alta entre o primeiro e o último preço da janela; vermelho indica queda; cinza indica estabilidade. Barras de preços anuais são neutras, pois preço positivo não significa desempenho positivo.

A URI da fonte e a data da coleta permanecem no SQLite para rastreabilidade, sem aparecer na visualização de preços. Os cartões indicam o pregão ou período fiscal usado; dados ausentes aparecem como **Ausente**. Os avisos de cobertura da janela continuam visíveis. A variação de 12 meses compara dois fechamentos próximos de um ano entre si, preferindo a base ajustada quando ambos têm esse valor; P/L, P/VP e DY são métricas publicadas pela OBM. O DY, armazenado como razão decimal, é convertido em porcentagem apenas na apresentação.

O tema da interface usa texto base de 18 px e linhas de tabela mais altas para facilitar a leitura. Os nomes amigáveis afetam somente a apresentação; o código original de cada indicador permanece no banco.

A seleção inicial dos principais é uma escolha de navegação, sem classificação de qualidade ou recomendação financeira. A opção de exibir valores ausentes também altera apenas a visualização: registros com `NULL` permanecem no SQLite.

No filtro **Ano**, a tela mostra inicialmente o período fiscal mais recente de **cada indicador** dentro do ano escolhido. Na aba histórica, a coluna **Período fiscal** informa a data usada em cada linha; indicadores diferentes podem, portanto, ter datas distintas. A opção **Mostrar todos os períodos do ano** revela a série completa e permite que o mesmo nome apareça mais de uma vez, sempre com datas fiscais diferentes. O filtro **Mês** reúne as datas do mês selecionado, e **Todos** habilita a matriz comparativa de anos. Os cartões da aba Principais mostram um registro por indicador dentro do filtro selecionado.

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
