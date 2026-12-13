import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from analyzer.database.dashboard import list_companies, list_obm_fundamentals, overview
from analyzer.database.watchlist_repository import (
    add_to_watchlist,
    list_watchlist,
    remove_from_watchlist,
)


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "java-collector/src/main/resources/schema.sql"


def run_dashboard(database):
    from streamlit.testing.v1 import AppTest

    return AppTest.from_string(f"""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, {str(ROOT / "interface")!r})
main = runpy.run_path({str(ROOT / "interface" / "app.py")!r})["main"]
main.__globals__["DEFAULT_DATABASE"] = Path({str(database)!r})
main()
""").run()


def rendered_indicator_cards(app):
    markup = "".join(
        block.value
        for block in app.markdown
        if 'class="indicator-card-grid' in block.value
    )
    return markup.split('<div class="indicator-card"')[1:]


def history_grid(app):
    return json.loads(app.get("bidi_component")[0].proto.json)


def history_lines(app):
    return [line for group in history_grid(app)["groups"] for line in group["rows"]]


def dashboard_database(tmp_path):
    database = tmp_path / "dashboard.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA.read_text(encoding="utf-8"))
        connection.executemany(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', ?, ?, ?)",
            [
                (
                    "https://api.obm.com.br/v1/equities/TEST3",
                    "2026-02-25T00:00:00Z",
                    "detail",
                ),
                (
                    "https://api.obm.com.br/v1/equities/TEST3/prices",
                    "2026-02-26T00:00:00Z",
                    "price",
                ),
                (
                    "https://api.obm.com.br/v1/equities/TEST3/fundamentals",
                    "2026-02-27T00:00:00Z",
                    "metrics",
                ),
            ],
        )
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
            "VALUES ('TEST3', 'B3', 'Empresa 3', 'Industrial', 'BRL', 'equities', 1)"
        )
        connection.execute(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (1, '2026-02-26', '60', '61', 'BRL', 2)"
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, reference_date, source_id) "
            "VALUES (1, 'net_margin', '2025-12-31', '0.15', 'cvm', '2026-02-27', 3)"
        )
    return database


def test_dashboard_reads_only_obm_data_and_watchlist_persists(tmp_path):
    database = dashboard_database(tmp_path)
    assert overview(database)["companies"] == 1
    assert overview(database)["prices"] == 1
    assert overview(database)["fundamentals"] == 1
    assert list_companies(database)[0]["ticker"] == "TEST3"
    assert list_obm_fundamentals(database, 1)[0]["value"] == "0.15"
    add_to_watchlist(database, 1, "Acompanhar")
    assert list_watchlist(database)[0]["note"] == "Acompanhar"
    remove_from_watchlist(database, 1)
    assert list_watchlist(database) == []


def test_streamlit_pages_render_obm_database(tmp_path):
    pytest.importorskip("streamlit")

    database = dashboard_database(tmp_path)
    app = run_dashboard(database)
    assert not app.exception and not app.error
    for section in (
        "Ativos",
        "Indicadores",
        "Watchlist",
        "Atualizações e logs",
    ):
        next(radio for radio in app.radio if radio.label == "Seção").set_value(
            section
        ).run()
        assert not app.exception and not app.error, section


