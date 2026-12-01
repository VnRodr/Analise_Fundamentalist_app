"""Interface local da análise fundamentalista (MVP 5)."""

import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import streamlit as st

from analyzer.analytics.price_statistics import summarize_prices
from analyzer.calculations.service import run_indicators
from analyzer.database.dashboard import (
    analysis_snapshot, compare_indicators, import_logs, indicator_runs,
    indicators_for_run, list_companies, list_items, list_obm_fundamentals,
    list_periods, overview,
    valuation_runs, valuations_for_run,
)
from analyzer.database.reader import list_market_prices
from analyzer.database.watchlist_repository import (
    add_to_watchlist, list_watchlist, remove_from_watchlist,
)
from analyzer.valuation.dcf import ScenarioParameters, default_sensitivity_axes
from analyzer.valuation.service import (
    ValuationRequest, preview_inputs, run_valuation,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / "data" / "obm.db"
SCENARIO_LABELS = {
    "conservative": "Conservador",
    "base": "Base",
    "optimistic": "Otimista",
}
RATE_FIELDS = (
    ("revenue_growth", "Crescimento anual da receita"),
    ("ebit_margin", "Margem EBIT"),
    ("tax_rate", "Impostos sobre EBIT positivo"),
    ("depreciation_rate", "Depreciação / receita"),
    ("capex_rate", "CAPEX / receita"),
    ("working_capital_rate", "Δ capital de giro / Δ receita"),
    ("wacc", "WACC"),
    ("terminal_growth", "Crescimento terminal"),
)


def _decimal(value: str) -> Decimal:
    try:
        number = Decimal(value.strip().replace(",", "."))
    except (InvalidOperation, AttributeError):
        raise ValueError(f"Número decimal inválido: {value!r}") from None
    if not number.is_finite():
        raise ValueError("Use somente números decimais finitos")
    return number


def _rate(value: str, label: str) -> Decimal:
    if not value.strip():
        raise ValueError(f"Preencha {label}")
    return _decimal(value) / 100


def _money(value: str | Decimal | None, unit: str | None = None) -> str:
    if value is None:
        return "Ausente"
    number = Decimal(str(value))
    if unit == "RATIO":
        return f"{number * 100:.2f}%".replace(".", ",")
    formatted = f"{number:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{formatted} {unit}" if unit else formatted


def _company_selector(database: Path, key: str) -> dict | None:
    companies = list_companies(database)
    if not companies:
        st.info("Nenhum ativo OBM cadastrado. Use o coletor Java com um ticker B3.")
        return None
    by_id = {company["id"]: company for company in companies}
    selected = st.selectbox("Empresa", list(by_id),
                            format_func=lambda identifier: (
                                f"{by_id[identifier]['ticker']}/{by_id[identifier]['market']} — "
                                f"{by_id[identifier]['name']}"), key=key)
    return by_id[selected]


def _period_label(period: dict) -> str:
    return (f"{period['statement_type']} · {period['period_start']} a {period['period_end']} · "
            f"{period['scope']} · publicação {period['published_at']} · revisão {period['revision']}")


def _schema_ready(database: Path) -> bool:
    try:
        with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True) as connection:
            row = connection.execute(
                "SELECT 1 FROM schema_migrations WHERE version = 'V007__obm_fundamentals.sql'"
            ).fetchone()
            return row is not None
    except sqlite3.Error:
        return False


def show_overview(database: Path) -> None:
    st.header("Visão geral")
    summary = overview(database)
    first, second, third = st.columns(3)
    first.metric("Ativos", summary["companies"])
    second.metric("Demonstrativos", summary["periods"])
    third.metric("Pregões com cotação", summary["prices"])
    if summary["last_import"]:
        last = summary["last_import"]
        st.caption(f"Última importação: {last['status']} · {last['finished_at'] or 'em andamento'}")
        if last["error_message"]:
            st.warning(last["error_message"])
    st.subheader("Ativos acompanhados")
    watched = list_watchlist(database)
    if watched:
        st.dataframe(watched, hide_index=True)
    else:
        st.info("A watchlist está vazia. Adicione ativos na seção Watchlist.")
    st.caption("Dados observados, indicadores e estimativas são apresentados separadamente. "
               "A aplicação é educacional e não produz recomendação de investimento.")


