"""Telas locais para pesquisa, cotações e fundamentos obtidos pela OBM."""

import sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
from html import escape
from pathlib import Path

import streamlit as st

from analyzer.analytics.history import missing_years, select_history, years_before
from analyzer.analytics.fair_value import analyze_graham
from analyzer.analytics.price_statistics import percentage_change, summarize_prices, twelve_month_change
from analyzer.database.dashboard import import_logs, list_companies, list_obm_fundamentals, overview
from analyzer.database.reader import list_market_prices
from analyzer.database.watchlist_repository import add_to_watchlist, list_watchlist, remove_from_watchlist
from chart_specs import annual_comparison_spec, price_history_spec
from collector_bridge import (
    CollectorError, api_key_available, collect_fundamentals, collect_prices,
    collector_available, initialize_database, search_assets,
)
from indicator_catalog import (
    INDICATOR_GROUPS, MAIN_CARD_LABELS, MAIN_INDICATORS, MAIN_INDICATOR_GROUPS,
    OTHER_GROUP, PERCENT_INDICATORS, group_codes,
    indicator_name as _indicator_name,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / "data" / "obm.db"
ASSET_TYPES = {"equities": "Ação", "bdrs": "BDR", "fiis": "FII", "etfs": "ETF"}
ASSET_DETAIL_PAGE = "Detalhes do ativo"


def _open_asset(asset: dict) -> None:
    st.session_state["selected_asset"] = asset
    st.session_state["section"] = ASSET_DETAIL_PAGE


def _show_asset_list() -> None:
    st.session_state["section"] = "Ativos"
    st.session_state.pop("collected_asset_choice", None)


def _open_collected_asset() -> None:
    ticker = st.session_state["collected_asset_choice"]
    if ticker is not None:
        _open_asset({"ticker": ticker})


def _switch_asset(key: str) -> None:
    ticker = st.session_state[key]
    if ticker is not None:
        st.session_state["selected_asset"] = {"ticker": ticker}


def _money(value: str | Decimal | None, unit: str | None = None) -> str:
    if value is None:
        return "Ausente"
    number = Decimal(str(value))
    with localcontext() as context:
        context.rounding = ROUND_HALF_UP
        formatted = f"{number:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if formatted == "-0,00":
        formatted = "0,00"
    return f"{formatted} {unit}" if unit else formatted


def _percent(value: Decimal | None) -> str | None:
    return f"{value:+.2f}%".replace(".", ",") if value is not None else None


def _fundamental_value(value: str | None) -> str:
    """Formata somente a apresentação; mantém a precisão original no SQLite."""
    if value is None:
        return "Ausente"
    with localcontext() as context:
        context.rounding = ROUND_HALF_UP
        formatted = f"{Decimal(value):,.2f}"
    if formatted == "-0.00":
        formatted = "0.00"
    integer, fraction = formatted.split(".")
    fraction = fraction.rstrip("0")
    return integer.replace(",", ".") + (f",{fraction}" if fraction else "")


def _indicator_value(code: str, value: str | None) -> str:
    if value is None:
        return "Ausente"
    if code in PERCENT_INDICATORS:
        return f"{_money(Decimal(value) * 100)}%"
    return _fundamental_value(value)


def _currency_prefix(currency: str) -> str:
    return {"BRL": "R$", "USD": "US$", "EUR": "€"}.get(currency, currency)


def _month_year_br(period: str) -> str:
    months = ("jan", "fev", "mar", "abr", "mai", "jun",
              "jul", "ago", "set", "out", "nov", "dez")
    parsed = date.fromisoformat(period)
    return f"{months[parsed.month - 1]}/{parsed.year}"


def _full_decimal(value: str) -> str:
    number = Decimal(value)
    formatted = format(abs(number), "f")
    integer, _, fraction = formatted.partition(".")
    grouped = f"{int(integer):,}".replace(",", ".")
    fraction = fraction.rstrip("0")
    sign = "−" if number < 0 else ""
    return f"{sign}{grouped}" + (f",{fraction}" if fraction else "")


def _compact_indicator_value(code: str, value: str | None, currency: str) -> tuple[str, str]:
    if value is None:
        return "Ausente", "Ausente"
    number = Decimal(value)
    monetary_codes = {"revenue_ltm", "net_income_ltm", "ebitda_ltm", "gross_debt",
                      "net_debt", "market_cap"}
    if code in monetary_codes:
        magnitude = abs(number)
        unit = "bi" if magnitude >= Decimal("1000000000") else (
            "mi" if magnitude >= Decimal("1000000") else None
        )
        if unit:
            scale = Decimal("1000000000") if unit == "bi" else Decimal("1000000")
            with localcontext() as context:
                context.rounding = ROUND_HALF_UP
                compact = f"{number / scale:,.1f}".replace(",", "_").replace(".", ",").replace("_", ".")
            display = f"{_currency_prefix(currency)} {compact} {unit}"
            full = f"{_currency_prefix(currency)} {_full_decimal(value)}"
            return display, full
        full = f"{_currency_prefix(currency)} {_full_decimal(value)}"
        return full, full
    if code == "pl_ratio":
        return f"{_fundamental_value(value)}x", _indicator_value(code, value)
    if code == "current_ratio":
        with localcontext() as context:
            context.rounding = ROUND_HALF_UP
            formatted = f"{number:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        return formatted, _indicator_value(code, value)
    return _indicator_value(code, value), _indicator_value(code, value)


def _indicator_change(rows: list[dict], current: dict, currency: str) -> tuple[str, str] | None:
    code = current["metric_code"]
    if current["value"] is None:
        return None
    previous = max(
        (row for row in rows if row["metric_code"] == code
         and row["fiscal_period"] < current["fiscal_period"] and row["value"] is not None),
        key=lambda row: row["fiscal_period"], default=None,
    )
    if previous is None:
        return None
    difference = Decimal(current["value"]) - Decimal(previous["value"])
    if difference == 0:
        arrow, trend, sign = "→", "neutral", ""
    else:
        arrow = "▲" if difference > 0 else "▼"
        higher_is_positive = {"revenue_ltm", "net_income_ltm", "net_margin", "roe", "roe_ltm"}
        trend = ("positive" if difference > 0 else "negative") if code in higher_is_positive else "neutral"
        sign = "+" if difference > 0 else "−"
    magnitude = abs(difference)
    if code in PERCENT_INDICATORS:
        amount = f"{_fundamental_value(str(magnitude * 100))} p.p."
    elif code in {"revenue_ltm", "net_income_ltm", "ebitda_ltm", "gross_debt",
                  "net_debt", "market_cap"}:
        compact, _ = _compact_indicator_value(code, str(magnitude), currency)
        amount = compact
    elif code == "pl_ratio":
        amount = f"{_fundamental_value(str(magnitude))}x"
    elif code == "current_ratio":
        amount = f"{Decimal(magnitude):.2f}".replace(".", ",")
    else:
        previous_value = abs(Decimal(previous["value"]))
        relative_change = (magnitude / previous_value * 100) if previous_value else magnitude
        amount = f"{_fundamental_value(str(relative_change))}%"
    return f"{arrow} {sign}{amount} · vs. {_month_year_br(previous['fiscal_period'])}", trend


def _collected_status(rows: list[dict]) -> tuple[str, str]:
    timestamps = [row.get("collected_at") for row in rows if row.get("collected_at")]
    if not timestamps:
        return "Fundamentos ainda não coletados", "stale"
    value = max(timestamps)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        local_time = parsed.astimezone()
        age = datetime.now().astimezone() - local_time
        age_days = age.days
        label = f"Atualizado em {local_time.strftime('%d/%m/%Y %H:%M')}"
        if age >= timedelta(days=7):
            return f"{label} · há {age_days} dias", "stale"
        return label, "fresh"
    except ValueError:
        return f"Atualizado em {_date_br(value[:10])}", "fresh"


def _intro(kicker: str, title: str, description: str) -> None:
    st.markdown(f'<p class="eyebrow">{kicker}</p>', unsafe_allow_html=True)
    st.header(title)
    st.markdown(f'<p class="page-intro">{description}</p>', unsafe_allow_html=True)


def _indicator_asset_header(database: Path, key: str) -> tuple[dict, list[dict]] | None:
    companies = list_companies(database)
    if not companies:
        st.info("Nenhum ativo cadastrado. Pesquise um nome ou ticker na seção Ativos.")
        return None
    by_id = {company["id"]: company for company in companies}
    options = list(by_id)
    selected = st.session_state.get(key, options[0])
    if selected not in by_id:
        selected = options[0]
    heading, selector, actions = st.columns([1.35, 1, 1.3], gap="medium",
                                            vertical_alignment="center")
    company = by_id[selected]
    heading.markdown(
        '<div class="indicator-asset-heading">'
        f'<h1>{escape(company["ticker"])}</h1>'
        f'<div>{escape(company["name"])}</div></div>',
        unsafe_allow_html=True,
    )
    selected_id = selector.selectbox(
        "Trocar ativo", options, index=options.index(selected),
        format_func=lambda identifier: f"{by_id[identifier]['ticker']} · {by_id[identifier]['name']}",
        key=key, label_visibility="collapsed", help="Escolha o ativo cujos indicadores serão exibidos.",
    )
    selected_company = by_id[selected_id]
    rows = list_obm_fundamentals(database, selected_company["id"])
    if selected_company["asset_type"] == "equities":
        status_col, button_col = actions.columns([1.4, 1], gap="small",
                                                 vertical_alignment="center")
        updated_label, freshness = _collected_status(rows)
        status_col.markdown(
            f'<div class="indicator-update-status indicator-update-status--{freshness}">'
            f'{escape(updated_label)}</div>', unsafe_allow_html=True,
        )
        with button_col.container(key="indicator-refresh-action"):
            if st.button(
                "Atualizar", icon=":material/refresh:",
                disabled=not (collector_available() and api_key_available()),
                key=f"refresh_fundamentals_{selected_company['id']}",
                help="Coletar novamente os fundamentos deste ativo pela OBM.",
                width="content",
            ):
                try:
                    with st.spinner("Coletando fundamentos da OBM..."):
                        result = collect_fundamentals(database, selected_company["ticker"])
                    st.session_state["notice"] = result
                    st.rerun()
                except CollectorError as error:
                    st.error(str(error))
    return selected_company, rows


def _schema_ready(database: Path) -> bool:
    try:
        with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True) as connection:
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            columns = {row[1] for row in connection.execute("PRAGMA table_info(companies)")}
            application_id = connection.execute("PRAGMA application_id").fetchone()[0]
            return (application_id == 1329741105
                    and tables == {"companies", "data_sources", "market_prices",
                                   "obm_fundamentals", "import_logs", "watchlist"}
                    and {"asset_type", "source_id"} <= columns)
    except sqlite3.Error:
        return False


