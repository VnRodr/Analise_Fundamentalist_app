"""Executa e registra indicadores para demonstrativos obtidos pela OBM."""

import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from analyzer.calculations.indicators import (
    INPUT_CODES, IndicatorResult, Statement, calculate_indicators,
)
from analyzer.database.indicator_repository import (
    find_company_id, latest_dre, matching_statement, save_results,
)


@dataclass(frozen=True)
class AnalysisOutcome:
    run_id: int
    anchor: Statement
    results: list[IndicatorResult]


def _snapshot(
    ticker: str,
    market: str,
    statements: dict[str, Statement | None],
    missing_reasons: dict[str, str],
) -> dict:
    sources = {}
    for statement_type, codes in INPUT_CODES.items():
        statement = statements[statement_type]
        if statement is None:
            sources[statement_type] = {"unavailable": missing_reasons[statement_type]}
            continue
        sources[statement_type] = {
            "period_id": statement.id,
            "period_start": statement.start,
            "period_end": statement.end,
            "scope": statement.scope,
            "published_at": statement.published_at,
            "revision": statement.revision,
            "source_id": statement.source_id,
            "source_uri": statement.source_uri,
            "source_checksum": statement.source_checksum,
            "source_collected_at": statement.source_collected_at,
            "accounts": {
                code: ({
                    "amount": str(account.amount) if account.amount is not None else None,
                    "unit": account.unit,
                    "currency": account.currency,
                    "source_id": account.source_id,
                    "source_uri": account.source_uri,
                    "source_checksum": account.source_checksum,
                    "source_collected_at": account.source_collected_at,
                } if (account := statement.accounts.get(code)) is not None else None)
                for code in codes
            },
        }
    return {"ticker": ticker, "market": market, "statements": sources}


def run_indicators(
    database: Path,
    ticker: str,
    market: str = "B3",
    scope: str = "consolidated",
    period_end: date | None = None,
    period_start: date | None = None,
    period_id: int | None = None,
) -> AnalysisOutcome:
    """Seleciona demonstrativos comparáveis e grava uma execução atômica."""
    if period_start is not None and period_end is not None and period_start > period_end:
        raise ValueError("A data inicial deve ser anterior ou igual à data final")
    if scope not in ("consolidated", "individual"):
        raise ValueError("Escopo inválido")
    database = database.resolve(strict=True)
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("BEGIN IMMEDIATE")
        company_id = find_company_id(connection, ticker, market)
        anchor = latest_dre(connection, company_id, scope,
                            str(period_end) if period_end else None,
                            str(period_start) if period_start else None, period_id)
        statements: dict[str, Statement | None] = {"DRE": anchor}
        missing_reasons = {}
        for statement_type in ("BPA", "BPP", "DFC_MI"):
            statement, reason = matching_statement(
                connection, company_id, statement_type, anchor,
                balance_sheet=statement_type in ("BPA", "BPP"),
            )
            statements[statement_type] = statement
            if reason:
                missing_reasons[statement_type] = reason
        results = calculate_indicators(statements, missing_reasons)
        run_id = save_results(connection, company_id, anchor.id,
                              _snapshot(ticker, market, statements, missing_reasons), results)
        connection.commit()
        return AnalysisOutcome(run_id, anchor, results)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
