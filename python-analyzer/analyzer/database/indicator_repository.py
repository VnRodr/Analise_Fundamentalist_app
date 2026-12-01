"""Acesso transacional aos demonstrativos e resultados derivados."""

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

from analyzer.calculations.indicators import Account, IndicatorResult, Statement, FORMULA_VERSION, MODEL_VERSION


def find_company_id(connection: sqlite3.Connection, ticker: str, market: str) -> int:
    row = connection.execute(
        "SELECT id FROM companies WHERE ticker = ? AND market = ?", (ticker, market)
    ).fetchone()
    if row is None:
        raise ValueError(f"Empresa não cadastrada: {ticker}/{market}")
    return row["id"]


def latest_dre(
    connection: sqlite3.Connection,
    company_id: int,
    scope: str,
    period_end: str | None,
    period_start: str | None,
    period_id: int | None = None,
) -> Statement:
    row = connection.execute(
        """SELECT p.*, s.source_uri, s.checksum AS source_checksum,
                  s.collected_at AS source_collected_at FROM financial_periods AS p
           JOIN data_sources AS s ON s.id = p.source_id
           WHERE p.company_id = ? AND p.statement_type = 'DRE' AND p.scope = ?
             AND s.provider = 'obm'
             AND (? IS NULL OR p.period_end = ?)
             AND (? IS NULL OR p.period_start = ?)
             AND (? IS NULL OR p.id = ?)
           ORDER BY p.period_end DESC, p.period_start ASC,
                    p.published_at DESC, p.revision DESC, p.id DESC LIMIT 1""",
        (company_id, scope, period_end, period_end, period_start, period_start,
         period_id, period_id),
    ).fetchone()
    if row is None:
        raise ValueError("Nenhuma DRE encontrada para o período e escopo informados")
    return _statement(connection, row)


def matching_statement(
    connection: sqlite3.Connection,
    company_id: int,
    statement_type: str,
    anchor: Statement,
    balance_sheet: bool = False,
) -> tuple[Statement | None, str | None]:
    start = anchor.end if balance_sheet else anchor.start
    row = connection.execute(
        """SELECT p.*, s.source_uri, s.checksum AS source_checksum,
                  s.collected_at AS source_collected_at FROM financial_periods AS p
           JOIN data_sources AS s ON s.id = p.source_id
           WHERE p.company_id = ? AND p.statement_type = ? AND p.scope = ?
             AND s.provider = 'obm'
             AND p.period_start = ? AND p.period_end = ?
             AND p.published_at = ? AND p.revision = ? AND s.source_uri = ?
           ORDER BY p.id DESC LIMIT 1""",
        (company_id, statement_type, anchor.scope, start, anchor.end,
         anchor.published_at, anchor.revision, anchor.source_uri),
    ).fetchone()
    if row is not None:
        return _statement(connection, row), None
    candidates = connection.execute(
        """SELECT p.period_start, p.published_at, p.revision, s.source_uri
           FROM financial_periods AS p JOIN data_sources AS s ON s.id = p.source_id
           WHERE p.company_id = ? AND p.statement_type = ? AND p.scope = ? AND p.period_end = ?
             AND s.provider = 'obm'""",
        (company_id, statement_type, anchor.scope, anchor.end),
    ).fetchall()
    if not candidates:
        return None, "MISSING_STATEMENT"
    if any(row["period_start"] == start and row["published_at"] == anchor.published_at
           and row["revision"] == anchor.revision for row in candidates):
        return None, "SOURCE_MISMATCH"
    if any(row["period_start"] == start and row["source_uri"] == anchor.source_uri
           for row in candidates):
        return None, "REVISION_MISMATCH"
    return None, "NON_COMPARABLE_PERIOD"


def _statement(connection: sqlite3.Connection, row: sqlite3.Row) -> Statement:
    accounts = {}
    for item in connection.execute(
        """SELECT i.account_code, i.amount, i.unit, i.currency,
                  i.source_id, s.source_uri, s.checksum AS source_checksum,
                  s.collected_at AS source_collected_at
           FROM financial_items AS i
           JOIN data_sources AS s ON s.id = i.source_id
           WHERE i.period_id = ? AND s.provider = 'obm'""",
        (row["id"],),
    ):
        accounts[item["account_code"]] = Account(
            Decimal(item["amount"]) if item["amount"] is not None else None,
            item["unit"], item["currency"], item["source_id"], item["source_uri"],
            item["source_checksum"], item["source_collected_at"],
        )
    return Statement(
        row["id"], row["period_start"], row["period_end"], row["statement_type"],
        row["scope"], row["published_at"], row["revision"],
        row["source_id"], row["source_uri"], row["source_checksum"],
        row["source_collected_at"], accounts,
    )


def save_results(
    connection: sqlite3.Connection,
    company_id: int,
    period_id: int,
    input_snapshot: dict,
    results: list[IndicatorResult],
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    cursor = connection.execute(
        """INSERT INTO analysis_runs(company_id, run_at, input_snapshot, model_version, status)
           VALUES (?, ?, ?, ?, 'SUCCESS')""",
        (company_id, now, json.dumps(input_snapshot, ensure_ascii=False, sort_keys=True), MODEL_VERSION),
    )
    run_id = cursor.lastrowid
    connection.executemany(
        """INSERT INTO indicators(company_id, period_id, indicator_code, value,
                                  formula_version, calculated_at, formula, unit,
                                  quality_flags, analysis_run_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (company_id, period_id, result.code,
             str(result.value) if result.value is not None else None,
             FORMULA_VERSION, now, result.formula, result.unit,
             json.dumps(result.quality_flags), run_id)
            for result in results
        ],
    )
    return run_id
