import sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st

from analyzer.analytics.history import missing_years, select_history, years_before
from analyzer.analytics.fair_value import analyze_graham
from analyzer.analytics.fundamentals import list_fundamentals
from analyzer.analytics.price_statistics import (
    percentage_change,
    summarize_prices,
    twelve_month_change,
)
from analyzer.database.dashboard import (
    import_logs,
    list_companies,
    overview,
)
from analyzer.database.reader import list_market_prices
from analyzer.database.watchlist_repository import (
    add_to_watchlist,
    list_watchlist,
    remove_from_watchlist,
)
from indicator_format import (
    _money,
    _percent,
    _fundamental_value,
    _currency_prefix,
    _compact_indicator_value,
)
from ui import (
    ASSET_TYPES,
    asset_identity,
    brand,
    context_bar,
    count_card,
    empty_state,
    page_header,
    message_text,
)
from indicator_history import show_indicator_history
from chart_specs import annual_comparison_spec, price_history_spec
from collector_bridge import (
    CollectorError,
    api_key_available,
    collect_fundamentals,
    collector_available,
    initialize_database,
    search_assets,
)
from collection_flow import CollectionResult, collect_asset, retry_fundamentals
from indicator_catalog import (
    MAIN_CARD_LABELS,
    MAIN_INDICATORS,
    MAIN_INDICATOR_GROUPS,
    PERCENT_INDICATORS,
    indicator_name as _indicator_name,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / "data" / "obm.db"


def _open_asset(asset: dict) -> None:
    st.session_state["selected_asset"] = asset
    st.session_state["section"] = "Ativos"
    st.session_state["asset_view"] = "Cotações"


def _show_asset_list() -> None:
    st.session_state["section"] = "Ativos"
    st.session_state.pop("collected_asset_choice", None)
    st.session_state.pop("selected_asset", None)


def _open_collected_asset() -> None:
    ticker = st.session_state["collected_asset_choice"]
    if ticker is not None:
        _open_asset({"ticker": ticker})


def _switch_asset(key: str) -> None:
    ticker = st.session_state[key]
    if ticker is not None:
        st.session_state["selected_asset"] = {"ticker": ticker}


def _keep_asset_control_state() -> None:
    """Mantém filtros de cada ativo quando seus controles saem da tela."""
    prefixes = (
        "window_", "history_end_", "price_basis_", "fundamental_history_missing_",
        "history_view_", "history_format_", "history_dates_", "history_period_",
        "indicator_history_years_", "indicator_tab_", "collect_start_", "collect_end_",
    )
    for key in list(st.session_state):
        if key.startswith(prefixes):
            st.session_state[key] = st.session_state[key]


def _month_year_br(period: str) -> str:
    months = (
        "jan",
        "fev",
        "mar",
        "abr",
        "mai",
        "jun",
        "jul",
        "ago",
        "set",
        "out",
        "nov",
        "dez",
    )
    parsed = date.fromisoformat(period)
    return f"{months[parsed.month - 1]}/{parsed.year}"


def _indicator_change(
    rows: list[dict], current: dict, currency: str
) -> tuple[str, str] | None:
    code = current["metric_code"]
    if current["value"] is None:
        return None
    previous = max(
        (
            row
            for row in rows
            if row["metric_code"] == code
            and row["fiscal_period"] < current["fiscal_period"]
            and row["value"] is not None
        ),
        key=lambda row: row["fiscal_period"],
        default=None,
    )
    if previous is None:
        return None
    difference = Decimal(current["value"]) - Decimal(previous["value"])
    if difference == 0:
        arrow, trend, sign = "→", "neutral", ""
    else:
        arrow = "▲" if difference > 0 else "▼"
        higher_is_positive = {
            "revenue_ltm",
            "net_income_ltm",
            "net_margin",
            "roe",
            "roe_ltm",
        }
        trend = (
            ("positive" if difference > 0 else "negative")
            if code in higher_is_positive
            else "neutral"
        )
        sign = "+" if difference > 0 else "−"
    magnitude = abs(difference)
    if code in PERCENT_INDICATORS:
        amount = f"{_fundamental_value(str(magnitude * 100))} p.p."
    elif code in {
        "revenue_ltm",
        "net_income_ltm",
        "ebitda_ltm",
        "gross_debt",
        "net_debt",
        "market_cap",
    }:
        compact, _ = _compact_indicator_value(code, str(magnitude), currency)
        amount = compact
    elif code == "pl_ratio":
        amount = f"{_fundamental_value(str(magnitude))}x"
    elif code == "current_ratio":
        amount = f"{Decimal(magnitude):.2f}".replace(".", ",")
    else:
        previous_value = abs(Decimal(previous["value"]))
        relative_change = (
            (magnitude / previous_value * 100) if previous_value else magnitude
        )
        amount = f"{_fundamental_value(str(relative_change))}%"
    return (
        f"{arrow} {sign}{amount} · vs. {_month_year_br(previous['fiscal_period'])}",
        trend,
    )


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


def _fundamental_refresh_controls(database: Path, company: dict, rows: list[dict]) -> None:
    button_col, status_col = st.columns(
        [1, 2.1], gap="small", vertical_alignment="center"
    )
    updated_label, freshness = _collected_status(rows)
    with button_col.container(key="indicator-refresh-action"):
        if st.button(
            "Atualizar",
            icon=":material/refresh:",
            disabled=not (collector_available() and api_key_available()),
            key=f"refresh_fundamentals_{company['id']}",
        ):
            try:
                with st.spinner("Atualizando fundamentos..."):
                    result = collect_fundamentals(database, company["ticker"])
                st.session_state.pop(f"collection_result_{company['ticker']}", None)
                st.session_state["notice"] = result
                st.rerun()
            except CollectorError as error:
                st.error(message_text(error))
    status_col.markdown(
        f'<div class="indicator-update-status indicator-update-status--{freshness}">'
        f"{escape(updated_label)}</div>",
        unsafe_allow_html=True,
    )


def _schema_ready(database: Path) -> bool:
    try:
        with sqlite3.connect(
            f"{database.resolve().as_uri()}?mode=ro", uri=True
        ) as connection:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(companies)")
            }
            application_id = connection.execute("PRAGMA application_id").fetchone()[0]
            return (
                application_id == 1329741105
                and tables
                == {
                    "companies",
                    "data_sources",
                    "market_prices",
                    "obm_fundamentals",
                    "import_logs",
                    "watchlist",
                }
                and {"asset_type", "source_id"} <= columns
            )
    except sqlite3.Error:
        return False


