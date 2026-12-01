# DCF e cenários (MVP 4)

O módulo Python `analyzer.valuation` calcula um DCF de firma com FCFF projetado a partir da receita. A fórmula-base segue a [especificação do projeto](../documentacao_analise_fundamentalista_v1.docx). O modelo usa a receita `DRE.3.01` e a dívida líquida do último cálculo de indicadores para a **mesma DRE**. As contas e a cotação precisam ter origem OBM. A cotação de fechamento mais recente até a data de referência é opcional e serve apenas para calcular a margem de segurança.

**Disponibilidade atual:** a OBM retornou `lines: []` para WEGE3/2025 e o coletor ainda não grava demonstrativos dessa rota. Num banco novo criado somente com OBM, este DCF permanece indisponível até que linhas contábeis verificáveis sejam importadas da própria API. O formulário não deve ser preenchido com receitas ou dívida de outra origem.

Para cada cenário (`conservative`, `base`, `optimistic`), o usuário informa todas as taxas: crescimento anual da receita, margem EBIT, imposto, depreciação, CAPEX, investimento em capital de giro, WACC e crescimento terminal. Também informa anos de projeção, ações diluídas **em quantidade absoluta** e a URI OBM que forneceu essa quantidade. Nenhuma taxa financeira ou quantidade de ações é preenchida automaticamente.

## Fórmulas adotadas

Para cada ano `t`, com taxas constantes dentro de cada cenário:

```text
receita_t = receita_(t-1) × (1 + crescimento)
EBIT_t = receita_t × margem_EBIT
imposto_em_caixa_t = max(EBIT_t, 0) × alíquota
depreciação_t = receita_t × taxa_depreciação
CAPEX_t = receita_t × taxa_CAPEX
Δcapital_de_giro_t = (receita_t − receita_(t-1)) × taxa_capital_de_giro
FCFF_t = EBIT_t − imposto_em_caixa_t + depreciação_t − CAPEX_t − Δcapital_de_giro_t
TV_N = FCFF_N × (1 + g) / (WACC − g)
EV = Σ FCFF_t / (1 + WACC)^t + TV_N / (1 + WACC)^N
patrimônio = EV − dívida_líquida
preço_estimado = patrimônio / ações_diluídas
margem_de_segurança = (preço_estimado − cotação) / preço_estimado
```

O imposto não cria crédito automático quando o EBIT é negativo. Os fluxos são descontados no fim de cada ano. Para `BRL_THOUSANDS`, o patrimônio é multiplicado por 1.000 antes de dividir pelas ações absolutas, obtendo `BRL` por ação; o mesmo modelo aceita `BRL` sem escala. O prazo permitido é de 1 a 10 anos.

`WACC` precisa ser positivo e maior que `g`; crescimento anual da receita deve ser maior que −100%. Se o FCFF terminal ou o patrimônio estimado não for positivo, o preço por ação fica ausente e recebe um sinalizador. A projeção marca EBIT ou FCFF negativo e avisa quando o valor terminal responde por mais de 80% do EV. Avisos de qualidade da dívida líquida também aparecem no resultado. A matriz de sensibilidade do cenário base usa WACC −1, 0 e +1 ponto percentual e `g` −0,5, 0 e +0,5 ponto percentual; combinações inválidas aparecem como ausentes. Todos os valores exatos e premissas são salvos com `Decimal`, sem conversão para `float` nos cálculos.

## Rastreabilidade e limites

Cada execução gera um registro em `analysis_runs` e três em `valuation_scenarios`, com projeções, resultados, matriz de sensibilidade, fórmula/modelo e avisos. `input_snapshot` guarda período, publicação, revisão, origem e checksum da receita, a execução da dívida líquida, cotação usada e fonte das ações. A migração `V005__valuation_results.sql` acrescenta os campos necessários sem apagar cenários antigos.

Este é um **modelo simplificado de FCFF baseado em taxas constantes**, com crescimento terminal perpétuo. O ano 1 representa um ano completo projetado a partir da última receita anual, sem ajuste para o tempo decorrido entre o fim dessa DRE e a data de referência. Não usa diretamente o fluxo de caixa livre simplificado do MVP 3 como FCFF, não estima WACC, não projeta cada linha contábil separadamente e não considera ajustes adicionais além da dívida líquida definida no MVP 3. Bancos e seguradoras são rejeitados. O preço estimado depende das premissas informadas e não é um preço garantido nem uma recomendação.

O formulário e o histórico ficam na seção **Valuation** da [interface local](interface-mvp5.md). Calcule primeiro os [indicadores do MVP 3](indicadores-mvp3.md) para a DRE escolhida.
