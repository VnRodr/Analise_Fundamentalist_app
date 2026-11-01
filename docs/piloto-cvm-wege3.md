# Piloto real do MVP 1: WEG, DFP 2025

Este piloto verifica a carga manual Java e a leitura Python com dados de uma companhia não financeira. A fonte é o [conjunto de DFP da CVM](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp), distribuído sob [ODbL](https://opendefinition.org/licenses/odc-odbl/). O recorte foi extraído do [arquivo de 2025](https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_2025.zip) em 31/10/2026. A CVM atualiza os arquivos semanalmente; uma nova cópia pode conter revisões diferentes.

## Recorte e proveniência

- Companhia: WEG S.A., CNPJ `84.429.695/0001-11`; `WEGE3` e `B3` são a identificação de mercado acrescentada na preparação do TSV, não campos dos demonstrativos CSV da CVM.
- Documento `ID_DOC=154872`, referência `2025-12-31`, versão `1`, recebido em `2026-02-25`.
- Filtros: CNPJ e data de referência; maior `VERSAO` presente no ZIP; arquivos consolidados (`_con_`); exercício atual (`ORDEM_EXERC=ÚLTIMO`, fim em `2025-12-31`); moeda `REAL`; escala `MIL`.
- DRE e DFC são fluxos de `2025-01-01` a `2025-12-31`. BPA e BPP são posições em `2025-12-31`, com início e fim iguais no contrato local.
- Valores preservados como texto decimal em **milhares de reais** (`BRL_THOUSANDS`), sem multiplicação por mil. A classificação `Industrial` foi preenchida para o cadastro local da empresa.
- SHA-256 do ZIP usado: `cdce6cc0e0bb85128d48928a697841f66019965bf120858c6d9802a8b70f1184`. O [manifesto](../data/pilot/manifest.json) registra também o SHA-256 de cada TSV e a contagem de contas.

| Demonstrativo | Contas | Conta de conferência | Valor em milhares de BRL |
| --- | ---: | --- | ---: |
| DRE | 34 | `3.01` Receita de Venda de Bens e/ou Serviços | `40804110.0000000000` |
| DRE | 34 | `3.11` Lucro/Prejuízo Consolidado do Período | `6775958.0000000000` |
| BPA | 68 | — | — |
| BPP | 119 | `2.03` Patrimônio Líquido Consolidado | `18553364.0000000000` |
| DFC-MI | 56 | `6.01` Caixa Líquido Atividades Operacionais | `6451033.0000000000` |

São 277 contas em quatro demonstrativos. Os TSVs versionados estão em [`data/pilot/`](../data/pilot/). O banco de exemplo `data/investments.db` não participa deste piloto.

## Reproduzir a preparação

Na raiz do projeto:

```bash
curl -L --fail --output /tmp/dfp_cia_aberta_2025.zip \
  https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_2025.zip
sha256sum /tmp/dfp_cia_aberta_2025.zip
mise exec -- python scripts/prepare_weg_pilot.py \
  /tmp/dfp_cia_aberta_2025.zip /tmp/weg-pilot
```

Compare o SHA-256 do ZIP com o valor acima e os arquivos gerados com o manifesto versionado. Se o ZIP mudou, revise a nova versão da DFP antes de substituir os TSVs do piloto. O script lê apenas o ZIP local; ele não faz chamadas de API nem grava no SQLite.

## Importar e ler em banco separado

Na raiz do projeto, depois de instalar as ferramentas conforme o [README](../README.md):

```bash
mise exec -- gradle -p java-collector run --args="init-db ../data/pilot.db ../database/migrations"
mise exec -- gradle -p java-collector run --args="import-tsv ../data/pilot.db ../data/pilot/wege3_dfp_2025_dre_con.tsv"
mise exec -- gradle -p java-collector run --args="import-tsv ../data/pilot.db ../data/pilot/wege3_dfp_2025_bpa_con.tsv"
mise exec -- gradle -p java-collector run --args="import-tsv ../data/pilot.db ../data/pilot/wege3_dfp_2025_bpp_con.tsv"
mise exec -- gradle -p java-collector run --args="import-tsv ../data/pilot.db ../data/pilot/wege3_dfp_2025_dfc_mi_con.tsv"
mise exec -- python -m analyzer.database data/pilot.db WEGE3 B3
mise exec -- gradle -p java-collector test
```

Cada TSV representa um demonstrativo e gera um registro de importação. Uma segunda carga do mesmo demonstrativo e revisão é rejeitada pela restrição de unicidade. O SHA-256 salvo em `data_sources` é o do **TSV importado**; o SHA-256 do ZIP original permanece no manifesto. O banco `data/pilot.db` é ignorado pelo Git.

Depois da importação, o [analisador de indicadores](indicadores-mvp3.md) pode calcular margens, dívida líquida e fluxo de caixa livre com este mesmo banco.
Com os indicadores calculados, a [interface Streamlit](interface-mvp5.md) permite criar cenários de [DCF](valuation-mvp4.md) com premissas e quantidade de ações informadas pelo usuário.