def _collector_hint() -> bool:
    if not collector_available():
        st.info("Para pesquisar e coletar, prepare o Java na raiz do projeto: "
                "mise exec -- gradle -p java-collector installDist")
        return False
    if not api_key_available():
        st.info("Para consultar a OBM, defina OBM_API_KEY no ambiente ou em .env local.")
        return False
    return True


@st.cache_data(ttl=300, show_spinner=False)
def _cached_search(query: str, page: int) -> dict:
    return search_assets(query, page)


def _search_panel() -> None:
    with st.container(border=True):
        st.subheader("Pesquisar na OBM")
        st.caption("Encontre ação, BDR, FII ou ETF por nome ou ticker. A busca só ocorre ao confirmar.")
        with st.form("asset_search", border=False):
            query = st.text_input("Nome ou ticker", placeholder="Ex.: Weg ou WEGE3", max_chars=200)
            submitted = st.form_submit_button("Pesquisar", type="primary")
        if submitted:
            if query.strip():
                st.session_state["search_query"] = query.strip()
                st.session_state["search_page"] = 1
                st.session_state["search_pending"] = True
                st.session_state.pop("search_payload", None)
            else:
                st.session_state.pop("search_query", None)
                st.session_state.pop("search_payload", None)
                st.warning("Digite um nome ou ticker.")
        active_query = st.session_state.get("search_query")
        if not active_query or not _collector_hint():
            return
        page = st.session_state.get("search_page", 1)
        if st.session_state.pop("search_pending", False):
            try:
                with st.spinner("Consultando o catálogo da OBM..."):
                    st.session_state["search_payload"] = _cached_search(active_query, page)
            except CollectorError as error:
                st.error(str(error))
                return
        result = st.session_state.get("search_payload")
        if result is None:
            return
        assets = sorted(result["results"],
                        key=lambda item: item["ticker"].casefold() != active_query.casefold())
        st.caption(f"{result['total']} resultado(s) para “{active_query}” · página {page}")
        if assets:
            chosen = st.selectbox(
                "Resultados", range(len(assets)), key=f"search_result_{active_query}_{page}",
                format_func=lambda index: (
                    f"{assets[index]['ticker']} · {assets[index]['name']} "
                    f"({ASSET_TYPES.get(assets[index]['type'], assets[index]['type'])})"),
            )
            st.button("Selecionar ativo", key="select_search_asset", on_click=_open_asset,
                      args=(assets[chosen],))
        else:
            st.info("Nenhum ativo das classes suportadas nesta página.")
        previous, following, _ = st.columns([1, 1, 5])
        if previous.button("← Anterior", disabled=page <= 1):
            st.session_state["search_page"] = page - 1
            st.session_state["search_pending"] = True
            st.session_state.pop("search_payload", None)
            st.rerun()
        if following.button("Próxima →", disabled=page * result["page_size"] >= result["total"]):
            st.session_state["search_page"] = page + 1
            st.session_state["search_pending"] = True
            st.session_state.pop("search_payload", None)
            st.rerun()


