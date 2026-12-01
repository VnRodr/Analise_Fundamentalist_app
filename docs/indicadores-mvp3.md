# Indicadores locais (MVP 3)

O analisador Python mantém cinco fórmulas para demonstrativos consolidados. **Elas só podem usar contas contábeis provenientes da OBM.** A rota `/fundamentals` fornece métricas já calculadas pela OBM; essas séries ficam em `obm_fundamentals` e são mostradas separadamente, sem serem atribuídas ao analisador local.

| Indicador local | Fórmula |
| --- | --- |
| Margem bruta | DRE `3.03` ÷ receita `3.01` |
| Margem operacional | DRE `3.05` ÷ receita `3.01` |
| Margem líquida | lucro consolidado DRE `3.11` ÷ receita `3.01` |
| Dívida líquida | BPP `2.01.04` + BPP `2.02.01` − caixa BPA `1.01.01` |
| Fluxo de caixa livre simplificado | caixa operacional DFC_MI `6.01` − CAPEX; CAPEX = −(`6.02.02` + `6.02.03`) |

O módulo preserva `Decimal`, período, revisão, unidade, fórmula e proveniência. DRE, BPA/BPP e DFC_MI precisam ser comparáveis. Entradas ausentes geram valor `NULL` ou impedem o cálculo; não são tratadas como zero.

No estado atual, a OBM retornou `lines: []` para WEGE3/2025. O coletor não grava demonstrativos sem contas, então não há comando operacional para executar essas fórmulas num banco novo. Quando a ingestão de contas verificáveis estiver pronta, o comando será:

```bash
cd python-analyzer
mise exec -- python -m analyzer.calculations ../data/obm.db WEGE3 --period-end 2025-12-31
```

P/L, P/VP e ROE exigem insumos adicionais e continuam fora deste módulo. Os cálculos são analíticos, sem recomendação de investimento.
