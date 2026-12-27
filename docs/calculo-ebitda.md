# Cálculo alternativo de EBITDA

Implementado em 19/12/2026. O analisador calcula **EBITDA dos últimos 12 meses (LTM)** quando `ebitda_ltm` estiver ausente ou não contiver um número decimal finito. Um valor publicado válido tem prioridade, inclusive zero ou negativo.

## Fórmulas pesquisadas

A [B3 — Bora Investir](https://borainvestir.b3.com.br/glossario/ebitda/) apresenta a fórmula operacional, também explicada pelo [InfoMoney](https://www.infomoney.com.br/guias/ebitda/):

```text
EBITDA = EBIT + depreciação + amortização
```

O InfoMoney também descreve a alternativa a partir do lucro líquido:

```text
EBITDA = lucro líquido + tributos sobre o lucro
       + despesas financeiras líquidas + depreciação + amortização
```

Despesas financeiras líquidas significam despesas menos receitas financeiras. Tributos sobre o lucro são IR/CSLL, não tributos sobre vendas. Todas as parcelas devem representar os mesmos 12 meses, na mesma moeda e escala, com o mesmo escopo contábil. O resultado é EBITDA sem ajustes extraordinários; não equivale a fluxo de caixa.

## Contrato do analisador

Os nomes abaixo são entradas reconhecidas pelo código local. A documentação pública de `/fundamentals` não garante que a OBM forneça essas contas: ela descreve séries com `metric_code`, período e valor. A ausência de uma entrada não autoriza preencher a conta manualmente nem buscar outra fonte.

| Entrada | Significado exigido |
| --- | --- |
| `ebitda_ltm` | EBITDA publicado de 12 meses, com prioridade sobre qualquer cálculo. |
| `ebit_ltm` ou `operating_income_ltm` | Resultado operacional de 12 meses antes de juros e tributos, depois de deduzir depreciação/amortização. |
| `depreciation_amortization_ltm` | Despesa conjunta de depreciação e amortização de 12 meses. |
| `depreciation_ltm` e `amortization_ltm` | Despesas separadas de 12 meses, usadas quando a conta conjunta estiver ausente. Ambas precisam existir, mesmo que alguma seja zero. |
| `net_income_ltm` | Lucro líquido de 12 meses, com escopo compatível com as demais contas. |
| `income_tax_expense_ltm` | Despesa líquida de IR/CSLL de 12 meses; benefício fiscal tem sinal negativo. |
| `net_financial_expense_ltm` | Despesas menos receitas financeiras de 12 meses; receita líquida tem sinal negativo. |

O analisador prefere a rota pelo EBIT. Se ele faltar, tenta a rota pelo lucro líquido, exigindo todas as suas parcelas. Depreciação e amortização devem ser despesas positivas ou zero; valores negativos não são convertidos automaticamente com valor absoluto. A conta conjunta, quando válida, substitui as duas contas separadas para evitar duplicidade.

Não são usados indicadores de período indefinido, valores trimestrais, soma de quatro valores LTM, patrimônio, receita isolada ou margens sem base temporal comprovada. O módulo não converte demonstrações trimestrais ou acumuladas em LTM.

## Integração e integridade

- `analyzer.analytics.ebitda.analyze_ebitda` aplica as fórmulas com `Decimal` e retorna valor, origem, insumos ou motivo de indisponibilidade.
- `analyzer.analytics.fundamentals.list_fundamentals` lê a última revisão por métrica/período do SQLite e aplica o cálculo antes da apresentação. `list_obm_fundamentals` continua retornando somente observações externas.
- O cálculo exige o mesmo período fiscal e os mesmos metadados de coleta: referência, origem, URI, instante e checksum. A consulta é por empresa; a moeda das contas é a do cadastro. Moedas explícitas divergentes também impedem a combinação. A revisão antiga não é usada para substituir um nulo mais recente.
- O resultado calculado fica em memória, com `value_origin=calculated`, `calculation_formula` e `calculation_inputs`. URI e checksum herdados identificam os insumos externos, não um EBITDA publicado. O registro original permanece intacto no banco; não há alteração de esquema ou migração.
- Em **Ativos → página do ativo → Indicadores → Histórico completo**, tabela e gráfico usam o valor calculado. Seu tooltip informa que ele foi calculado com contas de 12 meses, sem adicionar legendas aos cartões.
- Em **Ativos → detalhes → Resumo do ativo**, ações também exibem o cartão **EBITDA (12M)**. Ele usa o mesmo analisador: prioriza o publicado e calcula a alternativa somente quando necessário. O valor é abreviado em moeda, com valor completo, período fiscal e identificação de cálculo no tooltip. Se faltarem insumos, o tooltip explica a ausência. O resumo continua disponível para ações sem cotações, pois o cálculo não depende de preços. BDRs, FIIs e ETFs não recebem esse cartão.
- `None`, texto vazio, valores não numéricos, NaN e infinitos não viram zero. Se faltarem insumos compatíveis, o EBITDA continua ausente e segue a opção existente **Mostrar ausentes**. O coletor Java mantém sua validação de JSON numérico ou nulo.

## Limite atual e critérios de aceite

O banco local verificado nesta implementação contém `ebitda_ltm`, mas não contém EBIT nem depreciação/amortização separados. Assim, o cálculo alternativo está integrado, porém não consegue recuperar os EBITDA ausentes desses registros. A [rota de demonstrações da OBM](https://api.obm.com.br/docs/tag/a%C3%A7%C3%B5es/get-v1-equities-ticker-statements) ainda não é coletada. Sua futura integração precisará validar unidade, escopo e período acumulado antes de produzir os insumos LTM; não basta somar linhas por nome.

Os testes cobrem prioridade do valor publicado, zero, negativos, nulos e valores inválidos, despesas conjuntas ou separadas, sinais de resultado financeiro/tributos, insumos incompletos, períodos e revisões incompatíveis, preservação do SQLite e apresentação do valor calculado na interface.

Execute os testes relacionados a esta regra com:

```bash
mise exec -- python -m pytest python-analyzer/tests/test_ebitda.py python-analyzer/tests/test_dashboard.py -k ebitda
```