def _collect_panel(database: Path, ticker: str, asset_type: str) -> None:
    with st.container(border=True):
        st.subheader("Coletar histórico da OBM")
        st.caption("Os preços serão gravados no SQLite antes de aparecerem nos gráficos. "
                   "Uma coleta longa pode levar minutos e consumir a cota da API.")
        if not _collector_hint():
            return
        with st.form(f"collect_{ticker}", border=False):
            first, last = st.columns(2)
            start = first.date_input("Data inicial", value=years_before(date.today(), 10),
                                     key=f"collect_start_{ticker}")
            end = last.date_input("Data final", value=date.today(), key=f"collect_end_{ticker}")
            submitted = st.form_submit_button("Coletar cotações", type="primary")
        if submitted:
            try:
                with st.spinner("Coletando e gravando cotações no SQLite..."):
                    result = collect_prices(database, ticker, start, end)
                st.session_state["notice"] = result
                st.rerun()
            except CollectorError as error:
                st.error(str(error))
        if asset_type == "equities" and st.button("Coletar fundamentos", key=f"fundamentals_{ticker}"):
            try:
                with st.spinner("Coletando fundamentos..."):
                    result = collect_fundamentals(database, ticker)
                st.session_state["notice"] = result
                st.rerun()
            except CollectorError as error:
                st.error(str(error))


def show_overview(database: Path) -> None:
    _intro("PANORAMA", "Visão geral", "Dados locais recebidos da OBM, com origem e data de coleta.")
    summary = overview(database)
    first, second, third = st.columns(3)
    first.metric("Ativos", summary["companies"])
    second.metric("Pregões com cotação", summary["prices"])
    third.metric("Fundamentos OBM", summary["fundamentals"])
    left, right = st.columns([2, 1], gap="large")
    with left:
        st.subheader("Ativos acompanhados")
        watched = list_watchlist(database)
        if watched:
            st.dataframe(watched, hide_index=True, width="stretch", row_height=44)
        else:
            st.info("A watchlist está vazia. Adicione ativos na seção Watchlist.")
    with right:
        st.subheader("Última coleta")
        last = summary["last_import"]
        if last:
            st.write(f"**{last['status']}**")
            st.caption(last["finished_at"] or "Em andamento")
            if last["error_message"]:
                st.warning(last["error_message"])
        else:
            st.info("Ainda não há coletas registradas.")
    st.caption("Esta ferramenta apresenta dados e estatísticas, sem recomendação de investimento.")


def _history_window(prices: list, ticker: str) -> tuple[list, date, date]:
    last_quote = prices[-1].date
    option = st.session_state.get(f"window_{ticker}", "5 anos")
    end = st.session_state.get(f"history_end_{ticker}", last_quote)
    years = 10 if option == "10 anos" else 5
    start = years_before(end, years)
    selected = select_history(prices, years, end=end)
    return selected, start, end


def _date_br(day: date | str) -> str:
    return date.fromisoformat(day).strftime("%d/%m/%Y") if isinstance(day, str) else day.strftime("%d/%m/%Y")


def _latest_fundamental(rows: list[dict], code: str) -> dict | None:
    return max((row for row in rows if row["metric_code"] == code),
               key=lambda row: row["fiscal_period"], default=None)


def _fundamental_card(rows: list[dict], code: str, as_percent: bool = False) -> tuple[str, str]:
    row = _latest_fundamental(rows, code)
    if row is None:
        return "Ausente", "Sem dado coletado"
    period = f"Período fiscal: {_date_br(row['fiscal_period'])}"
    if row["value"] is None:
        return "Ausente", period
    value = Decimal(row["value"])
    if as_percent:
        value *= 100  # dy_12m é armazenado como razão decimal pela OBM.
    formatted = _money(value)
    return (f"{formatted}%" if as_percent else formatted), period


def _asset_card(label: str, value: str, detail: str, *, trend: str = "neutral",
                change: str | None = None, change_trend: str = "neutral") -> None:
    change_html = (f'<span class="asset-card__change asset-card__change--{change_trend}">'
                   f'{escape(change)}</span>') if change else ""
    st.markdown(
        f'<div class="asset-card asset-card--{trend}" role="group" aria-label="{escape(label)}">'
        f'<div class="asset-card__label">{escape(label)}</div>'
        f'<div class="asset-card__value">{escape(value)}</div>'
        f'{change_html}<div class="asset-card__detail">{escape(detail)}</div></div>',
        unsafe_allow_html=True,
    )