def show_companies(database: Path) -> None:
    st.header("Ativos e histórico financeiro")
    company = _company_selector(database, "company_history")
    if company is None:
        return
    st.caption(f"Classe: {company['asset_type']} · Setor: {company['sector'] or 'Não informado'} "
               f"· Moeda: {company['currency']}")
    periods = list_periods(database, company["id"])
    if periods:
        selected = st.selectbox("Demonstrativo e revisão", periods,
                                format_func=_period_label, key="financial_period")
        st.caption(f"Fonte: {selected['source_uri']} · coletado em {selected['collected_at']} · "
                   f"SHA-256: {selected['checksum']}")
        items = list_items(database, selected["id"])
        st.dataframe([
            {"Conta": item["account_code"], "Descrição": item["account_name"],
             "Valor": item["amount"] if item["amount"] is not None else "Ausente",
             "Unidade": item["unit"], "Moeda": item["currency"],
             "Fonte": item["source_uri"]}
            for item in items
        ], hide_index=True)
    else:
        st.info("A OBM ainda não forneceu demonstrativos com contas para este ativo.")

    st.subheader("Preços diários")
    prices = list_market_prices(database, company["ticker"], company["market"])
    if not prices:
        st.info("Sem preços históricos. Use o coletor Java para consultar a OBM.")
        return
    latest = prices[-1]
    st.metric("Último fechamento armazenado", _money(latest.close, latest.currency),
              help=f"Pregão {latest.date}; fonte {latest.source_uri}. Não é cotação em tempo real.")
    st.caption(f"Última cotação: {latest.date} · {latest.source_uri} · coletada em {latest.collected_at}")
    chart_data = []
    for price in prices:
        chart_data.append({"date": str(price.date), "series": "Fechamento",
                           "value_text": str(price.close)})
        if price.high is not None:
            chart_data.append({"date": str(price.date), "series": "Máxima diária",
                               "value_text": str(price.high)})
    st.vega_lite_chart(chart_data, {
        "transform": [{"calculate": "toNumber(datum.value_text)", "as": "value"}],
        "mark": {"type": "line", "point": True},
        "encoding": {
            "x": {"field": "date", "type": "temporal", "title": "Pregão"},
            "y": {"field": "value", "type": "quantitative", "title": company["currency"]},
            "color": {"field": "series", "type": "nominal", "title": "Série"},
            "tooltip": [{"field": "date", "type": "temporal"},
                        {"field": "series", "type": "nominal"},
                        {"field": "value", "type": "quantitative"}],
        },
    }, alt="Evolução do fechamento e da máxima diária por pregão")
    with st.expander("Resumo mensal de fechamentos e máximas"):
        summaries = summarize_prices(prices, "month")
        st.dataframe([
            {"Mês": str(row.period_start)[:7], "Pregões": row.trading_days,
             "Média dos fechamentos": _money(row.average_close, row.currency),
             "Maior fechamento": _money(row.maximum_close, row.currency),
             "Maior máxima diária": (_money(row.maximum_high, row.currency)
                                     if row.maximum_high is not None else "Indisponível")}
            for row in summaries
        ], hide_index=True)
    st.dataframe([
        {"Pregão": str(price.date), "Fechamento": str(price.close),
         "Máxima": str(price.high) if price.high is not None else "Ausente",
         "Fechamento ajustado": (str(price.adjusted_close)
                                 if price.adjusted_close is not None else "Ausente"),
         "Moeda": price.currency, "Fonte": price.source_uri}
        for price in prices[-100:]
    ], hide_index=True)


