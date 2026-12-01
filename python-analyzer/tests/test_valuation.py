import json
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from analyzer.valuation.dcf import (
    DcfInputs, ScenarioParameters, calculate_dcf, sensitivity_grid,
)
from analyzer.valuation.service import ValuationRequest, run_valuation


MIGRATIONS = Path(__file__).resolve().parents[2] / "database/migrations"


def scenario(name="base", **changes):
    values = {
        "revenue_growth": Decimal("0"),
        "ebit_margin": Decimal("0.20"),
        "tax_rate": Decimal("0.25"),
        "depreciation_rate": Decimal("0"),
        "capex_rate": Decimal("0.05"),
        "working_capital_rate": Decimal("0"),
        "wacc": Decimal("0.10"),
        "terminal_growth": Decimal("0"),
    }
    values.update(changes)
    return ScenarioParameters(name, **values)


def request():
    return ValuationRequest(
        "TEST3", "B3", 1, date(2026, 3, 1), Decimal(1000), 2,
        (scenario("conservative", revenue_growth=Decimal("-0.01")),
         scenario("base"), scenario("optimistic", revenue_growth=Decimal("0.01"))),
        (Decimal("0.09"), Decimal("0.10"), Decimal("0.11")),
        (Decimal("-0.01"), Decimal("0"), Decimal("0.01")),
        "https://api.obm.com.br/v1/equities/TEST3/fundamentals",
    )


def valuation_database(tmp_path):
    database = tmp_path / "valuation.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        for migration in sorted(MIGRATIONS.glob("V*.sql")):
            connection.executescript(migration.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency) "
            "VALUES ('TEST3', 'B3', 'Empresa Teste', 'Industrial', 'BRL')"
        )
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', 'https://api.obm.com.br/v1/equities/TEST3/statements', '2026-02-25T00:00:00Z', 'check')"
        )
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', 'https://api.obm.com.br/v1/equities/TEST3/prices', '2026-03-01T00:00:00Z', 'price')"
        )
        connection.execute(
            """INSERT INTO financial_periods(company_id, period_start, period_end,
                statement_type, scope, published_at, revision, source_id)
               VALUES (1, '2025-01-01', '2025-12-31', 'DRE', 'consolidated', '2026-02-25', 1, 1)"""
        )
        connection.execute(
            """INSERT INTO financial_items(period_id, account_code, account_name,
                amount, unit, currency, source_id)
               VALUES (1, '3.01', 'Receita', '100', 'BRL_THOUSANDS', 'BRL', 1)"""
        )
        connection.execute(
            """INSERT INTO analysis_runs(company_id, run_at, input_snapshot, model_version, status)
               VALUES (1, '2026-02-25T00:00:00Z', '{}', 'obm-statement-indicators-v1', 'SUCCESS')"""
        )
        connection.execute(
            """INSERT INTO indicators(company_id, period_id, indicator_code, value,
                formula_version, calculated_at, formula, unit, quality_flags, analysis_run_id)
               VALUES (1, 1, 'NET_DEBT', '20', '1.0', '2026-02-25T00:00:00Z',
                       'debt-cash', 'BRL_THOUSANDS', '[]', 1)"""
        )
        connection.execute(
            """INSERT INTO market_prices(company_id, price_date, close, currency, source_id)
               VALUES (1, '2026-02-27', '60', 'BRL', 2)"""
        )
    return database


def test_dcf_matches_hand_calculation_and_margin_of_safety():
    inputs = DcfInputs(Decimal(100), Decimal(20), Decimal(1000),
                       "BRL_THOUSANDS", "BRL", 2, Decimal(60))
    result = calculate_dcf(inputs, scenario())
    assert [p.fcff for p in result.projections] == [Decimal(10), Decimal(10)]
    assert result.enterprise_value.quantize(Decimal("0.000001")) == Decimal("100.000000")
    assert result.equity_value.quantize(Decimal("0.000001")) == Decimal("80.000000")
    assert result.estimated_price.quantize(Decimal("0.000001")) == Decimal("80.000000")
    assert result.margin_of_safety.quantize(Decimal("0.000001")) == Decimal("0.250000")


def test_invalid_terminal_growth_and_nonpositive_terminal_fcff():
    inputs = DcfInputs(Decimal(100), Decimal(0), Decimal(1000),
                       "BRL_THOUSANDS", "BRL", 2)
    with pytest.raises(ValueError, match="menor que o WACC"):
        calculate_dcf(inputs, scenario(terminal_growth=Decimal("0.10")))
    negative = calculate_dcf(inputs, scenario(ebit_margin=Decimal("-0.10")))
    assert negative.estimated_price is None
    assert "NONPOSITIVE_TERMINAL_FCFF" in negative.quality_flags
    assert "NEGATIVE_EBIT" in negative.quality_flags
    with pytest.raises(ValueError, match="decimais finitos"):
        calculate_dcf(inputs, scenario(wacc=Decimal("NaN")))