def _show_asset_cards(database: Path, company: dict, prices: list) -> None:
    latest = prices[-1]
    previous = (prices[-2] if len(prices) > 1
                and (latest.date - prices[-2].date).days <= 7
                and prices[-2].currency == latest.currency else None)
    day_change = percentage_change(previous.close, latest.close) if previous else None
    year_change = twelve_month_change(prices)
    fundamentals = list_obm_fundamentals(database, company["id"]) if company["asset_type"] == "equities" else []
    quote = f"R$ {_money(latest.close)}" if latest.currency == "BRL" else _money(latest.close, latest.currency)
    day_trend = "positive" if day_change is not None and day_change > 0 else (
        "negative" if day_change is not None and day_change < 0 else "neutral")
    year_trend = "positive" if year_change and year_change.percentage > 0 else (
        "negative" if year_change and year_change.percentage < 0 else "neutral")
    year_detail = (f"Base {'ajustada' if year_change.basis == 'adjusted' else 'bruta'} · "
                   f"desde {_date_br(year_change.start_date)}") if year_change else "Histórico de 12 meses indisponível"
    day_label = "Sem pregão anterior recente"
    if day_change is not None:
        arrow = "↑" if day_change > 0 else "↓" if day_change < 0 else "→"
        percent = _percent(day_change) if day_change != 0 else "0,00%"
        day_label = f"{arrow} {percent} vs. cotação anterior"
    pl, pl_period = _fundamental_card(fundamentals, "pl_ratio")
    pvp, pvp_period = _fundamental_card(fundamentals, "p_vp")
    dy, dy_period = _fundamental_card(fundamentals, "dy_12m", as_percent=True)
    cards = (
        ("Cotação", quote, f"Último pregão: {_date_br(latest.date)}", "neutral",
         day_label, day_trend),
        ("Variação (12M)", _percent(year_change.percentage) if year_change else "Ausente",
         year_detail, year_trend, None, "neutral"),
        ("P/L", pl, pl_period, "negative" if pl.startswith("-") else "neutral", None, "neutral"),
        ("P/VP", pvp, pvp_period, "negative" if pvp.startswith("-") else "neutral", None, "neutral"),
        ("DY (12M)", dy, dy_period, "negative" if dy.startswith("-") else "neutral", None, "neutral"),
    )
    with st.container(key="asset-summary-cards"):
        for column, (label, value, detail, trend, change, change_trend) in zip(
            st.columns(5, gap="small"), cards,
        ):
            with column:
                _asset_card(label, value, detail, trend=trend, change=change, change_trend=change_trend)


def _show_history(database: Path, company: dict) -> None:
    ticker = company["ticker"]
    prices = list_market_prices(database, ticker, company["market"])
    if not prices:
        st.info("Este ativo ainda não tem preços coletados. Use a coleta da OBM abaixo.")
        with st.expander("Coletar dados deste ativo", expanded=True, key=f"collect_section_{ticker}"):
            _collect_panel(database, ticker, company["asset_type"])
        return
    st.caption(f"{ASSET_TYPES.get(company['asset_type'], company['asset_type'])} · "
               f"{company['sector'] or 'Setor não informado'} · {company['currency']}")
    selected, start, end = _history_window(prices, ticker)
    with st.expander("Resumo do ativo", expanded=True, key=f"summary_section_{ticker}"):
        _show_asset_cards(database, company, prices)
        if not selected:
            st.info("Não há pregões armazenados nessa janela.")
        else:
            if (selected[0].date - start).days > 30:
                st.info(f"Cobertura parcial: a janela começa em {start}, mas o primeiro pregão "
                        f"armazenado é {selected[0].date}.")
            absent = missing_years(selected, start, end)
            if absent:
                st.warning("Anos sem cotação na janela: " + ", ".join(map(str, absent)))

    with st.expander("Evolução do preço", expanded=True, key=f"price_section_{ticker}"):
        period_control, end_control = st.columns([2, 1], gap="medium")
        period_control.segmented_control(
            "Período do gráfico", ("5 anos", "10 anos"), default="5 anos", required=True,
            key=f"window_{ticker}",
        )
        end_control.date_input("Fim da janela", value=prices[-1].date, max_value=prices[-1].date,
                               key=f"history_end_{ticker}")
        if not selected:
            st.info("Não há cotações armazenadas no período escolhido.")
        else:
            adjusted_available = any(price.adjusted_close is not None for price in selected)
            basis = st.radio("Base da série", ("Ajustado", "Bruto") if adjusted_available else ("Bruto",),
                             horizontal=True,
                             key=f"price_basis_{ticker}_{'adjusted' if adjusted_available else 'raw'}")
            adjusted = basis == "Ajustado"
            if adjusted and any(price.adjusted_close is None for price in selected):
                st.caption("Pregões sem fechamento ajustado aparecem como lacunas na série.")
            st.echarts_chart(price_history_spec(selected, adjusted), height=500, theme=None,
                            renderer="svg", key=f"price_chart_{ticker}",
                            alt=f"Fechamento {basis.lower()} de {ticker} entre {selected[0].date} e {selected[-1].date}")
            st.caption("Verde indica alta, vermelho indica queda e cinza indica estabilidade na base exibida. "
                       "O cartão de cotação compara os dois fechamentos brutos mais recentes armazenados.")
    if not selected:
        with st.expander("Coletar dados deste ativo", expanded=True, key=f"collect_section_{ticker}"):
            _collect_panel(database, ticker, company["asset_type"])
        return
    annual = summarize_prices(selected, "year")
    with st.expander("Comparação anual", expanded=True, key=f"annual_section_{ticker}"):
        st.caption("Média e maiores valores usam preços brutos nominais. "
                   "Anos de início e fim podem estar incompletos. A maior máxima fica ausente "
                   "se algum pregão do ano não tiver esse dado.")
        st.echarts_chart(annual_comparison_spec(annual), height=420, theme=None,
                        renderer="svg", key=f"annual_chart_{ticker}",
                        alt=f"Comparação anual de média, maior fechamento e máxima diária de {ticker}")
        st.dataframe([
            {"Ano": row.period_start.year,
             "Média dos fechamentos": _money(row.average_close, row.currency),
             "Maior fechamento": _money(row.maximum_close, row.currency),
             "Maior máxima diária": _money(row.maximum_high, row.currency)}
            for row in annual
        ], hide_index=True, width="stretch", row_height=44)
    with st.expander("Resumo mensal", key=f"monthly_section_{ticker}"):
        monthly = summarize_prices(selected, "month")
        st.dataframe([
            {"Mês": str(row.period_start)[:7],
             "Média dos fechamentos": _money(row.average_close, row.currency),
             "Maior fechamento": _money(row.maximum_close, row.currency),
             "Maior máxima diária": _money(row.maximum_high, row.currency)}
            for row in monthly
        ], hide_index=True, width="stretch", row_height=44)
    with st.expander("Cotações diárias", key=f"daily_section_{ticker}"):
        st.dataframe([
            {"Pregão": str(price.date), "Fechamento bruto": str(price.close),
             "Fechamento ajustado": str(price.adjusted_close) if price.adjusted_close is not None else "Ausente",
             "Máxima bruta": str(price.high) if price.high is not None else "Ausente"}
            for price in selected[-100:]
        ], hide_index=True, width="stretch", row_height=44)
    with st.expander("Atualizar dados deste ativo pela OBM", key=f"collect_section_{ticker}"):
        _collect_panel(database, ticker, company["asset_type"])