def _collector_hint() -> bool:
    if not collector_available():
        st.info("Pesquisa e atualização indisponíveis: coletor não configurado.")
        return False
    if not api_key_available():
        st.info("Pesquisa e atualização indisponíveis: credencial de acesso não configurada.")
        return False
    return True


@st.cache_data(ttl=300, show_spinner=False)
def _cached_search(query: str, page: int) -> dict:
    return search_assets(query, page)


def _search_panel() -> None:
    with st.container(border=True, key="panel-search"):
        with st.form("asset_search", border=False):
            entry, action = st.columns(
                [5, 1.2], gap="small", vertical_alignment="bottom"
            )
            query = entry.text_input(
                "Nome ou ticker", placeholder="Busque pelo nome ou ticker do ativo", max_chars=200
            )
            submitted = action.form_submit_button(
                "Pesquisar", type="primary", width="stretch"
            )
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


def _search_result_row(database: Path, asset: dict, company: dict | None,
                       page: int, index: int) -> None:
    prices = list_market_prices(database, asset["ticker"], company["market"]) if company else []
    latest = prices[-1] if prices else None
    change = twelve_month_change(prices)
    with st.container(key=f"search-row-{page}-{index}"):
        identity, quote, variation, action = st.columns(
            [5, 1.4, 1.7, 1], gap="small", vertical_alignment="center"
        )
        identity.markdown(
            '<div class="search-asset">'
            f'<span class="search-avatar" aria-hidden="true">{escape(asset["ticker"][:2])}</span>'
            '<div class="search-asset__text">'
            f'<strong>{escape(asset["ticker"])}</strong>'
            f'<span>{escape(asset["name"])}</span></div></div>',
            unsafe_allow_html=True,
        )
        quote_value = f"{_currency_prefix(latest.currency)} {_money(latest.close)}" if latest else "—"
        quote_date = latest.date.strftime("%d/%m/%Y") if latest else "Sem cotação local"
        quote.markdown(
            '<div class="search-quote"><span class="search-mobile-label">Cotação</span>'
            f'<strong>{escape(quote_value)}</strong><small>{quote_date}</small></div>',
            unsafe_allow_html=True,
        )
        trend, arrow = "neutral", ""
        hint = "Histórico insuficiente para calcular a variação de 12 meses"
        if change is not None:
            trend = "positive" if change.percentage > 0 else "negative" if change.percentage < 0 else "neutral"
            arrow = "↗" if change.percentage > 0 else "↘" if change.percentage < 0 else "→"
            basis = "ajustada" if change.basis == "adjusted" else "bruta"
            hint = (f"Base {basis} · {change.start_date:%d/%m/%Y} a {change.end_date:%d/%m/%Y}")
        variation.markdown(
            '<div class="search-variation"><span class="search-mobile-label">Variação · 12M</span>'
            f'<span class="search-change search-change--{trend}" title="{escape(hint)}">'
            f'{_percent(change.percentage) if change is not None else "—"}'
            f'<span aria-hidden="true">{arrow}</span></span></div>',
            unsafe_allow_html=True,
        )
        action.button(
            "Ver ativo", key=f"open_search_{page}_{index}", width="stretch",
            help=f"Ver {asset['ticker']}", on_click=_open_asset, args=(asset,),
        )


