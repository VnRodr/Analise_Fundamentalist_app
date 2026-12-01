from decimal import Decimal
from pathlib import Path
import sqlite3

from analyzer.database.reader import items_for_period, list_periods


MIGRATION = Path(__file__).resolve().parents[2] / "database/migrations/V001__initial.sql"


def test_reads_decimal_and_missing_value_without_turning_null_into_zero(tmp_path):
    database = tmp_path / "sample.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(MIGRATION.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency) VALUES (?, ?, ?, ?, ?)",
            ("DEMO3", "EXEMPLO", "Empresa Exemplo", "Industrial", "BRL"),
        )
        connection.execute(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) VALUES (?, ?, ?, ?)",
            ("obm", "https://api.obm.com.br/v1/equities/DEMO3/statements", "2025-01-01T00:00:00Z", "test"),
        )
        connection.execute(
            """INSERT INTO financial_periods(company_id, period_start, period_end,
               statement_type, scope, published_at, revision, source_id)
               VALUES (1, '2024-01-01', '2024-12-31', 'annual', 'consolidated', '2025-03-01', 1, 1)"""
        )
        connection.executemany(
            """INSERT INTO financial_items(period_id, account_code, account_name,
               amount, unit, currency, source_id, missing_flag) VALUES (1, ?, ?, ?, 'BRL', 'BRL', 1, ?)""",
            [
                ("REVENUE", "Receita", "1000.25", 0),
                ("CAPEX", "Investimento", None, 1),
            ],
        )

    periods = list_periods(database, "DEMO3", "EXEMPLO")
    assert len(periods) == 1
    assert periods[0].revision == 1
    items = {item.account_code: item for item in items_for_period(database, periods[0].id)}
    assert items["REVENUE"].amount == Decimal("1000.25")
    assert items["CAPEX"].amount is None
    assert items["REVENUE"].source_uri == "https://api.obm.com.br/v1/equities/DEMO3/statements"