def show_companies(database: Path) -> None:
    _intro("MERCADO B3", "Ativos", "Pesquise na OBM ou escolha um ativo já coletado para abrir seu histórico.")
    _search_panel()
    companies = list_companies(database)
    by_ticker = {company["ticker"]: company for company in companies}
    if companies:
        with st.container(border=True):
            st.subheader("Ativos já coletados")
            st.selectbox("Escolha um ativo", list(by_ticker), index=None,
                         format_func=lambda ticker: f"{ticker} · {by_ticker[ticker]['name']}",
                         placeholder="Selecione para abrir o histórico",
                         key="collected_asset_choice", on_change=_open_collected_asset)
    else:
        st.info("Pesquise um ativo acima para iniciar a coleta.")


def show_asset_detail(database: Path) -> None:
    selected = st.session_state["selected_asset"]
    ticker = selected["ticker"]
    companies = list_companies(database)
    by_ticker = {company["ticker"]: company for company in companies}
    company = by_ticker.get(ticker)
    _intro("HISTÓRICO DO ATIVO", f"{ticker} · {company['name'] if company else selected.get('name', 'Ativo da OBM')}",
           "Cotações armazenadas, estatísticas e atualização deste ativo.")
    back, switcher = st.columns([1, 2], gap="large")
    back.button("← Voltar aos ativos", on_click=_show_asset_list)
    if companies:
        options = list(by_ticker)
        key = f"switch_asset_{ticker}"
        switcher.selectbox("Trocar de ativo", options,
                           index=options.index(ticker) if ticker in by_ticker else None,
                           format_func=lambda item: f"{item} · {by_ticker[item]['name']}",
                           key=key, on_change=_switch_asset, args=(key,),
                           placeholder="Selecione outro ativo")
    if company:
        _show_history(database, company)
    else:
        st.info("Este ativo foi encontrado na OBM, mas ainda não tem dados no SQLite.")
        _collect_panel(database, ticker, selected.get("type", ""))


def _indicator_table(rows: list[dict], codes: set[str], *, height: int = 420) -> None:
    selected = [row for row in rows if row["metric_code"] in codes]
    if not selected:
        st.info("Nenhum indicador deste grupo no período selecionado.")
        return
    st.dataframe([
        {"Indicador": _indicator_name(row["metric_code"]),
         "Valor": _indicator_value(row["metric_code"], row["value"]),
         "Período fiscal": row["fiscal_period"],
         "Data de referência": row["reference_date"],
         "Origem primária": row["upstream_source_code"]}
        for row in selected
    ], hide_index=True, width="stretch", height=height, row_height=44, column_config={
        "Indicador": st.column_config.TextColumn(width="large"),
        "Valor": st.column_config.TextColumn(width="medium"),
        "Período fiscal": st.column_config.TextColumn(width="medium"),
        "Data de referência": st.column_config.TextColumn(width="medium"),
        "Origem primária": st.column_config.TextColumn(width="medium"),
    })


def _latest_indicator_rows(rows: list[dict]) -> list[dict]:
    """Seleciona a data fiscal mais recente de cada métrica no intervalo filtrado."""
    latest_period = {}
    for row in rows:
        code = row["metric_code"]
        latest_period[code] = max(latest_period.get(code, row["fiscal_period"]),
                                  row["fiscal_period"])
    return [row for row in rows if row["fiscal_period"] == latest_period[row["metric_code"]]]


def _indicator_cards(rows: list[dict], codes: set[str], *, history_rows: list[dict] | None = None,
                    currency: str = "BRL", columns: int = 3) -> None:
    selected = _latest_indicator_rows([row for row in rows if row["metric_code"] in codes])
    if not selected:
        st.info("Nenhum indicador deste grupo no período selecionado.")
        return
    catalog_order = [code for group in INDICATOR_GROUPS.values() for code in group]
    order = {code: position for position, code in enumerate(catalog_order)}
    selected.sort(key=lambda row: (order.get(row["metric_code"], len(order)),
                                   _indicator_name(row["metric_code"]).casefold()))
    cards = []
    history_rows = history_rows if history_rows is not None else rows
    for row in selected:
        code = row["metric_code"]
        label = MAIN_CARD_LABELS.get(code, _indicator_name(code))
        value, full_value = _compact_indicator_value(code, row["value"], currency)
        change = _indicator_change(history_rows, row, currency)
        if change:
            change_text, direction = change
            change_html = (f'<div class="indicator-card__change indicator-card__change--{direction}">'
                           f'{escape(change_text)}</div>')
        else:
            change_html = '<div class="indicator-card__change" aria-hidden="true"></div>'
        cards.append(
            f'<div class="indicator-card" role="group" aria-label="{escape(label)}: {escape(full_value)}">'
            f'<div class="indicator-card__label">{escape(label)}</div>'
            f'<div class="indicator-card__body">{change_html}'
            f'<div class="indicator-card__value" title="{escape(full_value)}">{escape(value)}</div></div>'
            '</div>'
        )
    st.markdown(f'<div class="indicator-card-grid indicator-card-grid--{columns}">'
                + ''.join(cards) + '</div>', unsafe_allow_html=True)


