import json
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from analyzer.calculations.service import run_indicators


MIGRATIONS = Path(__file__).resolve().parents[2] / "database/migrations"


def sample_database(tmp_path, include_indicator_migration=True):
    database = tmp_path / "indicators.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        migrations = ("V001__initial.sql", "V002__import_request_uri.sql", "V003__market_price_high.sql")
        if include_indicator_migration:
            migrations += ("V004__indicator_metadata.sql",)
        for migration in migrations:
            connection.executescript((MIGRATIONS / migration).read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency) "
            "VALUES ('TEST3', 'B3', 'Empresa Teste', 'Industrial', 'BRL')"
        )
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', 'https://api.obm.com.br/v1/equities/TEST3/statements', '2026-02-25T00:00:00Z', 'test')"
        )
        connection.executemany(
            """INSERT INTO financial_periods(company_id, period_start, period_end,
                statement_type, scope, published_at, revision, source_id)
               VALUES (1, ?, '2025-12-31', ?, 'consolidated', '2026-02-25', 1, 1)""",
            [
                ("2025-01-01", "DRE"),
                ("2025-12-31", "BPA"),
                ("2025-12-31", "BPP"),
                ("2025-01-01", "DFC_MI"),
            ],
        )
        connection.executemany(
            """INSERT INTO financial_items(period_id, account_code, account_name,
                amount, unit, currency, source_id)
               VALUES (?, ?, ?, ?, 'BRL_THOUSANDS', 'BRL', 1)""",
            [
                (1, "3.01", "Receita", "1000.00"),
                (1, "3.03", "Resultado Bruto", "400.00"),
                (1, "3.05", "Resultado Operacional", "300.00"),
                (1, "3.11", "Lucro Líquido", "100.00"),
                (2, "1.01.01", "Caixa", "80.00"),
                (3, "2.01.04", "Dívida Circulante", "30.00"),
                (3, "2.02.01", "Dívida Não Circulante", "70.00"),
                (4, "6.01", "Caixa Operacional", "200.00"),
                (4, "6.02.02", "Imobilizado", "-60.00"),
                (4, "6.02.03", "Intangível", "-20.00"),
            ],
        )
    return database


def test_calculates_five_indicators_and_persists_reproducible_inputs(tmp_path):
    database = sample_database(tmp_path)
    outcome = run_indicators(database, "TEST3")
    values = {result.code: result.value for result in outcome.results}
    assert values == {
        "GROSS_MARGIN": Decimal("0.4"),
        "OPERATING_MARGIN": Decimal("0.3"),
        "NET_MARGIN": Decimal("0.1"),
        "NET_DEBT": Decimal("20.00"),
        "FREE_CASH_FLOW": Decimal("120.00"),
    }
    assert all(result.quality_flags == () for result in outcome.results)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        rows = connection.execute(
            "SELECT indicator_code, value, formula, formula_version, unit, quality_flags, "
            "analysis_run_id FROM indicators ORDER BY id"
        ).fetchall()
        assert len(rows) == 5
        assert all(row[3] == "1.0" and row[6] == outcome.run_id for row in rows)
        assert rows[0][4] == "RATIO"
        assert rows[-1][4] == "BRL_THOUSANDS"
        assert all(json.loads(row[5]) == [] for row in rows)
        snapshot = json.loads(connection.execute(
            "SELECT input_snapshot FROM analysis_runs WHERE id = ?", (outcome.run_id,)
        ).fetchone()[0])
        assert snapshot["statements"]["DRE"]["accounts"]["3.01"]["amount"] == "1000.00"
        assert snapshot["statements"]["DRE"]["source_uri"] == "https://api.obm.com.br/v1/equities/TEST3/statements"
        assert snapshot["statements"]["DRE"]["source_checksum"] == "test"
        assert connection.execute("SELECT COUNT(*) FROM financial_items").fetchone()[0] == 10

    second = run_indicators(database, "TEST3")
    assert second.run_id != outcome.run_id
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0] == 2


