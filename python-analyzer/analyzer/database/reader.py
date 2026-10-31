"""Consulta dados preservando decimais e ausência de valores."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class FinancialPeriod:
    id: int
    ticker: str
    market: str
    start: str
    end: str
    statement_type: str
    scope: str
    published_at: str
    revision: int


@dataclass(frozen=True)
class FinancialItem:
    account_code: str
    account_name: str
    amount: Decimal | None
    unit: str
    currency: str
    source_uri: str


def _connect(database: Path) -> sqlite3.Connection:
    database = database.resolve(strict=True)
    connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def list_periods(database: Path, ticker: str, market: str) -> list[FinancialPeriod]:
    with closing(_connect(database)) as connection:
        rows = connection.execute(
            """SELECT p.id, c.ticker, c.market, p.period_start, p.period_end,
                      p.statement_type, p.scope, p.published_at, p.revision
               FROM financial_periods AS p
               JOIN companies AS c ON c.id = p.company_id
               WHERE c.ticker = ? AND c.market = ?
               ORDER BY p.period_end DESC, p.published_at DESC, p.revision DESC""",
            (ticker, market),
        ).fetchall()
    return [
        FinancialPeriod(
            row["id"], row["ticker"], row["market"], row["period_start"],
            row["period_end"], row["statement_type"], row["scope"],
            row["published_at"], row["revision"],
        )
        for row in rows
    ]


def items_for_period(database: Path, period_id: int) -> list[FinancialItem]:
    with closing(_connect(database)) as connection:
        rows = connection.execute(
            """SELECT i.account_code, i.account_name, i.amount, i.unit,
                      i.currency, s.source_uri
               FROM financial_items AS i
               JOIN data_sources AS s ON s.id = i.source_id
               WHERE i.period_id = ?
               ORDER BY i.account_code""",
            (period_id,),
        ).fetchall()
    return [
        FinancialItem(
            row["account_code"], row["account_name"],
            Decimal(row["amount"]) if row["amount"] is not None else None,
            row["unit"], row["currency"], row["source_uri"],
        )
        for row in rows
    ]