def show_indicators(database: Path) -> None:
    st.header("Indicadores")
    company = _company_selector(database, "company_indicators")
    if company is None:
        return
    if company["asset_type"] != "equities":
        st.info("Os fundamentos de companhias são disponibilizados somente para ações.")
        return
    obm_rows = list_obm_fundamentals(database, company["id"])
    st.subheader("Fundamentos informados pela OBM")
    if obm_rows:
        st.dataframe([
            {"Métrica": row["metric_code"], "Período": row["fiscal_period"],
             "Valor": row["value"] if row["value"] is not None else "Ausente",
             "Origem primária": row["upstream_source_code"],
             "Referência": row["reference_date"], "Fonte": row["source_uri"]}
            for row in obm_rows
        ], hide_index=True)
    else:
        st.info("Sem fundamentos OBM coletados para esta ação.")
    st.subheader("Indicadores calculados localmente")
    dres = [period for period in list_periods(database, company["id"])
            if period["statement_type"] == "DRE"]
    if dres:
        anchor = st.selectbox("DRE para calcular", dres, format_func=_period_label,
                              key="indicator_period")
        if st.button("Calcular indicadores para esta DRE"):
            try:
                outcome = run_indicators(database, company["ticker"], company["market"],
                                         anchor["scope"], period_id=anchor["id"])
                st.success(f"Execução {outcome.run_id} registrada com cinco indicadores.")
            except (ValueError, OSError, sqlite3.Error) as error:
                st.error(str(error))
    else:
        st.info("A OBM ainda não forneceu uma DRE com contas para cálculo local.")

    runs = indicator_runs(database, company["id"])
    if not runs:
        st.info("Nenhuma execução de indicadores disponível.")
        return
    run = st.selectbox("Execução registrada", runs,
                       format_func=lambda row: (
                           f"#{row['id']} · {row['period_start']} a {row['period_end']} · "
                           f"{row['scope']} · revisão {row['revision']}"),
                       key="indicator_run")
    st.caption(f"Publicado em {run['published_at']} · calculado em {run['run_at']} · "
               f"modelo {run['model_version']}")
    st.dataframe([
        {"Indicador": row["indicator_code"], "Valor": _money(row["value"], row["unit"]),
         "Unidade": row["unit"], "Fórmula": row["formula"],
         "Versão": row["formula_version"],
         "Qualidade": ", ".join(row["quality_flags"]) or "Sem avisos"}
        for row in indicators_for_run(database, run["id"])
    ], hide_index=True)
    with st.expander("Fontes e valores usados"):
        st.json(analysis_snapshot(database, run["id"]))


def _scenario_form(name: str) -> dict[str, str]:
    fields = {}
    with st.expander(f"Cenário {SCENARIO_LABELS[name]}", expanded=name == "base"):
        columns = st.columns(2)
        for index, (field, label) in enumerate(RATE_FIELDS):
            fields[field] = columns[index % 2].text_input(
                f"{label} (%)", key=f"{name}_{field}",
                help="Use 10 para 10%, ou 0,5 para 0,5%. Sem premissas automáticas.",
            )
    return fields


def _build_scenarios(raw: dict[str, dict[str, str]]) -> tuple[ScenarioParameters, ...]:
    scenarios = []
    for name in SCENARIO_LABELS:
        values = {field: _rate(raw[name][field], f"{label} do cenário {SCENARIO_LABELS[name]}")
                  for field, label in RATE_FIELDS}
        scenarios.append(ScenarioParameters(name, **values))
    return tuple(scenarios)