def test_missing_and_noncomparable_inputs_are_null_with_quality_flags(tmp_path):
    database = sample_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE financial_items SET amount = NULL, missing_flag = 1 "
                           "WHERE period_id = 2 AND account_code = '1.01.01'")
        connection.execute("UPDATE financial_periods SET revision = 2 WHERE statement_type = 'DFC_MI'")
    results = {result.code: result for result in run_indicators(database, "TEST3").results}
    assert results["NET_DEBT"].value is None
    assert results["NET_DEBT"].quality_flags == ("MISSING_INPUT:BPA.1.01.01",)
    assert results["FREE_CASH_FLOW"].value is None
    assert results["FREE_CASH_FLOW"].quality_flags == ("REVISION_MISMATCH:DFC_MI",)
    assert results["NET_MARGIN"].value == Decimal("0.1")


def test_nonpositive_revenue_negative_income_and_incompatible_units(tmp_path):
    database = sample_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE financial_items SET amount = '-50.00' "
                           "WHERE period_id = 1 AND account_code = '3.11'")
        connection.execute("UPDATE financial_items SET unit = 'BRL' "
                           "WHERE period_id = 4 AND account_code = '6.02.03'")
    results = {result.code: result for result in run_indicators(database, "TEST3").results}
    assert results["NET_MARGIN"].value == Decimal("-0.05")
    assert results["NET_MARGIN"].quality_flags == ("NEGATIVE_NET_INCOME",)
    assert results["FREE_CASH_FLOW"].value is None
    assert results["FREE_CASH_FLOW"].quality_flags == ("UNIT_MISMATCH",)

    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE financial_items SET amount = '0' "
                           "WHERE period_id = 1 AND account_code = '3.01'")
    results = {result.code: result for result in run_indicators(database, "TEST3").results}
    assert results["NET_MARGIN"].value is None
    assert results["NET_MARGIN"].quality_flags == ("NONPOSITIVE_REVENUE",)


def test_invalid_capex_sign_and_net_cash_position(tmp_path):
    database = sample_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE financial_items SET amount = '5' "
                           "WHERE period_id = 4 AND account_code = '6.02.03'")
        connection.execute("UPDATE financial_items SET amount = '200' "
                           "WHERE period_id = 2 AND account_code = '1.01.01'")
    results = {result.code: result for result in run_indicators(database, "TEST3").results}
    assert results["FREE_CASH_FLOW"].value is None
    assert results["FREE_CASH_FLOW"].quality_flags == ("INVALID_CAPEX_SIGN",)
    assert results["NET_DEBT"].value == Decimal("-100.00")
    assert results["NET_DEBT"].quality_flags == ("NET_CASH_POSITION",)


def test_does_not_mix_statements_from_different_source_documents(tmp_path):
    database = sample_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', 'https://api.obm.com.br/v1/equities/TEST3/statements?version=other', '2026-02-25T00:00:00Z', 'other')"
        )
        connection.execute("UPDATE financial_periods SET source_id = 2 WHERE statement_type = 'BPP'")
    results = {result.code: result for result in run_indicators(database, "TEST3").results}
    assert results["NET_DEBT"].value is None
    assert results["NET_DEBT"].quality_flags == ("SOURCE_MISMATCH:BPP",)
    assert results["FREE_CASH_FLOW"].value == Decimal("120.00")


def test_does_not_mix_cash_flow_from_another_period(tmp_path):
    database = sample_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE financial_periods SET period_start = '2025-10-01' "
                           "WHERE statement_type = 'DFC_MI'")
    results = {result.code: result for result in run_indicators(database, "TEST3").results}
    assert results["FREE_CASH_FLOW"].value is None
    assert results["FREE_CASH_FLOW"].quality_flags == ("NON_COMPARABLE_PERIOD:DFC_MI",)


def test_write_failure_rolls_back_analysis_run(tmp_path):
    database = sample_database(tmp_path, include_indicator_migration=False)
    with pytest.raises(sqlite3.OperationalError, match="formula"):
        run_indicators(database, "TEST3")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM indicators").fetchone()[0] == 0