def _indicator_history(rows: list[dict], company_id: int, granularity: str) -> None:
    st.subheader("Histórico de indicadores")
    if granularity != "Todos":
        st.caption("A tabela mostra os registros do período fiscal selecionado, com rolagem interna.")
        _indicator_table(rows, {row["metric_code"] for row in rows})
        return
    years = st.segmented_control("Anos anteriores", ("5 anos", "10 anos"), default="5 anos",
                                 required=True, key=f"indicator_history_years_{company_id}")
    count = 10 if years == "10 anos" else 5
    latest_year = max(int(row["fiscal_period"][:4]) for row in rows)
    previous_years = list(range(latest_year - 1, latest_year - count - 1, -1))
    latest_by_code = {row["metric_code"]: row for row in _latest_indicator_rows(rows)}
    latest_by_year: dict[tuple[str, int], dict] = {}
    for row in rows:
        key = row["metric_code"], int(row["fiscal_period"][:4])
        if key not in latest_by_year or row["fiscal_period"] > latest_by_year[key]["fiscal_period"]:
            latest_by_year[key] = row
    codes = {row["metric_code"] for row in rows}
    ordered = [code for code in MAIN_INDICATORS if code in codes]
    ordered += sorted(codes - set(ordered), key=lambda code: _indicator_name(code).casefold())
    table = []
    for code in ordered:
        item = {"Indicador": _indicator_name(code),
                "Atual": _indicator_value(code, latest_by_code[code]["value"])}
        for year in previous_years:
            point = latest_by_year.get((code, year))
            item[str(year)] = _indicator_value(code, point["value"]) if point else "—"
        table.append(item)
    st.caption("Atual = registro fiscal mais recente de cada indicador. Cada ano usa o último "
               "período fiscal disponível daquela métrica; — indica ano sem registro.")
    st.dataframe(table, hide_index=True, width="stretch", height=420, row_height=42,
                 column_config={"Indicador": st.column_config.TextColumn(width="large")})


def _fundamentals_base(rows: list[dict]) -> None:
    latest_period = max((row["fiscal_period"] for row in rows), default=None)
    base = f"Base fiscal {_date_br(latest_period)}" if latest_period else "Sem período fiscal"
    st.markdown(f'<div class="indicator-base-date">{escape(base)}</div>',
                      unsafe_allow_html=True)


def show_indicators(database: Path) -> None:
    with st.container(key="indicators-page"):
        _show_indicators_page(database)


def _show_indicators_page(database: Path) -> None:
    selected = _indicator_asset_header(database, "company_indicators")
    if selected is None:
        return
    company, rows = selected
    if company["asset_type"] != "equities":
        st.info("Fundamentos OBM estão disponíveis nesta tela somente para ações.")
        return
    primary_tab, history_tab, fair_value_tab = st.tabs(
        ("Principais", "Histórico completo", "Preço justo")
    )
    with primary_tab:
        _fundamentals_base(rows)
        with st.expander("Personalizar painel", expanded=False):
            toggle_col, filter_col = st.columns([1, 3], gap="medium", vertical_alignment="center")
            with toggle_col:
                include_missing = st.toggle(
                    "Mostrar ausentes", value=False,
                    key=f"fundamental_include_missing_{company['id']}",
                    help="Inclui na grade os indicadores sem valor informado pela OBM.",
                )
            visible_rows = rows if include_missing else [row for row in rows if row["value"] is not None]
            if visible_rows:
                with filter_col:
                    filtered_rows, _ = _filter_indicator_rows(visible_rows, company["id"])
                available_codes = {row["metric_code"] for row in visible_rows}
                selected_groups, selected_individuals = _indicator_group_controls(
                    filtered_rows, company["id"], available_codes,
                )
            else:
                filtered_rows, available_codes = [], set()
                selected_groups, selected_individuals = [], []
        if not rows:
            st.info("Sem fundamentos OBM coletados para esta ação.")
        elif not visible_rows:
            st.info("Não há indicadores com valor para este ativo. Ative **Mostrar ausentes** nas opções.")
        else:
            _show_indicator_groups(
                filtered_rows, available_codes,
                history_rows=visible_rows, currency=company["currency"],
                selected_groups=selected_groups, selected_individuals=selected_individuals,
            )
    with history_tab:
        if rows:
            include_missing_history = st.toggle(
                "Mostrar ausentes", value=False,
                key=f"fundamental_history_missing_{company['id']}",
                help="Inclui na tabela os indicadores sem valor informado pela OBM.",
            )
            history_rows = rows if include_missing_history else [
                row for row in rows if row["value"] is not None
            ]
            if history_rows:
                filtered_history, granularity = _filter_indicator_rows(
                    history_rows, company["id"], key_suffix="_history"
                )
                _indicator_history(filtered_history, company["id"], granularity)
            else:
                st.info("Não há indicadores com valor para este ativo.")
        else:
            st.info("Sem fundamentos OBM coletados para esta ação.")
    with fair_value_tab:
        _show_fair_value(database, company, rows)