def test_indicator_values_and_period_filters(tmp_path):
    pytest.importorskip("streamlit")
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    from app import _fundamental_value, _indicator_name

    assert _fundamental_value("1234.565") == "1.234,57"
    assert _fundamental_value("12.000") == "12"
    assert _fundamental_value("-0.005") == "-0,01"
    assert _fundamental_value(None) == "Ausente"
    assert _indicator_name("net_margin") == "Margem líquida"
    assert _indicator_name("current_ratio") == "Liquidez corrente"
    assert _indicator_name("unknown_metric") == "Unknown metric"

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, 'net_margin', ?, ?, 'cvm', 3)",
            [("2025-06-30", "0.02456"), ("2024-12-31", "0.01235")],
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) "
            "VALUES (1, 'current_ratio', '2025-06-30', '1.5', 'cvm', 3)"
        )
    app = run_dashboard(database)
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Indicadores"
    ).run()
    view = "history_view_1"
    app.radio(key=view).set_value("Ano fiscal").run()
    app.selectbox(key="history_period_1_4").select("2024").run()
    lines = history_lines(app)
    assert [line["label"] for line in lines] == ["Margem líquida"]
    assert [c["text"] for c in lines[0]["cells"]][:2] == ["1,24%", "31/12/2024"]

    app.selectbox(key="history_period_1_4").select("2025").run()
    assert {line["code"]: line["cells"][1]["text"] for line in history_lines(app)} == {
        "net_margin": "31/12/2025", "current_ratio": "30/06/2025",
    }
    app.toggle(key="history_dates_1").set_value(True).run()
    assert [line["label"] for line in history_lines(app)].count("Margem líquida") == 2
    app.radio(key=view).set_value("Mês fiscal").run()
    app.selectbox(key="history_period_1_7").select("2025-06").run()
    monthly = history_lines(app)
    assert [r["cells"][1]["text"] for r in monthly] == ["30/06/2025", "30/06/2025"]
    margin = next(r for r in monthly if r["code"] == "net_margin")
    assert margin["cells"][0]["text"] == "2,46%"
    app.radio(key="history_format_1").set_value("Detalhados").run()
    margin = next(r for r in history_lines(app) if r["code"] == "net_margin")
    assert margin["cells"][0]["text"] == "2,456%"
    assert not app.exception and not app.error


def test_primary_indicators_are_fixed_and_history_can_include_missing_values(tmp_path):
    pytest.importorskip("streamlit")
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    from indicator_catalog import (
        INDICATOR_GROUPS,
        INDICATOR_NAMES,
        MAIN_INDICATORS,
    )

    categorized = [code for codes in INDICATOR_GROUPS.values() for code in codes]
    assert len(categorized) == len(set(categorized))
    assert set(categorized) == set(INDICATOR_NAMES)
    assert set(MAIN_INDICATORS) <= set(categorized)

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, ?, '2025-12-31', ?, 'cvm', 3)",
            [
                ("current_ratio", "1.5"),
                ("gross_margin", "0.23"),
                ("unknown_metric", "7"),
                ("net_debt_ebitda", None),
                ("gross_debt", None),
            ],
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) "
            "VALUES (1, 'net_margin', '2024-12-31', '0.12', 'cvm', 3)"
        )

    app = run_dashboard(database)
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Indicadores"
    ).run()
    assert [tab.label for tab in app.tabs] == [
        "Principais", "Histórico completo", "Preço justo",
    ]
    assert set(line["label"] for line in history_lines(app)) == {
        "Margem líquida", "Liquidez corrente", "Margem bruta", "Unknown metric",
    }
    assert history_grid(app)["columns"] == ["Atual · 31/12/2025", "2024"]
    margin = next(r for r in history_lines(app) if r["code"] == "net_margin")
    assert margin["cells"][1]["text"] == "12,00%"
    assert margin["cells"][0]["direction"] == "up"
    assert any("4 anos sem dados ocultados" in caption.value for caption in app.caption)
    cards = rendered_indicator_cards(app)
    assert len(cards) == 2
    assert any("Liquidez corrente" in card for card in cards)
    assert any("Margem líquida" in card for card in cards)

    primary = app.tabs[0]
    assert not primary.expander and not primary.multiselect
    assert not primary.toggle and not primary.radio
    app.toggle(key="fundamental_history_missing_1").set_value(True).run()
    assert history_grid(app)["columns"][-1] == "2020"
    debt = next(r for r in history_lines(app) if r["code"] == "net_debt_ebitda")
    assert debt["cells"][0]["text"] == "—"
    assert rendered_indicator_cards(app) == cards
    period = app.segmented_control(key="indicator_history_years_1")
    assert period.options == ["5 anos", "10 anos"]
    period.set_value("10 anos").run()
    assert "2015" in history_grid(app)["columns"]
    app.toggle(key="fundamental_history_missing_1").set_value(False).run()
    assert all(r["code"] != "gross_debt" for r in history_lines(app))
    assert "2015" not in history_grid(app)["columns"]
    assert not app.exception and not app.error