def _show_valuation_run(database: Path, run_id: int, currency: str) -> None:
    rows = valuations_for_run(database, run_id)
    if not rows:
        return
    st.subheader(f"Resultado da execução #{run_id}")
    st.dataframe([
        {"Cenário": SCENARIO_LABELS.get(row["scenario"], row["scenario"]),
         "Preço estimado por ação": (_money(row["estimated_price"], currency)
                                      if row["estimated_price"] is not None else "Indisponível"),
         "Valor da firma": _money(row["results"].get("enterprise_value"),
                                 row["assumptions"]["inputs"]["amount_unit"]),
         "Valor do patrimônio": _money(row["results"].get("equity_value"),
                                      row["assumptions"]["inputs"]["amount_unit"]),
         "Margem de segurança": _money(row["results"].get("margin_of_safety"), "RATIO"),
         "Qualidade": ", ".join(row["quality_flags"]) or "Sem avisos"}
        for row in rows
    ], hide_index=True)
    st.caption("Estimativa dependente das premissas. Margem de segurança aparece apenas com "
               "cotação armazenada e preço estimado positivo; não é recomendação de compra ou venda.")
    chosen = st.selectbox("Detalhes do cenário", rows,
                          format_func=lambda row: SCENARIO_LABELS.get(row["scenario"], row["scenario"]),
                          key=f"valuation_detail_{run_id}")
    st.write("Projeções anuais")
    projections = chosen["results"].get("projections", [])
    if projections:
        st.vega_lite_chart([
            {"year": str(projection["year"]), "fcff_text": projection["fcff"]}
            for projection in projections
        ], {
            "transform": [{"calculate": "toNumber(datum.fcff_text)", "as": "fcff"}],
            "mark": {"type": "line", "point": True},
            "encoding": {
                "x": {"field": "year", "type": "ordinal", "title": "Ano projetado"},
                "y": {"field": "fcff", "type": "quantitative",
                      "title": f"FCFF ({chosen['assumptions']['inputs']['amount_unit']})"},
                "tooltip": [{"field": "year", "type": "ordinal"},
                            {"field": "fcff", "type": "quantitative"}],
            },
        }, alt=f"Projeção anual de FCFF do cenário {chosen['scenario']}")
    st.dataframe([
        {"Ano": projection["year"],
         "Receita": _money(projection["revenue"], chosen["assumptions"]["inputs"]["amount_unit"]),
         "EBIT": _money(projection["ebit"], chosen["assumptions"]["inputs"]["amount_unit"]),
         "Impostos": _money(projection["cash_tax"], chosen["assumptions"]["inputs"]["amount_unit"]),
         "Depreciação": _money(projection["depreciation"], chosen["assumptions"]["inputs"]["amount_unit"]),
         "CAPEX": _money(projection["capex"], chosen["assumptions"]["inputs"]["amount_unit"]),
         "Δ capital de giro": _money(projection["change_in_working_capital"],
                                     chosen["assumptions"]["inputs"]["amount_unit"]),
         "FCFF": _money(projection["fcff"], chosen["assumptions"]["inputs"]["amount_unit"])}
        for projection in projections
    ], hide_index=True)
    base = next((row for row in rows if row["scenario"] == "base"), None)
    if base and base["results"].get("sensitivity"):
        st.write("Sensibilidade do preço estimado: WACC × crescimento terminal")
        cells = base["results"]["sensitivity"]
        waccs = list(dict.fromkeys(cell["wacc"] for cell in cells))
        growths = list(dict.fromkeys(cell["terminal_growth"] for cell in cells))
        prices = {(cell["wacc"], cell["terminal_growth"]): cell["estimated_price"]
                  for cell in cells}
        matrix = []
        for wacc in waccs:
            row = {"WACC": _money(wacc, "RATIO")}
            for growth in growths:
                price = prices[(wacc, growth)]
                row[f"g {_money(growth, 'RATIO')}"] = (
                    _money(price, currency) if price is not None else "Inválido"
                )
            matrix.append(row)
        st.dataframe(matrix, hide_index=True)
    with st.expander("Premissas, fontes e limites"):
        st.json(analysis_snapshot(database, run_id))


def _valuation_history(database: Path, company: dict, new_run_id: int | None = None) -> None:
    runs = valuation_runs(database, company["id"])
    if not runs:
        st.info("Nenhuma execução de valuation registrada para esta empresa.")
        return
    options = {run["id"]: run for run in runs}
    run_id = st.selectbox("Execução de valuation", list(options),
                          index=list(options).index(new_run_id) if new_run_id in options else 0,
                          format_func=lambda identifier: (
                              f"#{identifier} · {options[identifier]['as_of_date']} · "
                              f"{options[identifier]['model_version']}"), key="valuation_run")
    _show_valuation_run(database, run_id, company["currency"])