def _filter_indicator_rows(rows: list[dict], company_id: int,
                           key_suffix: str = "") -> tuple[list[dict], str]:
    granularity = st.radio("Período fiscal", ("Todos", "Ano", "Mês"),
                           horizontal=True,
                           help="Ano e Mês abrem um seletor do período correspondente.",
                           key=f"fundamental_granularity_{company_id}{key_suffix}")
    if granularity != "Todos":
        length = 4 if granularity == "Ano" else 7
        periods = sorted({row["fiscal_period"][:length] for row in rows}, reverse=True)
        period = st.selectbox(
            "Ano fiscal" if granularity == "Ano" else "Mês fiscal", periods,
            format_func=(lambda item: item if granularity == "Ano" else f"{item[5:7]}/{item[:4]}"),
            key=f"fundamental_period_{company_id}{key_suffix}_{granularity}",
        )
        rows = [row for row in rows if row["fiscal_period"][:length] == period]
        if granularity == "Ano":
            show_all_periods = st.toggle("Mostrar todos os períodos do ano", value=False,
                                         key=f"fundamental_all_periods_{company_id}{key_suffix}")
            if show_all_periods:
                st.caption("O mesmo indicador pode aparecer em várias datas do ano. "
                           "Use a coluna Período fiscal para distinguir os registros.")
            else:
                rows = _latest_indicator_rows(rows)
                st.caption("Um registro por indicador: o período fiscal mais recente disponível "
                           "no ano. A data exata aparece na coluna Período fiscal.")
        else:
            st.caption("O filtro reúne todas as datas fiscais do mês selecionado.")
    return rows, granularity


def _indicator_code_sets(rows: list[dict], available_codes: set[str]) -> tuple[set[str], set[str]]:
    main_codes = available_codes & set(MAIN_INDICATORS)
    if "roe" not in available_codes and "roe_ltm" in available_codes:
        main_codes.add("roe_ltm")
    roe_rows = _latest_indicator_rows([
        row for row in rows if row["metric_code"] in {"roe", "roe_ltm"}
    ])
    roe_by_code = {row["metric_code"]: row for row in roe_rows}
    if ("roe" in roe_by_code and "roe_ltm" in roe_by_code
            and roe_by_code["roe"]["fiscal_period"] == roe_by_code["roe_ltm"]["fiscal_period"]
            and roe_by_code["roe"]["value"] is not None
            and roe_by_code["roe_ltm"]["value"] is not None
            and Decimal(roe_by_code["roe"]["value"])
            == Decimal(roe_by_code["roe_ltm"]["value"])):
        main_codes.discard("roe_ltm")
    additional_codes = available_codes - main_codes
    if "roe" in main_codes:
        additional_codes.discard("roe_ltm")
    return main_codes, additional_codes


def _indicator_group_controls(rows: list[dict], company_id: int,
                              available_codes: set[str]) -> tuple[list[str], list[str]]:
    _, additional_codes = _indicator_code_sets(rows, available_codes)
    group_options = [group for group in INDICATOR_GROUPS
                     if group_codes(group, additional_codes)]
    if group_codes(OTHER_GROUP, additional_codes):
        group_options.append(OTHER_GROUP)

    group_key = f"fundamental_groups_{company_id}"
    individual_key = f"fundamental_individuals_{company_id}"
    if group_key in st.session_state:
        st.session_state[group_key] = [group for group in st.session_state[group_key]
                                       if group in group_options]
    if individual_key in st.session_state:
        st.session_state[individual_key] = [code for code in st.session_state[individual_key]
                                            if code in additional_codes]

    if additional_codes:
        group_control, indicator_control = st.columns(2, gap="medium")
        selected_groups = group_control.multiselect(
            "Adicionar grupos", group_options, key=group_key, wrap=True,
            placeholder="Selecione grupos...",
        )
        selected_individuals = indicator_control.multiselect(
            "Adicionar indicadores individuais",
            sorted(additional_codes, key=lambda code: _indicator_name(code).casefold()),
            format_func=_indicator_name, key=individual_key, wrap=True,
            placeholder="Selecione indicadores...",
        )
    else:
        st.caption("Não há outros indicadores disponíveis para este ativo.")
        selected_groups, selected_individuals = [], []
    return selected_groups, selected_individuals


def _show_indicator_groups(rows: list[dict], available_codes: set[str],
                           history_rows: list[dict], currency: str,
                           selected_groups: list[str], selected_individuals: list[str]) -> None:
    main_codes, additional_codes = _indicator_code_sets(rows, available_codes)
    if not main_codes:
        st.info("Nenhum indicador principal no período selecionado.")
    for group, group_metrics in MAIN_INDICATOR_GROUPS.items():
        codes = main_codes & set(group_metrics)
        if codes:
            st.markdown(f'<div class="indicator-group-title">{escape(group)}</div>',
                        unsafe_allow_html=True)
            _indicator_cards(rows, codes, history_rows=history_rows, currency=currency, columns=3)
    displayed = set(main_codes)
    for group in selected_groups:
        codes = group_codes(group, additional_codes) - displayed
        if codes:
            st.markdown(f'<div class="indicator-group-title">{escape(group)}</div>',
                        unsafe_allow_html=True)
            _indicator_cards(rows, codes, history_rows=history_rows, currency=currency, columns=3)
            displayed.update(codes)
    individual_codes = set(selected_individuals) - displayed
    if individual_codes:
        _indicator_cards(rows, individual_codes, history_rows=history_rows, currency=currency, columns=3)