def _search_results(database: Path, companies: list[dict]) -> None:
    active_query = st.session_state.get("search_query")
    if not active_query:
        return
    with st.container(key="search-results"):
        if not _collector_hint():
            return
        page = st.session_state.get("search_page", 1)
        if st.session_state.pop("search_pending", False):
            try:
                with st.spinner("Pesquisando ativos..."):
                    st.session_state["search_payload"] = _cached_search(
                        active_query, page
                    )
            except CollectorError as error:
                st.error(message_text(error))
                return
        result = st.session_state.get("search_payload")
        if result is None:
            return
        assets = sorted(
            (asset for asset in result["results"] if asset["type"] in ASSET_TYPES),
            key=lambda item: item["ticker"].casefold() != active_query.casefold(),
        )
        st.markdown(
            '<div class="search-results-heading">'
            f'<h2>Resultados para <strong>“{escape(active_query)}”</strong></h2>'
            f'<span>{result["total"]} resultado(s) · {len(assets)} nesta página</span></div>',
            unsafe_allow_html=True,
        )
        if assets:
            by_ticker = {company["ticker"]: company for company in companies}
            groups = {}
            for index, asset in enumerate(assets):
                groups.setdefault(asset["type"], []).append((index, asset))
            group_names = {"equities": "Ações", "fiis": "FIIs", "etfs": "ETFs", "bdrs": "BDRs"}
            for asset_type, members in groups.items():
                with st.container(border=True, key=f"search-group-{asset_type}"):
                    st.markdown(
                        '<div class="search-group-heading">'
                        '<h3><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                        'stroke-width="1.6" aria-hidden="true"><path d="M4 20v-5m5 5v-8m5 8V9m5 11V4'
                        'M3 11l6-5 5 2 6-6"/></svg>'
                        f'{group_names[asset_type]} <span class="search-group-count">{len(members)}</span></h3>'
                        '<span>Cotação</span><span>Variação · 12M</span><span></span></div>',
                        unsafe_allow_html=True,
                    )
                    for index, asset in members:
                        _search_result_row(database, asset, by_ticker.get(asset["ticker"]), page, index)
            st.caption(
                "Cotações armazenadas no banco local. A variação considera os últimos 12 meses disponíveis. "
                "— indica dados ausentes ou histórico insuficiente."
            )
        else:
            empty_state("Nenhum resultado", "Tente outro nome ou ticker de um ativo B3.")
        with st.container(key="search-pagination"):
            previous, position, following = st.columns(
                [1, 3, 1], vertical_alignment="center"
            )
            position.markdown(
                f'<div class="pagination-position">Página {page}</div>',
                unsafe_allow_html=True,
            )
            if previous.button("Anterior", disabled=page <= 1):
                st.session_state["search_page"] = page - 1
                st.session_state["search_pending"] = True
                st.session_state.pop("search_payload", None)
                st.rerun()
            if following.button(
                "Próxima", disabled=page * result["page_size"] >= result["total"]
            ):
                st.session_state["search_page"] = page + 1
                st.session_state["search_pending"] = True
                st.session_state.pop("search_payload", None)
                st.rerun()


def _run_asset_collection(database: Path, ticker: str, asset_type: str,
                          start: date, end: date, previous: CollectionResult | None = None) -> None:
    steps = 2 if asset_type == "equities" else 1
    with st.status("Coletando dados...", expanded=True) as status:
        def progress(stage: str, state: str) -> None:
            number, label = (1, "Cotações") if stage == "prices" else (2, "Fundamentos")
            if state == "running":
                status.update(label=f"Etapa {number} de {steps} · {label}")
                st.write(f"{number}. Coletando {label.lower()}...")
            elif state == "complete":
                st.write(f"✓ {label} concluídos" if stage == "fundamentals" else "✓ Cotações concluídas")

        result = (
            retry_fundamentals(database, previous, progress=progress)
            if previous is not None
            else collect_asset(database, ticker, asset_type, start, end, progress=progress)
        )
        if result.complete:
            message = "Coleta concluída: cotações e fundamentos atualizados." if steps == 2 else "Coleta concluída: cotações atualizadas."
            level = "success"
            status.update(label="Coleta concluída", state="complete", expanded=False)
        elif result.failed_stage == "fundamentals":
            message = "Cotações salvas. A coleta de fundamentos não foi concluída."
            level = "warning"
            status.update(label="Coleta parcialmente concluída", state="error")
        else:
            message = "A coleta de cotações não foi concluída."
            level = "error"
            status.update(label="Coleta não concluída", state="error")
    st.session_state[f"collection_result_{ticker}"] = result
    st.session_state["notice"] = {"level": level, "message": message}
    st.rerun()


def _collect_panel(database: Path, ticker: str, asset_type: str) -> None:
    with st.container(border=True, key=f"panel-collect-{ticker}"):
        st.subheader("Coletar dados")
        if not _collector_hint():
            return
        with st.form(f"collect_{ticker}", border=False):
            start_key, end_key = f"collect_start_{ticker}", f"collect_end_{ticker}"
            st.session_state.setdefault(start_key, years_before(date.today(), 10))
            st.session_state.setdefault(end_key, date.today())
            first, last = st.columns(2)
            start = first.date_input(
                "Data inicial",
                value=None,
                format="DD/MM/YYYY",
                key=start_key,
            )
            end = last.date_input(
                "Data final",
                value=None,
                format="DD/MM/YYYY",
                key=end_key,
            )
            submitted = st.form_submit_button("Coletar dados", type="primary")
        if submitted:
            if start is None or end is None:
                st.error("Informe as datas inicial e final.")
            elif start > end:
                st.error("A data inicial deve ser anterior à data final.")
            else:
                try:
                    _run_asset_collection(database, ticker, asset_type, start, end)
                except CollectorError as error:
                    st.error(message_text(error))
        previous = st.session_state.get(f"collection_result_{ticker}")
        if previous is not None and not previous.complete:
            st.error(message_text(previous.error))
            if previous.failed_stage == "fundamentals" and st.button(
                "Tentar fundamentos novamente", key=f"retry_fundamentals_{ticker}"
            ):
                _run_asset_collection(database, ticker, asset_type, start, end, previous)


