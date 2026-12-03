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

Abra o endereço local mostrado no terminal (normalmente `http://127.0.0.1:8501`). O banco padrão é `data/obm.db`; informe outro caminho no campo **Caminho do SQLite** da barra lateral. A interface informa quando o arquivo não existe ou tem esquema incompatível. Nesse caso, use um novo banco; não há migração automática.

## Seções

- **Visão geral:** contagens locais, última coleta OBM e ativos da watchlist.
- **Ativos:** pesquisa por nome/ticker na OBM, seleção, coleta, último fechamento, série bruta ou ajustada com zoom, comparação anual de média e máximas brutas, resumo mensal e tabela de preços. Janelas de 5, 10 ou 5 a 10 anos personalizados. As tabelas anual e mensal mostram os valores sem colunas de recorte ou contagem de pregões; a tabela diária omite a URI da fonte.
- **Indicadores:** séries de fundamentos publicadas pela OBM para ações, com período e origem primária. A seção **Principais** aparece primeiro; é possível acrescentar grupos temáticos ou indicadores individuais, sem duplicar métricas já exibidas. Os grupos são **Resultados**, **Margens**, **Retorno sobre capital**, **Dívida e liquidez** e **Preço e dividendos**; códigos desconhecidos aparecem em **Outros indicadores**. Valores ausentes ficam ocultos por padrão e podem ser incluídos por uma opção na tela. Os códigos conhecidos têm nomes legíveis em português, os valores têm até duas casas decimais e o filtro por ano ou mês fiscal continua disponível. A coluna de URL da fonte não aparece nessa tabela; a proveniência continua armazenada no SQLite.
- **Watchlist:** inclusão, anotação e remoção de empresas cadastradas no banco.
- **Atualizações e logs:** histórico das coletas e falhas registradas pelo Java.

Os valores financeiros permanecem decimais no SQLite; a tela arredonda apenas para leitura. ECharts recebe números somente na camada visual. A pesquisa e a coleta são chamadas pela CLI Java, que usa `OBM_API_KEY` do ambiente ou do `.env` local; os dados de preços são gravados no SQLite antes de os gráficos serem calculados pelo Python. A série ajustada e a série bruta não se misturam. Verde indica alta entre o primeiro e o último preço da janela; vermelho indica queda; cinza indica estabilidade. Barras de preços anuais são neutras, pois preço positivo não significa desempenho positivo.

A URI da fonte e a data da coleta permanecem no SQLite para rastreabilidade, sem aparecer na visualização de preços. O cartão da janela mantém o total de pregões, e os avisos de cobertura continuam visíveis.

O tema da interface usa texto base de 18 px e linhas de tabela mais altas para facilitar a leitura. Os nomes amigáveis afetam somente a apresentação; o código original de cada indicador permanece no banco.

A seleção inicial dos principais é uma escolha de navegação, sem classificação de qualidade ou recomendação financeira. A opção de exibir valores ausentes também altera apenas a visualização: registros com `NULL` permanecem no SQLite.

No filtro **Ano**, a tela mostra inicialmente o período fiscal mais recente de **cada indicador** dentro do ano escolhido. A coluna **Período fiscal** informa a data usada em cada linha; indicadores diferentes podem, portanto, ter datas distintas. A opção **Mostrar todos os períodos do ano** revela a série completa e permite que o mesmo nome apareça mais de uma vez, sempre com datas fiscais diferentes. O filtro **Mês** reúne as datas do mês selecionado, e **Todos** reúne todo o histórico.

Uma coleta longa ainda executa de forma síncrona e bloqueia a interação com essa sessão da tela até terminar. A duração depende das páginas e da cota da OBM. Atualização em segundo plano, progresso por página e backup pertencem a uma próxima etapa.

Para verificar os módulos e as telas sem navegador:

```bash
cd python-analyzer
mise exec -- python -m pytest
```

A implementação usa a API de formulários e componentes da [documentação oficial do Streamlit](https://docs.streamlit.io/develop/api-reference).

As regras de cobertura e bases dos gráficos estão em [Tela de pesquisa e histórico de ativos](tela-historico-ativos.md).
