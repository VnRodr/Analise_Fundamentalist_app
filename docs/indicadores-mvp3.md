# Indicadores iniciais (MVP 3)

O analisador Python calcula cinco indicadores a partir dos demonstrativos CVM já importados pelo Java. Execute as migrações com `init-db` antes da análise; `V004__indicator_metadata.sql` acrescenta fórmula, unidade, qualidade e vínculo com a execução à tabela `indicators`.

## Executar com o piloto WEG

Importe os quatro TSVs conforme o [roteiro do piloto](piloto-cvm-wege3.md). Depois, na raiz do projeto:

```bash
cd python-analyzer
mise exec -- python -m analyzer.calculations ../data/pilot.db WEGE3 --period-end 2025-12-31
```

O comando cria uma linha em `analysis_runs` e cinco linhas em `indicators`, em uma transação. A saída exibe razões como porcentagens arredondadas a duas casas apenas para leitura; o SQLite guarda o decimal calculado com `Decimal`. Uma nova execução cria novo histórico, sem alterar os demonstrativos ou resultados anteriores.

## Fórmulas e conferência manual

Todos os valores monetários abaixo estão em **milhares de BRL** (`BRL_THOUSANDS`). Os códigos referem-se às contas do [recorte CVM 2025](../data/pilot/).

| Indicador | Fórmula | WEG 2025 |
| --- | --- | ---: |
| Margem bruta | DRE `3.03` ÷ receita `3.01` | 33,53% |
| Margem operacional | DRE `3.05` ÷ receita `3.01` | 19,60% |
| Margem líquida | lucro consolidado DRE `3.11` ÷ receita `3.01` | 16,61% |
| Dívida líquida | BPP `2.01.04` + BPP `2.02.01` − caixa BPA `1.01.01` | −1.705.676 |
| Fluxo de caixa livre simplificado | caixa operacional DFC_MI `6.01` − CAPEX; CAPEX = −(`6.02.02` + `6.02.03`) | 3.759.712 |

A dívida líquida negativa é registrada com `NET_CASH_POSITION` e indica caixa maior que os empréstimos considerados. Esta convenção **não inclui arrendamentos, aplicações financeiras nem outros ajustes**. O fluxo de caixa livre usa somente as saídas de imobilizado e intangível indicadas e não equivale automaticamente ao FCFF de um DCF.

## Comparabilidade e rastreabilidade

A DRE escolhida é a âncora. Por padrão, o analisador escolhe a data final mais recente; em caso de empate, o intervalo mais longo e, depois, a publicação e revisão mais recentes. Use `--period-start` e `--period-end` para selecionar um intervalo específico. BPA/BPP devem ter posição na data final da DRE; DFC_MI deve cobrir exatamente o mesmo intervalo. Escopo, data de publicação, revisão e URI de origem devem coincidir. Se faltar um demonstrativo ou houver outro período/revisão, o indicador afetado fica `NULL` com sinalizador de qualidade. Valores ausentes não viram zero, receita nula ou não positiva impede o cálculo das margens e unidades/moedas diferentes impedem operações entre valores. Lucro negativo é preservado e sinalizado. Saídas de CAPEX positivas são rejeitadas como sinal incompatível com esta fórmula.

`analysis_runs.input_snapshot` guarda os valores usados, códigos, unidades, moeda, período, revisão, URI, checksum e data de coleta. Cada indicador guarda a expressão, versão `1.0`, unidade e flags. O `period_id` aponta para a DRE âncora; o snapshot identifica também os outros demonstrativos.

Para consultar a execução mais recente:

```bash
sqlite3 -header -column data/pilot.db \
  "SELECT indicator_code, value, unit, quality_flags, formula FROM indicators WHERE analysis_run_id = (SELECT MAX(id) FROM analysis_runs) ORDER BY id;"
```

P/L e P/VP dependem de dados confiáveis por ação, e ROE exige patrimônio médio de períodos comparáveis. Eles ficam para a ampliação do catálogo de indicadores. Esses cálculos são analíticos e não constituem recomendação de investimento.