def show_overview(database: Path) -> None:
    page_header("Visão geral")
    summary = overview(database)
    with st.container(key="overview-counts"):
        columns = st.columns(3, gap="medium")
        for column, label, value in zip(
            columns,
            ("Ativos", "Pregões com cotação", "Fundamentos"),
            (summary["companies"], summary["prices"], summary["fundamentals"]),
        ):
            with column:
                count_card(label, value)
    left, right = st.columns([1.55, 1], gap="medium")
    with left, st.container(border=True, key="panel-overview-watchlist"):
        st.subheader("Ativos acompanhados", anchor=False)
        watched = list_watchlist(database)
        if watched:
            for item in watched:
                with st.container(
                    border=True, key=f"record-overview-{item['company_id']}"
                ):
                    info, action = st.columns([3, 1], vertical_alignment="center")
                    info.markdown(f"**{escape(item['ticker'])}**")
                    info.caption(item["name"])
                    info.write(item["note"] or "Sem nota pessoal")
                    action.button(
                        "Abrir ativo",
                        key=f"overview_{item['company_id']}",
                        on_click=_open_asset,
                        args=({"ticker": item["ticker"]},),
                    )
        else:
            empty_state("Sua watchlist está vazia")
    with right, st.container(border=True, key="panel-overview-last"):
        st.subheader("Última coleta", anchor=False)
        last = summary["last_import"]
        if last:
            label, icon = _log_status(last["status"])
            message = f"{icon} {label} · {_timestamp_br(last['finished_at'])}"
            if last["status"] == "SUCCESS":
                st.success(message)
            elif last["error_message"]:
                st.error(message)
                st.write(message_text(last["error_message"]))
            else:
                st.info(message)
        else:
            empty_state("Nenhuma coleta registrada")
        st.button(
            "Ver atualizações e logs",
            on_click=_navigate,
            args=("Atualizações e logs",),
            width="stretch",
        )


def _history_window(prices: list, ticker: str) -> tuple[list, date, date]:
    last_quote = prices[-1].date
    option = st.session_state.get(f"window_{ticker}", "5 anos")
    end = st.session_state.get(f"history_end_{ticker}", last_quote)
    years = 10 if option == "10 anos" else 5
    start = years_before(end, years)
    selected = select_history(prices, years, end=end)
    return selected, start, end


def _date_br(day: date | str) -> str:
    return (
        date.fromisoformat(day).strftime("%d/%m/%Y")
        if isinstance(day, str)
        else day.strftime("%d/%m/%Y")
    )


def _latest_fundamental(rows: list[dict], code: str) -> dict | None:
    return max(
        (row for row in rows if row["metric_code"] == code),
        key=lambda row: row["fiscal_period"],
        default=None,
    )


def _fundamental_card(
    rows: list[dict], code: str, as_percent: bool = False
) -> tuple[str, str]:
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


def _ebitda_card(rows: list[dict], currency: str) -> tuple[str, str, str]:
    row = _latest_fundamental(rows, "ebitda_ltm")
    if row is None:
        return "Ausente", "Sem contas de 12 meses compatíveis para calcular o EBITDA", "neutral"
    period = f"Período fiscal: {_date_br(row['fiscal_period'])}"
    if row["value"] is None:
        reasons = {
            "missing_depreciation_amortization": "Depreciação e amortização de 12 meses indisponíveis",
            "negative_depreciation_amortization": "Sinal de depreciação/amortização incompatível com o cálculo",
            "missing_operating_income": "EBIT ou contas para reconstruí-lo indisponíveis em base de 12 meses",
        }
        reason = reasons.get(row.get("calculation_reason"), "Contas de 12 meses insuficientes para calcular o EBITDA")
        return "Ausente", f"{period} · {reason}", "neutral"
    value, full = _compact_indicator_value("ebitda_ltm", row["value"], currency)
    origin = (
        "Calculado a partir das contas dos últimos 12 meses"
        if row.get("value_origin") == "calculated"
        else "Valor publicado"
    )
    trend = "negative" if Decimal(row["value"]) < 0 else "neutral"
    return value, f"{full} · {period} · {origin}", trend


def _asset_card(
    label: str,
    value: str,
    detail: str,
    *,
    trend: str = "neutral",
    change: str | None = None,
    change_trend: str = "neutral",
    detail_in_tooltip: bool = False,
) -> None:
    hint = escape(detail)
    attributes = (
        f' title="{hint}" aria-description="{hint}"' if detail_in_tooltip else ""
    )
    footer = (
        "" if detail_in_tooltip else f'<div class="asset-card__detail">{hint}</div>'
    )
    change_html = (
        (
            f'<span class="asset-card__change asset-card__change--{change_trend}">'
            f"{escape(change)}</span>"
        )
        if change
        else ""
    )
    st.markdown(
        f'<div class="asset-card asset-card--{trend}" role="group" aria-label="{escape(label)}"{attributes}>'
        f'<div class="asset-card__label">{escape(label)}</div>'
        f'<div class="asset-card__value">{escape(value)}</div>'
        f"{change_html}{footer}</div>",
        unsafe_allow_html=True,
    )


