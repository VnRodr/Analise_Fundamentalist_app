# Interface local (MVP 5)

A aplicação Streamlit lê o mesmo SQLite do coletor e do analisador. Para preparar o ambiente na raiz do repositório:

```bash
mise install --locked java python gradle
mise exec -- python -m pip install -e './python-analyzer[dev,ui]'
```

Crie e carregue o banco `data/pilot.db` seguindo o [piloto da WEG](piloto-cvm-wege3.md). Se o banco já existe, aplique as migrações até `V005__valuation_results.sql`:

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/pilot.db ../database/migrations"
```

Depois inicie a interface na raiz:

```bash
mise exec -- streamlit run interface/app.py --server.address 127.0.0.1
```

Abra o endereço local mostrado no terminal (normalmente `http://127.0.0.1:8501`). O banco padrão é `data/pilot.db`; informe outro caminho no campo **Caminho do SQLite** da barra lateral. A interface informa quando o arquivo não existe ou precisa de migrações.

## Seções

- **Visão geral:** contagens locais, última importação e empresas da watchlist.
- **Empresas:** demonstrativos, revisões, fonte, checksum e contas; preços diários, gráfico de fechamento e máxima, último fechamento e resumo mensal.
- **Indicadores:** cálculo para a DRE selecionada, fórmulas, unidade, qualidade e snapshot de origem.
- **Valuation:** entrada das premissas, três cenários, gráfico e tabela das projeções anuais, sensibilidade e histórico das execuções. Veja as [regras do DCF](valuation-mvp4.md).
- **Comparador:** indicadores de empresas do mesmo setor e **mesmo intervalo e escopo**. Ausência de DRE ou cálculo aparece explicitamente. Moedas diferentes geram aviso.
- **Watchlist:** inclusão, anotação e remoção de empresas cadastradas no banco.
- **Atualizações e logs:** histórico das importações e falhas registradas pelo Java.

Os valores financeiros permanecem decimais no SQLite; a tela arredonda apenas para leitura. Os gráficos convertem os textos decimais somente na camada visual do navegador. Fonte, período, revisão, fórmula e avisos acompanham os resultados. A interface não chama APIs nem executa regras financeiras: coleta continua no Java; indicadores e DCF, no Python. Atualização coordenada e backup pertencem ao MVP 6.

Para verificar os módulos e as telas sem navegador:

```bash
cd python-analyzer
mise exec -- python -m pytest
```

A implementação usa a API de formulários e componentes da [documentação oficial do Streamlit](https://docs.streamlit.io/develop/api-reference).