def _show_fair_value(database: Path, company: dict, fundamentals: list[dict]) -> None:
    prices = list_market_prices(database, company["ticker"], company["market"])
    currency = company["currency"]
    analysis = analyze_graham(prices, fundamentals, currency=currency)
    estimate = analysis.estimate
    latest = prices[-1] if prices else None
    quote = (f"{_currency_prefix(latest.currency)} {_money(latest.close)}" if latest else "Ausente")
    difference = estimate.difference_percent if estimate else None
    direction = ("positive" if difference is not None and difference > 0 else
                 "negative" if difference is not None and difference < 0 else "neutral")
    with st.container(border=True):
        st.subheader(f"{company['ticker']} · Fórmula de Graham")
        with st.container(key="graham-card-layout"):
            cards = st.columns(3, gap="medium")
            with cards[0]:
                detail = f"Pregão: {_date_br(latest.date)}" if latest else "Sem cotações armazenadas"
                _asset_card("Cotação mais recente", quote, detail)
            with cards[1]:
                fair = (f"{_currency_prefix(currency)} {_money(estimate.fair_price)}"
                        if estimate else "Ausente")
                _asset_card("Número de Graham", fair,
                            f"Período fiscal: {_date_br(analysis.fiscal_period)}"
                            if analysis.fiscal_period
                            else "Dados compatíveis indisponíveis")
            with cards[2]:
                _asset_card("Diferença para cotação", _percent(difference) or "Ausente",
                            "Comparação matemática, não previsão" if difference is not None
                            else "Sem cotação compatível para comparar" if estimate else "Sem cálculo",
                            trend=direction)
    if estimate:
        sources = {
            "published": "publicado pela OBM",
            "financials": "calculado com dados armazenados",
            "pl_ratio": "derivado do P/L",
            "p_vp": "derivado do P/VP",
        }
        st.caption(
            f"LPA de 12 meses: {_money(estimate.earnings_per_share, currency)} "
            f"({sources[estimate.earnings_source]}) · "
            f"VPA no fechamento fiscal: {_money(estimate.book_value_per_share, currency)} "
            f"({sources[estimate.book_value_source]})."
        )
        if estimate.reference_price_date is not None:
            st.caption(f"Cotação usada nos múltiplos: {_money(estimate.reference_price, currency)} "
                       f"em {_date_br(estimate.reference_price_date)} · "
                       f"Referência OBM: {_date_br(estimate.reference_date)}.")
    else:
        reasons = {
            "no_fundamentals": "Ainda não há fundamentos para calcular o número de Graham.",
            "nonpositive_earnings": "Graham indisponível. A base de 12 meses tem lucro zero ou prejuízo.",
            "nonpositive_book_value": "Graham indisponível. O valor patrimonial é zero ou negativo.",
            "missing_earnings": "LPA de 12 meses indisponível. O cálculo exige lucro de 12 meses "
                                "e média ponderada de ações, ou um P/L válido.",
            "missing_book_value": "VPA indisponível. O cálculo exige patrimônio líquido e "
                                  "ações em circulação no fechamento fiscal, ou um P/VP válido.",
            "missing_reference_price": "Falta uma cotação bruta compatível até sete dias antes "
                                       "da referência dos múltiplos.",
            "missing_currency": "Falta a moeda para apresentar a estimativa.",
        }
        st.info(reasons[analysis.reason])
    st.caption("A fórmula usa somente dois indicadores e não determina o valor real de uma empresa "
               "nem recomenda compra ou venda.")


def show_watchlist(database: Path) -> None:
    _intro("ACOMPANHAMENTO", "Watchlist", "Organize os ativos que você já coletou.")
    companies = list_companies(database)
    if companies:
        by_id = {company["id"]: company for company in companies}
        with st.container(border=True), st.form("watchlist_form", border=False):
            company_id = st.selectbox("Ativo", list(by_id),
                                      format_func=lambda identifier: (
                                          f"{by_id[identifier]['ticker']} · {by_id[identifier]['name']}"))
            note = st.text_area("Nota pessoal", max_chars=500)
            submitted = st.form_submit_button("Salvar na watchlist", type="primary")
        if submitted:
            try:
                add_to_watchlist(database, company_id, note)
                st.success("Watchlist atualizada.")
            except (ValueError, sqlite3.Error) as error:
                st.error(str(error))
    watched = list_watchlist(database)
    if not watched:
        st.info("Nenhum ativo acompanhado ainda.")
    for item in watched:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            left.markdown(f"**{item['ticker']}/{item['market']} · {item['name']}**")
            left.caption(item["note"] or "Sem nota")
            if right.button("Remover", key=f"remove_{item['company_id']}"):
                remove_from_watchlist(database, item["company_id"])
                st.rerun()


def show_logs(database: Path) -> None:
    _intro("PROVENIÊNCIA", "Atualizações e logs", "Confira o resultado e a origem das coletas pela OBM.")
    logs = import_logs(database)
    if logs:
        st.dataframe(logs, hide_index=True, width="stretch", row_height=44)
    else:
        st.info("Ainda não há coletas registradas.")


def main() -> None:
    st.set_page_config(page_title="Análise de ativos B3", page_icon="▦", layout="wide")
    st.markdown(f"<style>{(ROOT / 'interface/styles.css').read_text(encoding='utf-8')}</style>",
                unsafe_allow_html=True)
    st.sidebar.markdown("## Análise B3")
    st.sidebar.caption("Cotações e fundamentos · Fonte OBM")
    st.sidebar.divider()
    database = DEFAULT_DATABASE
    if not database.is_file():
        _intro("INÍCIO", "Prepare seu banco local", "Os dados da API serão guardados no SQLite antes da análise.")
        if collector_available():
            if st.button("Criar banco SQLite", type="primary"):
                try:
                    initialize_database(database)
                    st.rerun()
                except CollectorError as error:
                    st.error(str(error))
        else:
            st.info("Prepare o coletor na raiz do projeto: mise exec -- gradle -p java-collector installDist")
        return
    if not _schema_ready(database):
        st.warning("Banco incompatível. Crie um banco novo com init-db <banco.db> no coletor Java.")
        return
    pages = {"Visão geral": show_overview, "Ativos": show_companies}
    if st.session_state.get("selected_asset"):
        pages[ASSET_DETAIL_PAGE] = show_asset_detail
    pages.update({"Indicadores": show_indicators, "Watchlist": show_watchlist,
                  "Atualizações e logs": show_logs})
    selected_page = st.sidebar.radio("Seção", list(pages), key="section")
    st.sidebar.divider()
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    try:
        pages[selected_page](database)
    except (OSError, sqlite3.Error, ValueError) as error:
        st.error(f"Não foi possível consultar o banco: {error}")


if __name__ == "__main__":
    main()