def _show_asset_cards(database: Path, company: dict, prices: list) -> None:
    latest = prices[-1] if prices else None
    previous = (
        prices[-2]
        if len(prices) > 1
        and (latest.date - prices[-2].date).days <= 7
        and prices[-2].currency == latest.currency
        else None
    )
    day_change = percentage_change(previous.close, latest.close) if previous else None
    year_change = twelve_month_change(prices)
    fundamentals = (
        list_fundamentals(database, company["id"])
        if company["asset_type"] == "equities"
        else []
    )
    quote = "Ausente"
    if latest is not None:
        quote = (
            f"R$ {_money(latest.close)}"
            if latest.currency == "BRL"
            else _money(latest.close, latest.currency)
        )
    day_trend = (
        "positive"
        if day_change is not None and day_change > 0
        else ("negative" if day_change is not None and day_change < 0 else "neutral")
    )
    year_trend = (
        "positive"
        if year_change and year_change.percentage > 0
        else ("negative" if year_change and year_change.percentage < 0 else "neutral")
    )
    year_detail = (
        (
            f"Base {'ajustada' if year_change.basis == 'adjusted' else 'bruta'} · "
            f"desde {_date_br(year_change.start_date)}"
        )
        if year_change
        else "Histórico de 12 meses indisponível"
    )
    quote_detail = f"Último pregão: {_date_br(latest.date)}" if latest else "Sem cotações coletadas"
    day_label = None
    if day_change is not None:
        arrow = "↑" if day_change > 0 else "↓" if day_change < 0 else "→"
        percent = _percent(day_change) if day_change != 0 else "0,00%"
        day_label = f"{arrow} {percent} no dia"
    elif latest is not None:
        quote_detail += " · Sem pregão anterior recente"
    pl, pl_period = _fundamental_card(fundamentals, "pl_ratio")
    pvp, pvp_period = _fundamental_card(fundamentals, "p_vp")
    dy, dy_period = _fundamental_card(fundamentals, "dy_12m", as_percent=True)
    cards = (
        ("Cotação", quote, quote_detail, "neutral", day_label, day_trend),
        (
            "Variação (12M)",
            _percent(year_change.percentage) if year_change else "Ausente",
            year_detail,
            year_trend,
            None,
            "neutral",
        ),
        (
            "P/L",
            pl,
            pl_period,
            "negative" if pl.startswith("-") else "neutral",
            None,
            "neutral",
        ),
        (
            "P/VP",
            pvp,
            pvp_period,
            "negative" if pvp.startswith("-") else "neutral",
            None,
            "neutral",
        ),
        (
            "DY (12M)",
            dy,
            dy_period,
            "negative" if dy.startswith("-") else "neutral",
            None,
            "neutral",
        ),
    )
    if company["asset_type"] == "equities":
        ebitda, ebitda_detail, ebitda_trend = _ebitda_card(fundamentals, company["currency"])
        cards += (("EBITDA (12M)", ebitda, ebitda_detail, ebitda_trend, None, "neutral"),)
    with st.container(key="asset-summary-cards"):
        for label, value, detail, trend, change, change_trend in cards:
            _asset_card(
                label,
                value,
                detail,
                trend=trend,
                change=change,
                change_trend=change_trend,
                detail_in_tooltip=True,
            )


def _show_history(database: Path, company: dict) -> None:
    ticker = company["ticker"]
    prices = list_market_prices(database, ticker, company["market"])
    if not prices:
        if company["asset_type"] == "equities":
            with st.expander("Resumo do ativo", expanded=True, key=f"summary_section_{ticker}"):
                _show_asset_cards(database, company, prices)
        st.info(
            "Sem cotações para este ativo."
        )
        with st.expander(
            "Coletar dados deste ativo", expanded=True, key=f"collect_section_{ticker}"
        ):
            _collect_panel(database, ticker, company["asset_type"])
        return
    selected, start, end = _history_window(prices, ticker)
    with st.expander("Resumo do ativo", expanded=True, key=f"summary_section_{ticker}"):
        _show_asset_cards(database, company, prices)
        if not selected:
            st.info("Não há pregões nessa janela.")
        else:
            if (selected[0].date - start).days > 30:
                st.info(
                    f"Cobertura parcial: a janela começa em {start}, mas o primeiro pregão "
                    f"armazenado é {selected[0].date}."
                )
            absent = missing_years(selected, start, end)
            if absent:
                st.warning("Anos sem cotação na janela: " + ", ".join(map(str, absent)))

    with st.expander("Evolução do preço", expanded=True, key=f"price_section_{ticker}"):
        period_control, end_control, basis_control = st.columns(
            [1, 1.1, 1.3], gap="medium", vertical_alignment="bottom"
        )
        period_control.segmented_control(
            "Período do gráfico",
            ("5 anos", "10 anos"),
            default="5 anos",
            required=True,
            key=f"window_{ticker}",
        )
        end_control.date_input(
            "Fim da janela",
            value=prices[-1].date,
            max_value=prices[-1].date,
            format="DD/MM/YYYY",
            key=f"history_end_{ticker}",
        )
        if not selected:
            st.info("Não há cotações no período escolhido.")
        else:
            adjusted_available = any(
                price.adjusted_close is not None for price in selected
            )
            choices = ("Ajustado", "Bruto") if adjusted_available else ("Bruto",)
            basis = basis_control.segmented_control(
                "Base da série",
                choices,
                default=choices[0],
                required=True,
                key=f"price_basis_{ticker}_{'adjusted' if adjusted_available else 'raw'}",
            )
            adjusted = basis == "Ajustado"
            if adjusted and any(price.adjusted_close is None for price in selected):
                st.caption(
                    "Pregões sem fechamento ajustado aparecem como lacunas na série."
                )
            st.echarts_chart(
                price_history_spec(selected, adjusted),
                height=500,
                theme=None,
                renderer="svg",
                key=f"price_chart_{ticker}",
                alt=f"Fechamento {basis.lower()} de {ticker} entre {selected[0].date} e {selected[-1].date}",
            )
    if not selected:
        with st.expander(
            "Coletar dados deste ativo", expanded=True, key=f"collect_section_{ticker}"
        ):
            _collect_panel(database, ticker, company["asset_type"])
        return
    annual = summarize_prices(selected, "year")
    with st.expander("Comparação anual", expanded=True, key=f"annual_section_{ticker}"):
        st.caption(
            "Média e maiores valores usam preços brutos nominais. "
            "Anos de início e fim podem estar incompletos. A maior máxima fica ausente "
            "se algum pregão do ano não tiver esse dado."
        )
        st.echarts_chart(
            annual_comparison_spec(annual),
            height=420,
            theme=None,
            renderer="svg",
            key=f"annual_chart_{ticker}",
            alt=f"Comparação anual de média, maior fechamento e máxima diária de {ticker}",
        )
        st.dataframe(
            [
                {
                    "Ano": row.period_start.year,
                    "Média dos fechamentos": _money(row.average_close, row.currency),
                    "Maior fechamento": _money(row.maximum_close, row.currency),
                    "Maior máxima diária": _money(row.maximum_high, row.currency),
                }
                for row in annual
            ],
            hide_index=True,
            width="stretch",
            row_height=44,
        )
    collection = st.session_state.get(f"collection_result_{ticker}")
    with st.expander(
        "Atualizar dados deste ativo", key=f"collect_section_{ticker}",
        expanded=collection is not None and not collection.complete,
    ):
        _collect_panel(database, ticker, company["asset_type"])


