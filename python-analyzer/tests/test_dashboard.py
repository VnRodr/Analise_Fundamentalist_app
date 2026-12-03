import sqlite3
from pathlib import Path

import pytest

from analyzer.database.dashboard import list_companies, list_obm_fundamentals, overview
from analyzer.database.watchlist_repository import (
    add_to_watchlist, list_watchlist, remove_from_watchlist,
)


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "java-collector/src/main/resources/schema.sql"


def dashboard_database(tmp_path):
    database = tmp_path / "dashboard.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA.read_text(encoding="utf-8"))
        connection.executemany(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', ?, ?, ?)",
            [
                ("https://api.obm.com.br/v1/equities/TEST3", "2026-02-25T00:00:00Z", "detail"),
                ("https://api.obm.com.br/v1/equities/TEST3/prices", "2026-02-26T00:00:00Z", "price"),
                ("https://api.obm.com.br/v1/equities/TEST3/fundamentals", "2026-02-27T00:00:00Z", "metrics"),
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
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    app.text_input[0].input(str(database)).run()
    assert not app.exception and not app.error
    for section in ("Ativos", "Indicadores", "Watchlist", "Atualizações e logs"):
        next(radio for radio in app.radio if radio.label == "Seção").set_value(section).run()
        assert not app.exception and not app.error, section


def test_indicator_values_and_period_filters(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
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
            [("2025-06-30", "2.456"), ("2024-12-31", "1.235")],
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) "
            "VALUES (1, 'current_ratio', '2025-06-30', '1.5', 'cvm', 3)"
        )
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(str(database)).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value("Indicadores").run()
    next(radio for radio in app.radio if radio.label == "Filtrar por período fiscal").set_value("Ano").run()
    next(field for field in app.selectbox if field.label == "Ano fiscal").select("2024").run()
    assert app.dataframe[0].value["Período fiscal"].tolist() == ["2024-12-31"]
    assert app.dataframe[0].value["Indicador"].tolist() == ["Margem líquida"]
    assert app.dataframe[0].value["Valor"].tolist() == ["1,24"]
    assert "Fonte" not in app.dataframe[0].value.columns
    next(field for field in app.selectbox if field.label == "Ano fiscal").select("2025").run()
    annual = app.dataframe[0].value
    assert annual.set_index("Indicador")["Período fiscal"].to_dict() == {
        "Margem líquida": "2025-12-31", "Liquidez corrente": "2025-06-30",
    }
    next(field for field in app.toggle if field.label == "Mostrar todos os períodos do ano").set_value(
        True
    ).run()
    assert app.dataframe[0].value["Indicador"].tolist().count("Margem líquida") == 2
    assert any("várias datas do ano" in caption.value for caption in app.caption)
    next(radio for radio in app.radio if radio.label == "Filtrar por período fiscal").set_value("Mês").run()
    next(field for field in app.selectbox if field.label == "Mês fiscal").select("2025-06").run()
    monthly = app.dataframe[0].value
    assert monthly["Período fiscal"].tolist() == ["2025-06-30", "2025-06-30"]
    assert monthly.set_index("Indicador").loc["Margem líquida", "Valor"] == "2,46"
    assert not app.exception and not app.error


def test_indicator_groups_individual_selection_and_missing_values(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    from indicator_catalog import INDICATOR_GROUPS, INDICATOR_NAMES, MAIN_INDICATORS, OTHER_GROUP, group_codes

    categorized = [code for codes in INDICATOR_GROUPS.values() for code in codes]
    assert len(categorized) == len(set(categorized))
    assert set(categorized) == set(INDICATOR_NAMES)
    assert set(MAIN_INDICATORS) <= set(categorized)
    assert group_codes(OTHER_GROUP, {"unknown_metric", "net_margin"}) == {"unknown_metric"}

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, ?, '2025-12-31', ?, 'cvm', 3)",
            [("current_ratio", "1.5"), ("gross_margin", "0.23"),
             ("unknown_metric", "7"), ("net_debt_ebitda", None), ("gross_debt", None)],
        )

    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(str(database)).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value("Indicadores").run()
    assert app.dataframe[0].value["Indicador"].tolist() == ["Liquidez corrente", "Margem líquida"]
    assert len(app.dataframe) == 1

    next(field for field in app.multiselect if field.label == "Adicionar grupos").set_value(["Margens"]).run()
    assert app.dataframe[1].value["Indicador"].tolist() == ["Margem bruta"]
    next(field for field in app.multiselect if field.label == "Adicionar indicadores individuais").set_value(
        ["unknown_metric"]
    ).run()
    assert app.dataframe[2].value["Indicador"].tolist() == ["Unknown metric"]

    next(field for field in app.toggle if field.label == "Incluir indicadores com valor ausente").set_value(
        True
    ).run()
    assert "Dívida líquida / EBITDA" in app.dataframe[0].value["Indicador"].tolist()
    assert app.dataframe[0].value.set_index("Indicador").loc["Dívida líquida / EBITDA", "Valor"] == "Ausente"
    next(field for field in app.multiselect if field.label == "Adicionar grupos").set_value(
        ["Margens", "Dívida e liquidez"]
    ).run()
    assert app.dataframe[2].value["Indicador"].tolist() == ["Dívida bruta"]
    next(field for field in app.toggle if field.label == "Incluir indicadores com valor ausente").set_value(
        False
    ).run()
    assert len(app.dataframe) == 3
    assert not app.exception and not app.error


def test_price_tables_show_only_requested_summary_columns(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(str(database)).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value("Ativos").run()

    annual, monthly, daily = (table.value for table in app.dataframe)
    assert annual.columns.tolist() == [
        "Ano", "Média dos fechamentos", "Maior fechamento", "Maior máxima diária",
    ]
    assert monthly.columns.tolist() == [
        "Mês", "Média dos fechamentos", "Maior fechamento", "Maior máxima diária",
    ]
    assert "Fonte" not in daily.columns
    assert not any("api.obm.com.br" in caption.value for caption in app.caption)
    assert not app.exception and not app.error


def test_streamlit_rejects_old_database(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = tmp_path / "old.db"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE companies (id INTEGER PRIMARY KEY, ticker TEXT)")
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    app.text_input[0].input(str(database)).run()
    assert any("Banco incompatível" in warning.value for warning in app.warning)


def test_asset_search_runs_only_after_submitting_form(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    import collector_bridge

    calls = []
    monkeypatch.setattr(collector_bridge, "collector_available", lambda: True)
    monkeypatch.setattr(collector_bridge, "api_key_available", lambda: True)
    monkeypatch.setattr(collector_bridge, "search_assets", lambda query, page: (
        calls.append((query, page)) or {"results": [
            {"ticker": "WEGE3", "name": "Weg", "type": "equities"}
        ], "total": 1, "page_size": 50}))

    database = dashboard_database(tmp_path)
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(str(database)).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value("Ativos").run()
    next(field for field in app.text_input if field.label == "Nome ou ticker").input("Weg")
    assert calls == []
    next(button for button in app.button if button.label == "Pesquisar").click().run()
    assert calls == [("Weg", 1)]
    next(button for button in app.button if button.label == "Abrir histórico").click().run()
    assert calls == [("Weg", 1)]
    assert not app.exception and not app.error
