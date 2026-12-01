"""Consultas locais usadas pelas telas, sem regras financeiras de cálculo."""

import json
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
            "periods": connection.execute(
                "SELECT COUNT(*) FROM financial_periods p JOIN data_sources s ON s.id=p.source_id WHERE s.provider='obm'"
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
                     "WHERE s.provider='obm' ORDER BY ticker, market")


def list_periods(database: Path, company_id: int) -> list[dict]:
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     """SELECT p.id, p.period_start, p.period_end, p.statement_type,
                               p.scope, p.published_at, p.revision, s.source_uri,
                               s.checksum, s.collected_at
                        FROM financial_periods AS p JOIN data_sources AS s ON s.id = p.source_id
                        WHERE p.company_id = ? AND s.provider = 'obm'
                        ORDER BY p.period_end DESC, p.period_start ASC,
                                 p.published_at DESC, p.revision DESC, p.statement_type""",
                     (company_id,))


def list_items(database: Path, period_id: int) -> list[dict]:
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     """SELECT i.account_code, i.account_name, i.amount, i.unit,
                               i.currency, i.missing_flag, s.source_uri
                        FROM financial_items AS i JOIN data_sources AS s ON s.id = i.source_id
                        WHERE i.period_id = ? AND s.provider = 'obm' ORDER BY i.account_code""",
                     (period_id,))


def list_obm_fundamentals(database: Path, company_id: int) -> list[dict]:
    """Última observação OBM por métrica e período, com proveniência."""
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


def indicator_runs(database: Path, company_id: int) -> list[dict]:
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     """SELECT DISTINCT r.id, r.run_at, r.model_version,
                               p.period_start, p.period_end, p.scope,
                               p.published_at, p.revision, p.id AS period_id
                        FROM analysis_runs AS r JOIN indicators AS i ON i.analysis_run_id = r.id
                        JOIN financial_periods AS p ON p.id = i.period_id
                        JOIN data_sources AS s ON s.id = p.source_id
                        WHERE r.company_id = ? AND s.provider = 'obm' ORDER BY r.id DESC""",
                     (company_id,))


def indicators_for_run(database: Path, run_id: int) -> list[dict]:
    with closing(_connect(database)) as connection:
        rows = _rows(connection,
                     """SELECT indicator_code, value, unit, formula, formula_version,
                               quality_flags, calculated_at
                        FROM indicators WHERE analysis_run_id = ? ORDER BY id""",
                     (run_id,))
    for row in rows:
        row["quality_flags"] = json.loads(row["quality_flags"] or "[]")
    return rows


def analysis_snapshot(database: Path, run_id: int) -> dict:
    with closing(_connect(database)) as connection:
        row = connection.execute(
            "SELECT input_snapshot FROM analysis_runs WHERE id = ?", (run_id,)
        ).fetchone()
    return json.loads(row[0]) if row else {}


def valuation_runs(database: Path, company_id: int) -> list[dict]:
    with closing(_connect(database)) as connection:
        return _rows(connection,
                     """SELECT DISTINCT r.id, r.run_at, v.as_of_date, v.model_version
                        FROM analysis_runs AS r JOIN valuation_scenarios AS v ON v.analysis_run_id = r.id
                        WHERE r.company_id = ? AND EXISTS (
                            SELECT 1 FROM financial_periods p
                            JOIN data_sources s ON s.id = p.source_id
                            WHERE p.id = json_extract(r.input_snapshot, '$.period_id')
                              AND s.provider = 'obm'
                        ) ORDER BY r.id DESC LIMIT 30""",
                     (company_id,))


def valuations_for_run(database: Path, run_id: int) -> list[dict]:
    with closing(_connect(database)) as connection:
        rows = _rows(connection,
                     """SELECT scenario, as_of_date, estimated_price, assumptions_json,
                               results_json, quality_flags, model_version
                        FROM valuation_scenarios WHERE analysis_run_id = ? ORDER BY id""",
                     (run_id,))
    for row in rows:
        row["assumptions"] = json.loads(row.pop("assumptions_json"))
        row["results"] = json.loads(row.pop("results_json")) if row["results_json"] else {}
        row["quality_flags"] = json.loads(row["quality_flags"] or "[]")
    return rows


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


def compare_indicators(database: Path, company_ids: list[int], period_start: str,
                       period_end: str, scope: str) -> list[dict]:
    """Retorna indicadores do mesmo intervalo e escopo, com ausências explícitas."""
    with closing(_connect(database)) as connection:
        result = []
        for company_id in company_ids:
            company = connection.execute(
                "SELECT ticker, market FROM companies WHERE id = ?", (company_id,)
            ).fetchone()
            if company is None:
                continue
            period = connection.execute(
                """SELECT p.id, p.period_start, p.period_end, p.published_at, p.revision
                   FROM financial_periods p JOIN data_sources s ON s.id = p.source_id
                   WHERE p.company_id = ? AND p.statement_type = 'DRE' AND s.provider = 'obm'
                     AND p.period_start = ? AND p.period_end = ? AND p.scope = ?
                   ORDER BY p.published_at DESC, p.revision DESC, p.id DESC LIMIT 1""",
                (company_id, period_start, period_end, scope),
            ).fetchone()
            if period is None:
                result.append({"ticker": company["ticker"], "market": company["market"],
                               "period_end": period_end, "status": "SEM_DRE"})
                continue
            run = connection.execute(
                """SELECT MAX(analysis_run_id) FROM indicators
                   WHERE company_id = ? AND period_id = ? AND analysis_run_id IS NOT NULL""",
                (company_id, period["id"]),
            ).fetchone()[0]
            if run is None:
                result.append({"ticker": company["ticker"], "market": company["market"],
                               "period_end": period_end, "status": "SEM_INDICADORES"})
                continue
            for row in connection.execute(
                """SELECT indicator_code, value, unit, formula_version, quality_flags
                   FROM indicators WHERE analysis_run_id = ? ORDER BY indicator_code""",
                (run,),
            ):
                result.append({"ticker": company["ticker"], "market": company["market"],
                               "period_start": period["period_start"], "period_end": period_end,
                               "published_at": period["published_at"], "revision": period["revision"],
                               "indicator_code": row["indicator_code"], "value": row["value"],
                               "unit": row["unit"], "formula_version": row["formula_version"],
                               "quality_flags": json.loads(row["quality_flags"] or "[]"),
                               "status": "OK" if row["value"] is not None else "AUSENTE"})
        return result