def show_companies(database: Path) -> None:
    if st.session_state.get("selected_asset"):
        show_asset_detail(database)
        return
    companies = list_companies(database)
    with st.container(key="asset-search-page"):
        page_header("Encontre seu próximo ativo", "Pesquise por nome ou ticker e explore os resultados em um só lugar.")
        _search_panel()
        _search_results(database, companies)
        with st.expander("Ativos já coletados", expanded=not st.session_state.get("search_query")):
            by_ticker = {company["ticker"]: company for company in companies}
            if companies:
                st.selectbox(
                    "Escolha um ativo",
                    list(by_ticker),
                    index=None,
                    format_func=lambda ticker: f"{ticker} · {by_ticker[ticker]['name']}",
                    placeholder="Selecionar ativo",
                    label_visibility="collapsed",
                    key="collected_asset_choice",
                    on_change=_open_collected_asset,
                )
            else:
                empty_state("Nenhum ativo coletado")


def show_asset_detail(database: Path) -> None:
    selected = st.session_state["selected_asset"]
    ticker = selected["ticker"]
    companies = list_companies(database)
    by_ticker = {company["ticker"]: company for company in companies}
    company = by_ticker.get(ticker)
    view = st.session_state.setdefault("asset_view", "Cotações")
    if not company or company["asset_type"] != "equities":
        view = "Cotações"
        st.session_state["asset_view"] = view
    fundamentals = (
        list_fundamentals(database, company["id"])
        if company and view == "Indicadores"
        else None
    )
    st.button("← Pesquisar outro ativo", on_click=_show_asset_list)
    heading, switcher = st.columns([2.3, 1.4], gap="medium", vertical_alignment="top")
    with heading:
        asset_identity(company or selected)
    with switcher, st.container(key="asset-header-controls"):
        if companies:
            options = list(by_ticker)
            key = f"switch_asset_{ticker}"
            st.selectbox(
                "Trocar de ativo",
                options,
                index=options.index(ticker) if ticker in by_ticker else None,
                format_func=lambda item: f"{item} · {by_ticker[item]['name']}",
                key=key,
                on_change=_switch_asset,
                args=(key,),
                placeholder="Selecione outro ativo",
                label_visibility="collapsed",
            )
        if fundamentals is not None:
            _fundamental_refresh_controls(database, company, fundamentals)
    if company:
        if company["asset_type"] == "equities":
            st.segmented_control(
                "Análise do ativo", ("Cotações", "Indicadores"),
                required=True, key="asset_view", label_visibility="collapsed",
            )
        if view == "Indicadores":
            _show_asset_indicators(database, company, fundamentals)
        else:
            _show_history(database, company)
    else:
        empty_state("Este ativo ainda não foi coletado")
        _collect_panel(database, ticker, selected.get("type", ""))


def _latest_indicator_rows(rows: list[dict]) -> list[dict]:
    """Seleciona a data fiscal mais recente de cada métrica no intervalo filtrado."""
    latest_period = {}
    for row in rows:
        code = row["metric_code"]
        latest_period[code] = max(
            latest_period.get(code, row["fiscal_period"]), row["fiscal_period"]
        )
    return [
        row for row in rows if row["fiscal_period"] == latest_period[row["metric_code"]]
    ]


def _indicator_cards(rows: list[dict], codes: set[str], currency: str) -> None:
    selected = _latest_indicator_rows(
        [row for row in rows if row["metric_code"] in codes]
    )
    catalog_order = list(MAIN_INDICATORS)
    order = {code: position for position, code in enumerate(catalog_order)}
    selected.sort(
        key=lambda row: (
            order.get(row["metric_code"], len(order)),
            _indicator_name(row["metric_code"]).casefold(),
        )
    )
    cards = []
    for row in selected:
        code = row["metric_code"]
        label = MAIN_CARD_LABELS.get(code, _indicator_name(code))
        value, full_value = _compact_indicator_value(
            code, row["value"], currency, digits=2
        )
        change = _indicator_change(rows, row, currency)
        if change:
            change_text, direction = change
            change_html = (
                f'<div class="indicator-card__change indicator-card__change--{direction}">'
                f"{escape(change_text)}</div>"
            )
        else:
            change_html = (
                '<div class="indicator-card__change" aria-hidden="true"></div>'
            )
        cards.append(
            f'<div class="indicator-card" role="group" aria-label="{escape(label)}: {escape(full_value)}">'
            f'<div class="indicator-card__label">{escape(label)}</div>'
            f'<div class="indicator-card__body">'
            f'<div class="indicator-card__value" title="{escape(full_value)}">{escape(value)}</div>'
            f"{change_html}</div>"
            "</div>"
        )
    st.markdown(
        f'<div class="indicator-card-grid indicator-card-grid--{min(len(cards), 3)}">'
        + "".join(cards)
        + "</div>",
        unsafe_allow_html=True,
    )