def show_valuation(database: Path) -> None:
    st.header("Valuation por DCF")
    company = _company_selector(database, "company_valuation")
    if company is None:
        return
    if company["asset_type"] != "equities":
        st.info("Este DCF foi definido para empresas não financeiras, não para esta classe de ativo.")
        return
    dres = [period for period in list_periods(database, company["id"])
            if period["statement_type"] == "DRE"]
    if not dres:
        st.info("O DCF exige uma DRE com contas obtidas pela OBM.")
        _valuation_history(database, company)
        return
    period = st.selectbox("DRE-base", dres, format_func=_period_label, key="valuation_period")
    as_of_date = st.date_input("Data de referência", value=date.today(), key="valuation_date")
    if isinstance(as_of_date, tuple):
        st.error("Escolha uma única data de referência.")
        return
    try:
        observed, snapshot = preview_inputs(database, company["ticker"], company["market"],
                                            period["id"], as_of_date)
    except (ValueError, OSError, sqlite3.Error) as error:
        st.warning(str(error))
        if st.button("Calcular indicadores desta DRE"):
            try:
                run_indicators(database, company["ticker"], company["market"],
                               period["scope"], period_id=period["id"])
                st.rerun()
            except (ValueError, OSError, sqlite3.Error) as calculation_error:
                st.error(str(calculation_error))
        _valuation_history(database, company)
        return
    first, second, third = st.columns(3)
    first.metric("Receita-base observada", _money(observed.base_revenue, observed.amount_unit))
    second.metric("Dívida líquida calculada", _money(observed.net_debt, observed.amount_unit))
    third.metric("Última cotação até a data", _money(observed.market_price, observed.currency))
    st.caption(f"Receita: {snapshot['revenue']['source_uri']} · publicação {period['published_at']} "
               f"· revisão {period['revision']}")
    if snapshot["market_price"]:
        st.caption(f"Cotação de {snapshot['market_price']['date']}: "
                   f"{snapshot['market_price']['source_uri']}")
    else:
        st.info("Sem cotação até a data de referência; a margem de segurança ficará ausente.")
    st.info("Informe a quantidade absoluta de ações diluídas e todas as taxas dos três cenários. "
            "As taxas são percentuais; 10 significa 10%. Nenhuma premissa financeira é preenchida automaticamente.")
    with st.form("valuation_form"):
        shares_text = st.text_input("Ações diluídas (quantidade absoluta, sem separador de milhar)")
        shares_source = st.text_input("URI OBM da quantidade de ações diluídas",
                                      help="Informe a URL da resposta OBM que forneceu a quantidade.")
        years = st.number_input("Anos de projeção", min_value=1, max_value=10, value=5, step=1)
        raw = {name: _scenario_form(name) for name in SCENARIO_LABELS}
        submitted = st.form_submit_button("Calcular e registrar os cenários")
    new_run_id = None
    if submitted:
        try:
            shares = _decimal(shares_text)
            scenarios = _build_scenarios(raw)
            wacc_values, terminal_values = default_sensitivity_axes(scenarios[1])
            request = ValuationRequest(
                company["ticker"], company["market"], period["id"], as_of_date,
                shares, int(years), scenarios, wacc_values, terminal_values,
                shares_source,
            )
            new_run_id = run_valuation(database, request).run_id
            st.success(f"Três cenários registrados na execução #{new_run_id}.")
        except (ValueError, OSError, sqlite3.Error) as error:
            st.error(str(error))
    _valuation_history(database, company, new_run_id)