def test_price_tables_show_only_requested_summary_columns(tmp_path):
    pytest.importorskip("streamlit")

    database = dashboard_database(tmp_path)
    app = run_dashboard(database)
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Ativos"
    ).run()
    assert not app.dataframe
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()

    assert [section.label for section in app.expander] == [
        "Resumo do ativo",
        "Evolução do preço",
        "Comparação anual",
        "Atualizar dados deste ativo pela OBM",
    ]
    annual = app.dataframe[0].value
    assert annual.columns.tolist() == [
        "Ano",
        "Média dos fechamentos",
        "Maior fechamento",
        "Maior máxima diária",
    ]
    assert "Fonte" not in annual.columns
    assert not any("api.obm.com.br" in caption.value for caption in app.caption)
    assert not app.exception and not app.error


def test_asset_detail_can_switch_assets_and_return_to_list(tmp_path):
    pytest.importorskip("streamlit")

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
            "VALUES ('OTHER4', 'B3', 'Outra empresa', '', 'BRL', 'equities', 1)"
        )
        connection.execute(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (2, '2026-02-26', '85', '86', 'BRL', 2)"
        )

    app = run_dashboard(database)
    section = next(radio for radio in app.radio if radio.label == "Seção")
    section.set_value("Ativos").run()
    assert not app.dataframe and not app.metric
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value
        == "Ativos"
    )
    assert any("<h1>TEST3</h1>" in block.value for block in app.markdown)
    assert any(
        "R$ 60,00" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )
    assert any(
        "Sem pregão anterior recente" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )

    next(field for field in app.selectbox if field.label == "Trocar de ativo").select(
        "OTHER4"
    ).run()
    assert any("<h1>OTHER4</h1>" in block.value for block in app.markdown)
    assert any(
        "R$ 85,00" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )
    next(
        button for button in app.button if button.label == "← Voltar aos ativos"
    ).click().run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value == "Ativos"
    )
    assert not app.dataframe and not app.metric
    assert (
        next(
            field for field in app.selectbox if field.label == "Escolha um ativo"
        ).value
        is None
    )
    assert not app.exception and not app.error


def test_asset_cards_use_stored_values_and_five_or_ten_year_buttons(tmp_path):
    pytest.importorskip("streamlit")

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE market_prices SET adjusted_close='55' WHERE company_id=1 AND price_date='2026-02-26'"
        )
        connection.executemany(
            "INSERT INTO market_prices(company_id, price_date, close, adjusted_close, high, currency, source_id) "
            "VALUES (1, ?, ?, ?, '61', 'BRL', 2)",
            [("2025-02-27", "40", "35"), ("2026-02-25", "61", "54")],
        )
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, ?, '2025-12-31', ?, 'cvm', 3)",
            [("pl_ratio", "3.8"), ("p_vp", "1.06"), ("dy_12m", "0.0865")],
        )

    app = run_dashboard(database)
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Ativos"
    ).run()
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()
    cards = [
        block.value for block in app.markdown if 'class="asset-card' in block.value
    ]
    assert len(cards) == 5
    assert all('class="asset-card__detail"' not in card for card in cards)
    assert "R$ 60,00" in cards[0] and "↓ -1,64% no dia" in cards[0]
    assert 'title="Último pregão: 26/02/2026"' in cards[0]
    assert "+57,14%" in cards[1] and 'title="Base ajustada' in cards[1]
    assert "3,80" in cards[2] and "P/L" in cards[2]
    assert "1,06" in cards[3] and "P/VP" in cards[3]
    assert "8,65%" in cards[4] and "DY (12M)" in cards[4]
    period = next(
        control
        for control in app.segmented_control
        if control.label == "Período do gráfico"
    )
    assert period.options == ["5 anos", "10 anos"]
    period.set_value("10 anos").run()
    assert (
        next(
            control
            for control in app.segmented_control
            if control.label == "Período do gráfico"
        ).value
        == "10 anos"
    )
    next(
        control for control in app.date_input if control.label == "Fim da janela"
    ).set_value(date(2024, 1, 1)).run()
    assert any(
        "R$ 60,00" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )
    assert any(
        "Não há pregões armazenados nessa janela" in info.value for info in app.info
    )
    assert not app.exception and not app.error