def _fundamentals_base(rows: list[dict]) -> None:
    latest_period = max((row["fiscal_period"] for row in rows), default=None)
    base = (
        f"Base fiscal {_date_br(latest_period)}"
        if latest_period
        else "Sem período fiscal"
    )
    st.markdown(
        f'<div class="indicator-base-date">{escape(base)}</div>', unsafe_allow_html=True
    )


def _show_asset_indicators(database: Path, company: dict, rows: list[dict]) -> None:
    with st.container(key="indicators-page"):
        primary_tab, history_tab, fair_value_tab = st.tabs(
            ("Principais", "Histórico completo", "Preço justo"),
            key=f"indicator_tab_{company['id']}", on_change="rerun",
        )
        with primary_tab:
            _fundamentals_base(rows)
            if rows:
                _show_primary_indicators(rows, company["currency"])
            else:
                st.info("Sem fundamentos para esta ação.")
        with history_tab:
            if rows:
                show_indicator_history(rows, company)
            else:
                st.info("Sem fundamentos para esta ação.")
        with fair_value_tab:
            _show_fair_value(database, company, rows)


def _show_primary_indicators(rows: list[dict], currency: str) -> None:
    available = [
        row
        for row in rows
        if row["metric_code"] in MAIN_INDICATORS and row["value"] is not None
    ]
    if not available:
        st.info("Nenhum indicador principal com valor disponível para este ativo.")
        return
    main_codes = {row["metric_code"] for row in available}
    roe = _latest_fundamental(available, "roe")
    roe_ltm = _latest_fundamental(available, "roe_ltm")
    if (
        roe
        and roe_ltm
        and roe["fiscal_period"] == roe_ltm["fiscal_period"]
        and Decimal(roe["value"]) == Decimal(roe_ltm["value"])
    ):
        main_codes.remove("roe_ltm")
    for group, group_metrics in MAIN_INDICATOR_GROUPS.items():
        codes = main_codes & set(group_metrics)
        if codes:
            st.markdown(
                f'<div class="indicator-group-title">{escape(group)}</div>',
                unsafe_allow_html=True,
            )
            _indicator_cards(available, codes, currency)


def _show_fair_value(database: Path, company: dict, fundamentals: list[dict]) -> None:
    prices = list_market_prices(database, company["ticker"], company["market"])
    currency = company["currency"]
    analysis = analyze_graham(prices, fundamentals, currency=currency)
    estimate = analysis.estimate
    latest = prices[-1] if prices else None
    quote = (
        f"{_currency_prefix(latest.currency)} {_money(latest.close)}"
        if latest
        else "Ausente"
    )
    difference = estimate.difference_percent if estimate else None
    direction = (
        "positive"
        if difference is not None and difference > 0
        else "negative"
        if difference is not None and difference < 0
        else "neutral"
    )
    with st.container(border=True, key="graham-panel"):
        st.subheader(f"{company['ticker']} · Fórmula de Graham")
        with st.container(key="graham-card-layout"):
            cards = st.columns(3, gap="medium")
            with cards[0]:
                detail = (
                    f"Pregão: {_date_br(latest.date)}"
                    if latest
                    else "Sem cotações"
                )
                _asset_card("Cotação mais recente", quote, detail)
            with cards[1]:
                fair = (
                    f"{_currency_prefix(currency)} {_money(estimate.fair_price)}"
                    if estimate
                    else "Ausente"
                )
                _asset_card(
                    "Número de Graham",
                    fair,
                    f"Período fiscal: {_date_br(analysis.fiscal_period)}"
                    if analysis.fiscal_period
                    else "Dados compatíveis indisponíveis",
                )
            with cards[2]:
                _asset_card(
                    "Diferença para cotação",
                    _percent(difference) or "Ausente",
                    "Comparação matemática, não previsão"
                    if difference is not None
                    else "Sem cotação compatível para comparar"
                    if estimate
                    else "Sem cálculo",
                    trend=direction,
                )


def _navigate(section: str | None = None) -> None:
    if section is not None:
        st.session_state["section"] = section
    if st.session_state.get("section") == "Ativos":
        _show_asset_list()


def _timestamp_br(value: str | None) -> str:
    if not value:
        return "Sem data de conclusão"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%d/%m/%Y · %H:%M")
    except ValueError:
        return value


def _log_status(status: str) -> tuple[str, str]:
    return {"SUCCESS": ("Concluída", "✓"), "FAILED": ("Erro", "!")}.get(
        status, ("Em andamento", "◷")
    )


def _log_target(log: dict) -> tuple[str, str]:
    parts = (
        urlsplit(log.get("request_uri") or log.get("source_uri") or "")
        .path.strip("/")
        .split("/")
    )
    ticker = parts[2] if len(parts) >= 3 and parts[1] in ASSET_TYPES else "—"
    operation = {"prices": "Cotações", "fundamentals": "Fundamentos"}.get(
        parts[-1], "Cadastro"
    )
    return ticker, operation


