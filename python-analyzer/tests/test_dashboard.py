import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from analyzer.database.dashboard import compare_indicators
from analyzer.database.watchlist_repository import (
    add_to_watchlist, list_watchlist, remove_from_watchlist,
)
from analyzer.valuation.dcf import ScenarioParameters
from analyzer.valuation.service import ValuationRequest, run_valuation


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "database" / "migrations"


def dashboard_database(tmp_path):
    database = tmp_path / "dashboard.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        for migration in sorted(MIGRATIONS.glob("V*.sql")):
            connection.executescript(migration.read_text(encoding="utf-8"))
        connection.execute(
            "CREATE TABLE schema_migrations(version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO schema_migrations(version, checksum, applied_at) "
            "VALUES ('V007__obm_fundamentals.sql', 'test', '2026-02-25T00:00:00Z')"
        )
        connection.executemany(
            "INSERT INTO companies(ticker, market, name, sector, currency) VALUES (?, 'B3', ?, 'Industrial', 'BRL')",
            [("TEST3", "Empresa 3"), ("TEST4", "Empresa 4")],
        )
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', 'https://api.obm.com.br/v1/equities/TEST3/statements', '2026-02-25T00:00:00Z', 'test')"
        )
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', 'https://api.obm.com.br/v1/equities/TEST3/prices', '2026-02-28T00:00:00Z', 'price')"
        )
        connection.execute("UPDATE companies SET source_id = 1")
        connection.executemany(
            """INSERT INTO financial_periods(company_id, period_start, period_end,
                statement_type, scope, published_at, revision, source_id)
               VALUES (?, '2025-01-01', '2025-12-31', 'DRE', 'consolidated', '2026-02-25', 1, 1)""",
            [(1,), (2,)],
        )
        connection.executemany(
            """INSERT INTO financial_items(period_id, account_code, account_name,
                amount, unit, currency, source_id)
               VALUES (?, '3.01', 'Receita', ?, 'BRL_THOUSANDS', 'BRL', 1)""",
            [(1, "100"), (2, "200")],
        )
        connection.executemany(
            """INSERT INTO analysis_runs(company_id, run_at, input_snapshot, model_version, status)
               VALUES (?, '2026-02-26T00:00:00Z', '{}', 'obm-indicators-v1', 'SUCCESS')""",
            [(1,), (2,)],
        )
        connection.executemany(
            """INSERT INTO indicators(company_id, period_id, indicator_code, value,
                formula_version, calculated_at, formula, unit, quality_flags, analysis_run_id)
               VALUES (?, ?, ?, ?, '1.0', '2026-02-26T00:00:00Z', 'test', ?, '[]', ?)""",
            [(1, 1, "NET_MARGIN", "0.10", "RATIO", 1),
             (1, 1, "NET_DEBT", "20", "BRL_THOUSANDS", 1),
             (2, 2, "NET_MARGIN", "0.20", "RATIO", 2)],
        )
        connection.execute(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (1, '2026-02-27', '60', '61', 'BRL', 2)"
        )
    return database


def test_watchlist_is_persistent_and_comparison_uses_same_interval(tmp_path):
    database = dashboard_database(tmp_path)
    add_to_watchlist(database, 1, "Acompanhar resultados")
    first = list_watchlist(database)
    assert len(first) == 1
    assert first[0]["note"] == "Acompanhar resultados"
    add_to_watchlist(database, 1, "Nova nota")
    assert list_watchlist(database)[0]["created_at"] == first[0]["created_at"]
    assert list_watchlist(database)[0]["note"] == "Nova nota"
    rows = compare_indicators(database, [1, 2], "2025-01-01", "2025-12-31", "consolidated")
    margins = {row["ticker"]: row["value"] for row in rows if row.get("indicator_code") == "NET_MARGIN"}
    assert margins == {"TEST3": "0.10", "TEST4": "0.20"}
    assert all(row["period_start"] == "2025-01-01" for row in rows)
    assert compare_indicators(database, [1, 2], "2025-10-01", "2025-12-31", "consolidated") == [
        {"ticker": "TEST3", "market": "B3", "period_end": "2025-12-31", "status": "SEM_DRE"},
        {"ticker": "TEST4", "market": "B3", "period_end": "2025-12-31", "status": "SEM_DRE"},
    ]
    remove_from_watchlist(database, 1)
    assert list_watchlist(database) == []


def test_streamlit_pages_render_local_data_and_saved_valuation(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    base = ScenarioParameters("base", Decimal("0"), Decimal("0.20"), Decimal("0.25"),
                              Decimal("0"), Decimal("0.05"), Decimal("0"),
                              Decimal("0.10"), Decimal("0"))
    scenarios = (
        ScenarioParameters("conservative", Decimal("-0.01"), base.ebit_margin,
                           base.tax_rate, base.depreciation_rate, base.capex_rate,
                           base.working_capital_rate, base.wacc, base.terminal_growth),
        base,
        ScenarioParameters("optimistic", Decimal("0.01"), base.ebit_margin,
                           base.tax_rate, base.depreciation_rate, base.capex_rate,
                           base.working_capital_rate, base.wacc, base.terminal_growth),
    )
    outcome = run_valuation(database, ValuationRequest(
        "TEST3", "B3", 1, date(2026, 3, 1), Decimal(1000), 2, scenarios,
        (Decimal("0.09"), Decimal("0.10"), Decimal("0.11")),
        (Decimal("-0.01"), Decimal("0"), Decimal("0.01")),
        "https://api.obm.com.br/v1/equities/TEST3/fundamentals",
    ))
    assert outcome.run_id > 0
    add_to_watchlist(database, 1, "Empresa em análise")

    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    app.text_input[0].input(str(database)).run()
    assert not app.exception and not app.error
    for section in ("Ativos", "Indicadores", "Valuation", "Watchlist", "Atualizações e logs"):
        app.radio[0].set_value(section).run()
        assert not app.exception and not app.error, section
    app.radio[0].set_value("Comparador").run()
    app.multiselect[0].set_value([1, 2]).run()
    assert not app.exception and not app.error
    assert app.dataframe

    app.radio[0].set_value("Valuation").run()
    for widget in app.text_input:
        if widget.label.startswith("Ações diluídas"):
            widget.input("1000")
        elif widget.label == "URI OBM da quantidade de ações diluídas":
            widget.input("https://api.obm.com.br/v1/equities/TEST3/fundamentals")
        elif widget.key and widget.key.endswith("revenue_growth"):
            widget.input("-1" if widget.key.startswith("conservative") else
                         "1" if widget.key.startswith("optimistic") else "0")
        elif widget.key and widget.key.endswith("ebit_margin"):
            widget.input("20")
        elif widget.key and widget.key.endswith("tax_rate"):
            widget.input("25")
        elif widget.key and widget.key.endswith("capex_rate"):
            widget.input("5")
        elif widget.key and widget.key.endswith(("depreciation_rate", "working_capital_rate",
                                                 "terminal_growth")):
            widget.input("0")
        elif widget.key and widget.key.endswith("wacc"):
            widget.input("10")
    next(button for button in app.button if button.label == "Calcular e registrar os cenários").click().run()
    assert not app.exception and not app.error
    assert any("Três cenários registrados" in message.value for message in app.success)
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM valuation_scenarios").fetchone()[0] == 6