@pytest.mark.parametrize(("metrics", "show_reference_quote", "expected_caption"), [
    ([("pl_ratio", "10"), ("p_vp", "1.5")], True, "derivado do P/L"),
    ([
        ("net_income_ltm", "300"), ("weighted_average_shares_ltm", "100"),
        ("shareholders_equity", "2400"), ("shares_outstanding", "120"),
    ], False, "calculado com dados armazenados"),
])
def test_fair_value_page_uses_saved_obm_data(tmp_path, metrics, show_reference_quote, expected_caption):
    pytest.importorskip("streamlit")

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        if show_reference_quote:
            connection.execute(
                "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
                "VALUES (1, '2025-12-31', '30', '31', 'BRL', 2)"
            )
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, reference_date, source_id) "
            "VALUES (1, ?, '2025-12-31', ?, 'cvm', '2025-12-31', 3)",
            metrics,
        )
    app = run_dashboard(database)
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Indicadores"
    ).run()
    cards = [
        block.value for block in app.markdown if 'class="asset-card' in block.value
    ]
    assert len(cards) == 3
    assert "R$ 60,00" in cards[0]
    assert "R$ 36,74" in cards[1]
    assert "-38,76%" in cards[2]
    assert any(
        "LPA de 12 meses: 3,00 BRL" in caption.value and expected_caption in caption.value
        for caption in app.caption
    )
    assert not app.exception and not app.error


def test_streamlit_rejects_old_database(tmp_path):
    pytest.importorskip("streamlit")

    database = tmp_path / "old.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE companies (id INTEGER PRIMARY KEY, ticker TEXT)"
        )
    app = run_dashboard(database)
    assert any("Banco incompatível" in warning.value for warning in app.warning)


def test_asset_search_runs_only_after_submitting_form(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    import collector_bridge

    calls = []
    monkeypatch.setattr(collector_bridge, "collector_available", lambda: True)
    monkeypatch.setattr(collector_bridge, "api_key_available", lambda: True)
    monkeypatch.setattr(
        collector_bridge,
        "search_assets",
        lambda query, page: (
            calls.append((query, page))
            or {
                "results": [{"ticker": "WEGE3", "name": "Weg", "type": "equities"}],
                "total": 1,
                "page_size": 50,
            }
        ),
    )

    database = dashboard_database(tmp_path)
    app = run_dashboard(database)
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Ativos"
    ).run()
    next(field for field in app.text_input if field.label == "Nome ou ticker").input(
        "Weg"
    )
    assert calls == []
    next(button for button in app.button if button.label == "Pesquisar").click().run()
    assert calls == [("Weg", 1)]
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value
        == "Ativos"
    )
    assert calls == [("Weg", 1)]
    next(
        button for button in app.button if button.label == "← Voltar aos ativos"
    ).click().run()
    next(
        button for button in app.button if button.label == "Abrir ativo"
    ).click().run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value
        == "Ativos"
    )
    assert any("<h1>WEGE3</h1>" in block.value for block in app.markdown)
    assert calls == [("Weg", 1)]
    assert not app.exception and not app.error


def test_logs_present_operation_and_complete_error_without_raw_urls(tmp_path):
    pytest.importorskip("streamlit")
    database = dashboard_database(tmp_path)
    message = "A OBM negou o acesso à consulta. " * 20
    with sqlite3.connect(database) as connection:
        connection.executemany(
            "INSERT INTO import_logs(source_id, started_at, finished_at, status, records_count, "
            "error_message, request_uri) VALUES (3, ?, ?, ?, ?, ?, ?)",
            [
                ("2026-02-27T10:00:00Z", "2026-02-27T10:01:00Z", "SUCCESS", 12, None,
                 "https://api.obm.com.br/v1/equities/TEST3/prices?page=1"),
                ("2026-02-27T10:02:00Z", "2026-02-27T10:03:00Z", "FAILED", 0, message,
                 "https://api.obm.com.br/v1/equities/TEST3/fundamentals"),
            ],
        )
    app = run_dashboard(database)
    app.radio(key="section").set_value("Atualizações e logs").run()
    table = app.dataframe[0].value
    assert table.columns.tolist() == ["Data", "Ativo", "Operação", "Situação", "Mensagem"]
    assert table["Ativo"].tolist() == ["TEST3", "TEST3"]
    assert table["Operação"].tolist() == ["Fundamentos", "Cotações"]
    assert table["Situação"].tolist() == ["! Erro", "✓ Concluída"]
    assert any(item.value.strip() == message.strip() for item in app.text)
    assert "api.obm.com.br" not in table.to_string()
    assert not app.exception and not app.error