def show_comparison(database: Path) -> None:
    st.header("Comparador de empresas")
    companies = [company for company in list_companies(database)
                 if company["asset_type"] == "equities" and company["sector"]]
    sectors = sorted({company["sector"] for company in companies})
    if not sectors:
        st.info("Colete ações com setor informado pela OBM para comparar.")
        return
    sector = st.selectbox("Setor", sectors)
    matching = {company["id"]: company for company in companies if company["sector"] == sector}
    selected = st.multiselect("Empresas do mesmo setor", list(matching),
                              format_func=lambda identifier: (
                                  f"{matching[identifier]['ticker']}/{matching[identifier]['market']}"))
    if len(selected) < 2:
        st.info("Selecione pelo menos duas empresas do mesmo setor.")
        return
    currencies = {matching[identifier]["currency"] for identifier in selected}
    if len(currencies) > 1:
        st.warning("Moedas diferentes: compare somente indicadores adimensionais, como margens.")
    period_options = sorted({
        (period["period_start"], period["period_end"], period["scope"])
        for identifier in selected for period in list_periods(database, identifier)
        if period["statement_type"] == "DRE"
    }, reverse=True)
    if not period_options:
        st.info("As empresas selecionadas não têm DRE importada.")
        return
    start, end, scope = st.selectbox(
        "Intervalo comparável", period_options,
        format_func=lambda item: f"{item[0]} a {item[1]} · {item[2]}",
    )
    rows = compare_indicators(database, selected, start, end, scope)
    st.dataframe([
        {"Empresa": f"{row['ticker']}/{row['market']}",
         "Indicador": row.get("indicator_code", "—"),
         "Valor": _money(row.get("value"), row.get("unit")),
         "Unidade": row.get("unit", "—"),
         "Publicação": row.get("published_at", "—"),
         "Revisão": row.get("revision", "—"),
         "Versão da fórmula": row.get("formula_version", "—"),
         "Qualidade": ", ".join(row.get("quality_flags", [])) or "Sem avisos",
         "Estado": row["status"]}
        for row in rows
    ], hide_index=True)
    st.caption("A comparação usa exatamente o mesmo intervalo e escopo da DRE. "
               "Valores monetários absolutos dependem do porte e da unidade da empresa.")


def show_watchlist(database: Path) -> None:
    st.header("Watchlist")
    companies = list_companies(database)
    if companies:
        by_id = {company["id"]: company for company in companies}
        with st.form("watchlist_form"):
            company_id = st.selectbox("Adicionar ou atualizar empresa", list(by_id),
                                      format_func=lambda identifier: (
                                          f"{by_id[identifier]['ticker']}/{by_id[identifier]['market']}"))
            note = st.text_area("Nota pessoal", max_chars=500)
            submitted = st.form_submit_button("Salvar na watchlist")
        if submitted:
            try:
                add_to_watchlist(database, company_id, note)
                st.success("Watchlist atualizada.")
            except (ValueError, sqlite3.Error) as error:
                st.error(str(error))
    watched = list_watchlist(database)
    if not watched:
        st.info("Nenhuma empresa acompanhada ainda.")
    for item in watched:
        left, right = st.columns([4, 1])
        left.markdown(f"**{item['ticker']}/{item['market']} — {item['name']}**")
        left.caption(item["note"] or "Sem nota")
        if right.button("Remover", key=f"remove_{item['company_id']}"):
            remove_from_watchlist(database, item["company_id"])
            st.rerun()


def show_logs(database: Path) -> None:
    st.header("Atualizações e logs")
    logs = import_logs(database)
    if not logs:
        st.info("Ainda não há importações registradas.")
        return
    st.dataframe(logs, hide_index=True)
    st.caption("A atualização automática coordenada e o backup pertencem ao MVP 6.")


def main() -> None:
    st.set_page_config(page_title="Análise fundamentalista", page_icon="📊", layout="wide")
    st.title("Análise fundamentalista")
    st.sidebar.header("Banco local")
    database_text = st.sidebar.text_input("Caminho do SQLite", value=str(DEFAULT_DATABASE))
    database = Path(database_text).expanduser()
    if not database.is_file():
        st.info("Crie o banco com `init-db` e colete um ticker B3 pela OBM. Veja o README.")
        return
    if not _schema_ready(database):
        st.warning("O banco precisa das migrações até V007. Execute `init-db` no coletor Java "
                   "com este banco e o diretório `database/migrations`.")
        return
    pages = {
        "Visão geral": show_overview,
        "Ativos": show_companies,
        "Indicadores": show_indicators,
        "Valuation": show_valuation,
        "Comparador": show_comparison,
        "Watchlist": show_watchlist,
        "Atualizações e logs": show_logs,
    }
    selected = st.sidebar.radio("Seção", list(pages))
    try:
        pages[selected](database)
    except (OSError, sqlite3.Error, ValueError) as error:
        st.error(f"Não foi possível consultar o banco: {error}")


if __name__ == "__main__":
    main()