def test_sensitivity_marks_invalid_cells_without_guessing_price():
    inputs = DcfInputs(Decimal(100), Decimal(20), Decimal(1000),
                       "BRL_THOUSANDS", "BRL", 2)
    cells = sensitivity_grid(inputs, scenario(),
                             (Decimal("0.05"), Decimal("0.10")),
                             (Decimal("0.05"), Decimal("0")))
    assert cells[0].estimated_price is None
    assert cells[-1].estimated_price.quantize(Decimal("0.01")) == Decimal("80.00")


def test_reinvestment_and_cash_tax_follow_projected_revenue():
    inputs = DcfInputs(Decimal(100), Decimal(0), Decimal(1000),
                       "BRL_THOUSANDS", "BRL", 1)
    result = calculate_dcf(inputs, scenario(
        revenue_growth=Decimal("0.10"), depreciation_rate=Decimal("0.02"),
        working_capital_rate=Decimal("0.10")))
    projection = result.projections[0]
    assert projection.revenue == Decimal("110.00")
    assert projection.cash_tax == Decimal("5.5000")
    assert projection.change_in_working_capital == Decimal("1.0000")
    assert projection.fcff == Decimal("12.2000")
    with pytest.raises(ValueError, match="ações diluídas"):
        calculate_dcf(DcfInputs(Decimal(100), Decimal(0), Decimal(0),
                                "BRL_THOUSANDS", "BRL", 1), scenario())


def test_valuation_persists_three_scenarios_quote_and_snapshot(tmp_path):
    database = valuation_database(tmp_path)
    outcome = run_valuation(database, request())
    assert len(outcome.results) == 3
    assert len(outcome.sensitivity) == 9
    assert outcome.results[1].estimated_price.quantize(Decimal("0.01")) == Decimal("80.00")
    assert outcome.source_snapshot["market_price"]["date"] == "2026-02-27"
    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT scenario, estimated_price, results_json, assumptions_json "
            "FROM valuation_scenarios WHERE analysis_run_id = ? ORDER BY id", (outcome.run_id,)
        ).fetchall()
        assert [row[0] for row in rows] == ["conservative", "base", "optimistic"]
        assert Decimal(rows[1][1]).quantize(Decimal("0.01")) == Decimal("80.00")
        assert len(json.loads(rows[1][2])["sensitivity"]) == 9
        assert json.loads(rows[1][3])["inputs"]["diluted_shares"] == "1000"
        snapshot = json.loads(connection.execute(
            "SELECT input_snapshot FROM analysis_runs WHERE id = ?", (outcome.run_id,)
        ).fetchone()[0])
        assert snapshot["revenue"]["checksum"] == "check"
        assert snapshot["net_debt"]["analysis_run_id"] == 1


def test_rejects_future_report_and_financial_sector_without_partial_run(tmp_path):
    database = valuation_database(tmp_path)
    future = request()
    future = ValuationRequest(future.ticker, future.market, future.period_id,
                              date(2026, 2, 1), future.diluted_shares, future.years,
                              future.scenarios, future.sensitivity_wacc,
                              future.sensitivity_terminal_growth,
                              future.diluted_shares_source)
    with pytest.raises(ValueError, match="publicada após"):
        run_valuation(database, future)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE companies SET sector = 'Bancos' WHERE id = 1")
    with pytest.raises(ValueError, match="não atende bancos"):
        run_valuation(database, request())
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM valuation_scenarios").fetchone()[0] == 0


def test_future_quote_is_not_used_for_margin_of_safety(tmp_path):
    database = valuation_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE market_prices SET price_date = '2026-03-02'")
    outcome = run_valuation(database, request())
    assert outcome.inputs.market_price is None
    assert outcome.results[1].margin_of_safety is None
    assert outcome.source_snapshot["market_price"] is None


def test_net_cash_quality_is_visible_in_valuation(tmp_path):
    database = valuation_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE indicators SET value = '-20', "
                           "quality_flags = '[\"NET_CASH_POSITION\"]' "
                           "WHERE indicator_code = 'NET_DEBT'")
    outcome = run_valuation(database, request())
    assert "NET_CASH_POSITION" in outcome.results[1].quality_flags
