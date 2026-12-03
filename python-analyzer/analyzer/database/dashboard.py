"""Consultas locais das telas de preços e fundamentos OBM."""

import sqlite3
from contextlib import closing
from pathlib import Path


def _connect(database: Path) -> sqlite3.Connection:
    path = database.resolve(strict=True)
    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _rows(connection: sqlite3.Connection, query: str, parameters: tuple = ()) -> list[dict]:
    return [dict(row) for row in connection.execute(query, parameters)]


def overview(database: Path) -> dict:
    with closing(_connect(database)) as connection:
        return {
            "companies": connection.execute(
                "SELECT COUNT(*) FROM companies c JOIN data_sources s ON s.id=c.source_id "
                "WHERE s.provider='obm'"
            ).fetchone()[0],
            "fundamentals": connection.execute(
                "SELECT COUNT(*) FROM obm_fundamentals f "
                "JOIN data_sources s ON s.id=f.source_id WHERE s.provider='obm'"
            ).fetchone()[0],
            "prices": connection.execute(
                "SELECT COUNT(DISTINCT p.company_id || ':' || p.price_date) "
                "FROM market_prices p JOIN data_sources s ON s.id=p.source_id "
                "JOIN companies c ON c.id=p.company_id "
                "JOIN data_sources cs ON cs.id=c.source_id "
                "WHERE s.provider='obm' AND cs.provider='obm'"
            ).fetchone()[0],
            "last_import": dict(row) if (row := connection.execute(
                "SELECT l.status, l.finished_at, l.error_message FROM import_logs l "
                "LEFT JOIN data_sources s ON s.id=l.source_id "
                "WHERE s.provider='obm' OR l.request_uri LIKE 'https://api.obm.com.br/%' "
                "ORDER BY l.id DESC LIMIT 1"
            ).fetchone()) else None,
        }


def list_companies(database: Path) -> list[dict]:
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     "SELECT c.id, c.ticker, c.market, c.name, c.sector, c.currency, c.asset_type "
                     "FROM companies c JOIN data_sources s ON s.id=c.source_id "
                     "WHERE s.provider='obm' ORDER BY c.ticker, c.market")


def list_obm_fundamentals(database: Path, company_id: int) -> list[dict]:
    """Última observação por métrica e período, com proveniência."""
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     """WITH ranked AS (
                            SELECT f.metric_code, f.fiscal_period, f.value,
                                   f.upstream_source_code, f.reference_date,
                                   s.source_uri, s.collected_at, s.checksum,
                                   ROW_NUMBER() OVER (
                                       PARTITION BY f.metric_code, f.fiscal_period
                                       ORDER BY s.collected_at DESC, s.id DESC
                                   ) AS position
                            FROM obm_fundamentals f
                            JOIN data_sources s ON s.id = f.source_id
                            WHERE f.company_id = ? AND s.provider = 'obm'
                        )
                        SELECT metric_code, fiscal_period, value, upstream_source_code,
                               reference_date, source_uri, collected_at, checksum
                        FROM ranked WHERE position = 1
                        ORDER BY fiscal_period DESC, metric_code""",
                     (company_id,))


def import_logs(database: Path, limit: int = 100) -> list[dict]:
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     """SELECT l.id, l.started_at, l.finished_at, l.status,
                               l.records_count, l.error_message, l.request_uri,
                               s.provider, s.source_uri
                        FROM import_logs AS l LEFT JOIN data_sources AS s ON s.id = l.source_id
                        WHERE s.provider = 'obm' OR l.request_uri LIKE 'https://api.obm.com.br/%'
                        ORDER BY l.id DESC LIMIT ?""",
                     (limit,))
