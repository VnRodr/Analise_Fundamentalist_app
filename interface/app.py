"""Telas locais para pesquisa, cotações e fundamentos obtidos pela OBM."""

import sqlite3
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path

import streamlit as st

from analyzer.analytics.history import missing_years, select_history, years_before
from analyzer.analytics.price_statistics import percentage_change, summarize_prices
from analyzer.database.dashboard import import_logs, list_companies, list_obm_fundamentals, overview
from analyzer.database.reader import list_market_prices
from analyzer.database.watchlist_repository import add_to_watchlist, list_watchlist, remove_from_watchlist
from chart_specs import annual_comparison_spec, price_history_spec
from collector_bridge import (
    CollectorError, api_key_available, collect_fundamentals, collect_prices,
    collector_available, initialize_database, search_assets,
)
from indicator_catalog import (
    INDICATOR_GROUPS, MAIN_INDICATORS, OTHER_GROUP, group_codes,
    indicator_name as _indicator_name,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / "data" / "obm.db"
ASSET_TYPES = {"equities": "Ação", "bdrs": "BDR", "fiis": "FII", "etfs": "ETF"}


def _money(value: str | Decimal | None, unit: str | None = None) -> str:
    if value is None:
        return "Ausente"
    number = Decimal(str(value))
    formatted = f"{number:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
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


def _intro(kicker: str, title: str, description: str) -> None:
    st.markdown(f'<p class="eyebrow">{kicker}</p>', unsafe_allow_html=True)
    st.header(title)
    st.markdown(f'<p class="page-intro">{description}</p>', unsafe_allow_html=True)


def _company_selector(database: Path, key: str) -> dict | None:
    companies = list_companies(database)
    if not companies:
        st.info("Nenhum ativo cadastrado. Pesquise um nome ou ticker na seção Ativos.")
        return None
    by_id = {company["id"]: company for company in companies}
    selected = st.selectbox(
        "Ativo", list(by_id),
        format_func=lambda identifier: f"{by_id[identifier]['ticker']} · {by_id[identifier]['name']}",
        key=key,
    )
    return by_id[selected]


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
            if st.button("Selecionar ativo", key="select_search_asset"):
                st.session_state["selected_asset"] = assets[chosen]
                st.rerun()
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
        if asset_type == "equities" and st.button("Coletar fundamentos OBM", key=f"fundamentals_{ticker}"):
            try:
                with st.spinner("Coletando fundamentos da OBM..."):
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


def _history_window(prices: list, ticker: str) -> tuple[list, date, date] | None:
    last_quote = prices[-1].date
    option = st.selectbox("Janela histórica", ("10 anos", "5 anos", "Personalizado"),
                          key=f"window_{ticker}")
    if option == "Personalizado":
        first, last = st.columns(2)
        start = first.date_input("Início", value=years_before(last_quote, 10),
                                 key=f"history_start_{ticker}")
        end = last.date_input("Fim", value=last_quote, max_value=last_quote,
                              key=f"history_end_{ticker}")
        if start > end or not years_before(end, 10) <= start <= years_before(end, 5):
            st.warning("Escolha um intervalo personalizado de 5 a 10 anos, com início anterior ao fim.")
            return None
        selected = [price for price in prices if start <= price.date <= end]
    else:
        end = st.date_input("Fim da janela", value=last_quote, max_value=last_quote,
                            key=f"history_end_{ticker}")
        years = 10 if option == "10 anos" else 5
        start = years_before(end, years)
        selected = select_history(prices, years, end=end)
    return selected, start, end


def _show_history(database: Path, company: dict) -> None:
    ticker = company["ticker"]
    prices = list_market_prices(database, ticker, company["market"])
    if not prices:
        st.info("Este ativo ainda não tem preços coletados. Use a coleta da OBM abaixo.")
        _collect_panel(database, ticker, company["asset_type"])
        return
    st.caption(f"{ASSET_TYPES.get(company['asset_type'], company['asset_type'])} · "
               f"{company['sector'] or 'Setor não informado'} · {company['currency']}")
    selection = _history_window(prices, ticker)
    if selection is None:
        return
    selected, start, end = selection
    if not selected:
        st.info("Não há pregões armazenados nessa janela.")
        _collect_panel(database, ticker, company["asset_type"])
        return
    summary = summarize_prices(selected, "all")[0]
    latest = selected[-1]
    delta = percentage_change(selected[0].close, latest.close)
    first, second, third, fourth = st.columns(4)
    first.metric("Último fechamento bruto", _money(latest.close, latest.currency),
                 delta=_percent(delta), delta_color="normal")
    second.metric("Média dos fechamentos", _money(summary.average_close, summary.currency))
    third.metric("Maior máxima diária", _money(summary.maximum_high, summary.currency))
    fourth.metric("Pregões na janela", summary.trading_days)
    st.caption(f"Último pregão exibido: {latest.date} · primeiro: {selected[0].date} · "
               "variação entre os fechamentos brutos das duas datas.")
    if (selected[0].date - start).days > 30:
        st.info(f"Cobertura parcial: a janela começa em {start}, mas o primeiro pregão armazenado é "
                f"{selected[0].date}.")
    absent = missing_years(selected, start, end)
    if absent:
        st.warning("Anos sem cotação na janela: " + ", ".join(map(str, absent)))

    st.subheader("Evolução do preço")
    adjusted_available = any(price.adjusted_close is not None for price in selected)
    basis = st.radio("Base da série", ("Ajustado", "Bruto") if adjusted_available else ("Bruto",),
                     horizontal=True, key=f"price_basis_{ticker}_{'adjusted' if adjusted_available else 'raw'}")
    adjusted = basis == "Ajustado"
    if adjusted and any(price.adjusted_close is None for price in selected):
        st.caption("Pregões sem fechamento ajustado aparecem como lacunas na série.")
    st.echarts_chart(price_history_spec(selected, adjusted), height=420, theme=None,
                    key=f"price_chart_{ticker}",
                    alt=f"Fechamento {basis.lower()} de {ticker} entre {selected[0].date} e {latest.date}")
    st.caption("Verde indica alta, vermelho indica queda e cinza indica estabilidade na base exibida. "
               "A variação do cartão acima usa fechamentos brutos.")
    annual = summarize_prices(selected, "year")
    st.subheader("Comparação anual")
    st.caption("Média e maiores valores usam preços brutos nominais. "
               "Anos de início e fim podem estar incompletos. A maior máxima fica ausente "
               "se algum pregão do ano não tiver esse dado.")
    st.echarts_chart(annual_comparison_spec(annual), height=340, theme=None,
                    key=f"annual_chart_{ticker}",
                    alt=f"Comparação anual de média, maior fechamento e máxima diária de {ticker}")
    st.dataframe([
        {"Ano": row.period_start.year,
         "Média dos fechamentos": _money(row.average_close, row.currency),
         "Maior fechamento": _money(row.maximum_close, row.currency),
         "Maior máxima diária": _money(row.maximum_high, row.currency)}
        for row in annual
    ], hide_index=True, width="stretch", row_height=44)
    with st.expander("Resumo mensal e cotações diárias"):
        monthly = summarize_prices(selected, "month")
        st.dataframe([
            {"Mês": str(row.period_start)[:7],
             "Média dos fechamentos": _money(row.average_close, row.currency),
             "Maior fechamento": _money(row.maximum_close, row.currency),
             "Maior máxima diária": _money(row.maximum_high, row.currency)}
            for row in monthly
        ], hide_index=True, width="stretch", row_height=44)
        st.dataframe([
            {"Pregão": str(price.date), "Fechamento bruto": str(price.close),
             "Fechamento ajustado": str(price.adjusted_close) if price.adjusted_close is not None else "Ausente",
             "Máxima bruta": str(price.high) if price.high is not None else "Ausente",
             "Moeda": price.currency}
            for price in selected[-100:]
        ], hide_index=True, width="stretch", row_height=44)
    with st.expander("Atualizar dados deste ativo pela OBM"):
        _collect_panel(database, ticker, company["asset_type"])


def show_companies(database: Path) -> None:
    _intro("MERCADO B3", "Ativos e histórico", "Pesquise na OBM e compare de 5 a 10 anos de preços armazenados.")
    _search_panel()
    companies = list_companies(database)
    by_ticker = {company["ticker"]: company for company in companies}
    if companies:
        with st.container(border=True):
            st.subheader("Ativos já coletados")
            chosen = st.selectbox("Abrir do banco local", list(by_ticker),
                                  format_func=lambda ticker: f"{ticker} · {by_ticker[ticker]['name']}")
            if st.button("Abrir histórico", key="open_local_asset"):
                st.session_state["selected_asset"] = {"ticker": chosen}
                st.rerun()
    selected = st.session_state.get("selected_asset")
    if selected is None and companies:
        selected = {"ticker": companies[0]["ticker"]}
    if selected is None:
        st.info("Pesquise um ativo acima para iniciar a coleta.")
        return
    ticker = selected["ticker"]
    company = by_ticker.get(ticker)
    st.divider()
    st.subheader(f"{ticker} · {company['name'] if company else selected.get('name', 'Ativo da OBM')}")
    if company:
        _show_history(database, company)
    else:
        st.info("Este ativo foi encontrado na OBM, mas ainda não tem dados no SQLite.")
        _collect_panel(database, ticker, selected.get("type", ""))


def _indicator_table(rows: list[dict], codes: set[str]) -> None:
    selected = [row for row in rows if row["metric_code"] in codes]
    if not selected:
        st.info("Nenhum indicador deste grupo no período selecionado.")
        return
    st.dataframe([
        {"Indicador": _indicator_name(row["metric_code"]),
         "Valor": _fundamental_value(row["value"]),
         "Período fiscal": row["fiscal_period"],
         "Data de referência": row["reference_date"],
         "Origem primária": row["upstream_source_code"]}
        for row in selected
    ], hide_index=True, width="stretch", row_height=44, column_config={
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


def show_indicators(database: Path) -> None:
    _intro("DADOS DA FONTE", "Fundamentos OBM", "Métricas publicadas pela OBM, sem cálculos contábeis locais.")
    company = _company_selector(database, "company_indicators")
    if company is None:
        return
    if company["asset_type"] != "equities":
        st.info("Fundamentos OBM estão disponíveis nesta tela somente para ações.")
        return
    rows = list_obm_fundamentals(database, company["id"])
    if rows:
        include_missing = st.toggle("Incluir indicadores com valor ausente", value=False,
                                    key=f"fundamental_include_missing_{company['id']}")
        if not include_missing:
            rows = [row for row in rows if row["value"] is not None]
        if not rows:
            st.info("Não há indicadores com valor para este ativo. Ative a opção acima para ver "
                    "os registros sem valor.")
        else:
            _show_indicator_groups(rows, company["id"])
    else:
        st.info("Sem fundamentos OBM coletados para esta ação.")
    st.caption("Os valores são arredondados para até 2 casas decimais apenas na tela; "
               "a precisão original permanece no SQLite. Os códigos conhecidos têm nomes "
               "em português; sem unidade validada, as métricas não são comparadas em gráficos.")
    if st.button("Atualizar fundamentos", disabled=not (collector_available() and api_key_available())):
        try:
            with st.spinner("Coletando fundamentos da OBM..."):
                result = collect_fundamentals(database, company["ticker"])
            st.session_state["notice"] = result
            st.rerun()
        except CollectorError as error:
            st.error(str(error))


def _show_indicator_groups(rows: list[dict], company_id: int) -> None:
    available_codes = {row["metric_code"] for row in rows}
    main_codes = available_codes & set(MAIN_INDICATORS)
    additional_codes = available_codes - main_codes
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

    granularity = st.radio("Filtrar por período fiscal", ("Todos", "Ano", "Mês"),
                           horizontal=True, key=f"fundamental_granularity_{company_id}")
    if granularity != "Todos":
        length = 4 if granularity == "Ano" else 7
        periods = sorted({row["fiscal_period"][:length] for row in rows}, reverse=True)
        period = st.selectbox(
            "Ano fiscal" if granularity == "Ano" else "Mês fiscal", periods,
            format_func=(lambda item: item if granularity == "Ano" else f"{item[5:7]}/{item[:4]}"),
            key=f"fundamental_period_{company_id}_{granularity}",
        )
        rows = [row for row in rows if row["fiscal_period"][:length] == period]
        if granularity == "Ano":
            show_all_periods = st.toggle("Mostrar todos os períodos do ano", value=False,
                                         key=f"fundamental_all_periods_{company_id}")
            if show_all_periods:
                st.caption("O mesmo indicador pode aparecer em várias datas do ano. "
                           "Use a coluna Período fiscal para distinguir os registros.")
            else:
                rows = _latest_indicator_rows(rows)
                st.caption("Um registro por indicador: o período fiscal mais recente disponível "
                           "no ano. A data exata aparece na coluna Período fiscal.")
        else:
            st.caption("O filtro reúne todas as datas fiscais do mês selecionado.")
    else:
        st.caption("Todos os períodos fiscais estão incluídos. Um indicador pode aparecer "
                   "várias vezes, em datas diferentes.")

    st.subheader("Principais")
    _indicator_table(rows, main_codes)
    if additional_codes:
        st.caption("Adicione grupos ou indicadores individuais. Cada métrica aparece uma vez, "
                   "com prioridade para a seção Principais.")
        with st.container(border=True):
            selected_groups = st.multiselect("Adicionar grupos", group_options, key=group_key)
            selected_individuals = st.multiselect(
                "Adicionar indicadores individuais",
                sorted(additional_codes, key=lambda code: _indicator_name(code).casefold()),
                format_func=_indicator_name, key=individual_key,
            )
        displayed = set(main_codes)
        for group in selected_groups:
            codes = group_codes(group, additional_codes) - displayed
            if codes:
                st.subheader(group)
                _indicator_table(rows, codes)
                displayed.update(codes)
        individual_codes = set(selected_individuals) - displayed
        if individual_codes:
            st.subheader("Indicadores individuais")
            _indicator_table(rows, individual_codes)
    else:
        st.caption("Não há outros indicadores disponíveis para este ativo.")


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
    database_text = st.sidebar.text_input("Caminho do SQLite", value=str(DEFAULT_DATABASE))
    database = Path(database_text).expanduser()
    st.sidebar.caption("Dados de mercado somente da API OBM.")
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
    pages = {
        "Visão geral": show_overview,
        "Ativos": show_companies,
        "Indicadores": show_indicators,
        "Watchlist": show_watchlist,
        "Atualizações e logs": show_logs,
    }
    selected_page = st.sidebar.radio("Seção", list(pages))
    st.sidebar.divider()
    st.sidebar.caption("Cotações armazenadas. Não são preços em tempo real.")
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    try:
        pages[selected_page](database)
    except (OSError, sqlite3.Error, ValueError) as error:
        st.error(f"Não foi possível consultar o banco: {error}")


if __name__ == "__main__":
    main()