def show_watchlist(database: Path) -> None:
    page_header("Watchlist", "Uma lista escolhida por você, com suas anotações.")
    companies = list_companies(database)
    if companies:
        by_id = {company["id"]: company for company in companies}
        with st.container(border=True, key="panel-watchlist-add"):
            st.subheader("Adicionar ativo", anchor=False)
            with st.form("watchlist_form", border=False):
                asset, annotation = st.columns([1, 1.6], gap="large")
                company_id = asset.selectbox(
                    "Ativo já cadastrado",
                    list(by_id),
                    index=None,
                    placeholder="Selecionar ativo",
                    format_func=lambda identifier: (
                        f"{by_id[identifier]['ticker']} · {by_id[identifier]['name']}"
                    ),
                )
                note = annotation.text_area(
                    "Nota pessoal",
                    max_chars=500,
                    placeholder="Escreva uma nota sobre este ativo",
                    height=110,
                )
                submitted = st.form_submit_button("Salvar na watchlist", type="primary")
            if submitted:
                if company_id is None:
                    st.warning("Selecione um ativo antes de salvar.")
                else:
                    try:
                        add_to_watchlist(database, company_id, note)
                        st.success("Watchlist atualizada.")
                    except (ValueError, sqlite3.Error) as error:
                        st.error(message_text(error))
    with st.container(border=True, key="panel-watchlist-items"):
        st.subheader("Sua lista", anchor=False)
        watched = list_watchlist(database)
        if not watched:
            empty_state(
                "Sua lista está vazia",
                "Escolha um ativo coletado e salve uma nota para acompanhá-lo.",
            )
            if not companies:
                st.button("Pesquisar ativos", on_click=_navigate, args=("Ativos",))
        for item in watched:
            with st.container(
                border=True, key=f"record-watchlist-{item['company_id']}"
            ):
                identity, annotation, action = st.columns(
                    [1, 3, 0.8], vertical_alignment="center"
                )
                identity.markdown(f"**{escape(item['ticker'])}**")
                identity.caption(item["name"])
                annotation.write(item["note"] or "Sem nota pessoal")
                if action.button("Remover", key=f"remove_{item['company_id']}"):
                    remove_from_watchlist(database, item["company_id"])
                    st.rerun()


def show_logs(database: Path) -> None:
    page_header("Atualizações e logs")
    logs = import_logs(database)
    with st.container(border=True, key="panel-logs"):
        st.subheader("Registros de coleta", anchor=False)
        if logs:
            records = []
            for log in logs:
                ticker, operation = _log_target(log)
                label, icon = _log_status(log["status"])
                records.append(
                    {
                        "Data": _timestamp_br(log["finished_at"] or log["started_at"]),
                        "Ativo": ticker,
                        "Operação": operation,
                        "Situação": f"{icon} {label}",
                        "Mensagem": message_text(
                            log["error_message"] or (
                                f"{log['records_count']} registros armazenados."
                                if log["status"] == "SUCCESS"
                                else "Coleta em andamento."
                            )
                        ),
                    }
                )
            st.dataframe(
                records,
                hide_index=True,
                width="stretch",
                row_height=64,
                column_config={"Mensagem": st.column_config.TextColumn(width="large")},
            )
            failures = [log for log in logs if log["error_message"]]
            if failures:
                with st.expander("Ver mensagens completas"):
                    for log in failures:
                        ticker, operation = _log_target(log)
                        st.markdown(
                            f"**{escape(ticker)} · {operation} · {_timestamp_br(log['started_at'])}**"
                        )
                        st.text(message_text(log["error_message"]))
        else:
            empty_state("Nenhuma coleta registrada")


def main() -> None:
    st.set_page_config(
        page_title="Análise B3",
        page_icon="▦",
        layout="wide",
        initial_sidebar_state="auto",
    )
    st.html(
        f"<style>{(ROOT / 'interface/styles.css').read_text(encoding='utf-8')}</style>"
    )
    brand()
    _keep_asset_control_state()
    pages = {
        "Visão geral": show_overview,
        "Ativos": show_companies,
        "Watchlist": show_watchlist,
        "Atualizações e logs": show_logs,
    }
    previous_section = st.session_state.get("section")
    if previous_section is not None and previous_section not in pages:
        st.session_state["section"] = "Ativos"
    selected_page = st.sidebar.radio(
        "Seção",
        list(pages),
        key="section",
        label_visibility="collapsed",
        on_change=_navigate,
    )
    context_bar()
    database = DEFAULT_DATABASE
    if not database.is_file():
        page_header("Primeiro acesso")
        if collector_available():
            if st.button("Preparar dados", type="primary"):
                try:
                    initialize_database(database)
                    st.rerun()
                except CollectorError as error:
                    st.error(message_text(error))
        else:
            st.info("Preparação indisponível: coletor não configurado.")
        return
    if not _schema_ready(database):
        st.warning("Banco incompatível com esta versão.")
        return
    if notice := st.session_state.pop("notice", None):
        if isinstance(notice, dict):
            show = {"success": st.success, "warning": st.warning, "error": st.error}.get(notice["level"], st.info)
            show(message_text(notice["message"]))
        else:
            st.success(message_text(notice))
    try:
        pages[selected_page](database)
    except (OSError, sqlite3.Error, ValueError) as error:
        st.error(f"Não foi possível consultar os dados: {message_text(error)}")


if __name__ == "__main__":
    main()
