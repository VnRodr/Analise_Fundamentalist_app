"""Leitura das entradas observadas e persistência dos cenários DCF."""

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal

from analyzer.valuation.dcf import DcfInputs, DcfResult, ScenarioParameters, SensitivityCell, MODEL_VERSION


@dataclass(frozen=True)
class ObservedInputs:
    base_revenue: Decimal
    net_debt: Decimal
    amount_unit: str
    currency: str
    market_price: Decimal | None


def load_observed_inputs(
    connection: sqlite3.Connection, ticker: str, market: str, period_id: int, as_of_date: str,
) -> tuple[ObservedInputs, dict]:
    row = connection.execute(
        """SELECT c.id AS company_id, c.sector, c.currency AS company_currency,
                  p.period_start, p.period_end, p.scope, p.published_at, p.revision,
                  i.amount AS revenue, i.unit, i.currency, i.source_id,
                  s.source_uri, s.checksum, s.collected_at
           FROM financial_periods AS p JOIN companies AS c ON c.id = p.company_id
           JOIN financial_items AS i ON i.period_id = p.id AND i.account_code = '3.01'
           JOIN data_sources AS s ON s.id = i.source_id
           WHERE p.id = ? AND p.statement_type = 'DRE' AND c.ticker = ? AND c.market = ?
             AND s.provider = 'obm' AND c.asset_type = 'equities'""",
        (period_id, ticker, market),
    ).fetchone()
    if row is None or row["revenue"] is None:
        raise ValueError("DRE e receita-base 3.01 devem estar disponíveis")
    if row["period_end"] > as_of_date or row["published_at"] > as_of_date:
        raise ValueError("Demonstração foi publicada após a data de referência")
    sector = row["sector"].casefold()
    if any(term in sector for term in ("banco", "bank", "segur", "insur", "financ")):
        raise ValueError("Este DCF de firma não atende bancos e seguradoras")
    if row["currency"] != row["company_currency"]:
        raise ValueError("Moeda da receita difere da moeda cadastrada para a empresa")
    indicator = connection.execute(
        """SELECT i.value, i.unit, i.quality_flags, i.formula, i.formula_version,
                  i.analysis_run_id, r.input_snapshot
           FROM indicators AS i JOIN analysis_runs AS r ON r.id = i.analysis_run_id
           WHERE i.company_id = ? AND i.period_id = ? AND i.indicator_code = 'NET_DEBT'
           ORDER BY i.analysis_run_id DESC, i.id DESC LIMIT 1""",
        (row["company_id"], period_id),
    ).fetchone()
    if indicator is None or indicator["value"] is None:
        raise ValueError("Calcule primeiro a dívida líquida para esta DRE")
    if indicator["unit"] != row["unit"]:
        raise ValueError("Unidade da dívida líquida difere da receita-base")
    price = connection.execute(
        """SELECT p.price_date, p.close, p.currency, s.source_uri,
                  s.checksum, s.collected_at
           FROM market_prices AS p JOIN data_sources AS s ON s.id = p.source_id
           WHERE p.company_id = ? AND p.price_date <= ? AND p.currency = ?
             AND s.provider = 'obm'
           ORDER BY p.price_date DESC, julianday(s.collected_at) DESC, s.id DESC, p.id DESC
           LIMIT 1""",
        (row["company_id"], as_of_date, row["currency"]),
    ).fetchone()
    inputs = ObservedInputs(
        Decimal(row["revenue"]), Decimal(indicator["value"]),
        row["unit"], row["currency"],
        Decimal(price["close"]) if price is not None else None,
    )
    snapshot = {
        "company_id": row["company_id"], "ticker": ticker, "market": market,
        "period_id": period_id, "period_start": row["period_start"],
        "period_end": row["period_end"], "scope": row["scope"],
        "published_at": row["published_at"], "revision": row["revision"],
        "revenue": {"amount": row["revenue"], "unit": row["unit"],
                    "currency": row["currency"], "source_id": row["source_id"],
                    "source_uri": row["source_uri"], "checksum": row["checksum"],
                    "collected_at": row["collected_at"]},
        "net_debt": {"value": indicator["value"], "unit": indicator["unit"],
                     "quality_flags": json.loads(indicator["quality_flags"] or "[]"),
                     "formula": indicator["formula"], "formula_version": indicator["formula_version"],
                     "analysis_run_id": indicator["analysis_run_id"],
                     "input_snapshot": json.loads(indicator["input_snapshot"])},
        "market_price": ({"date": price["price_date"], "close": price["close"],
                          "currency": price["currency"], "source_uri": price["source_uri"],
                          "checksum": price["checksum"], "collected_at": price["collected_at"]}
                         if price is not None else None),
    }
    return inputs, snapshot


def save_valuation(
    connection: sqlite3.Connection,
    company_id: int,
    as_of_date: str,
    snapshot: dict,
    inputs: DcfInputs,
    scenarios: tuple[ScenarioParameters, ...],
    results: tuple[DcfResult, ...],
    sensitivity: tuple[SensitivityCell, ...],
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    run = connection.execute(
        """INSERT INTO analysis_runs(company_id, run_at, input_snapshot, model_version, status)
           VALUES (?, ?, ?, ?, 'SUCCESS')""",
        (company_id, now, json.dumps(snapshot, ensure_ascii=False, sort_keys=True, default=str), MODEL_VERSION),
    )
    run_id = run.lastrowid
    for scenario, result in zip(scenarios, results, strict=True):
        assumptions = {"inputs": asdict(inputs), "scenario": asdict(scenario)}
        detail = asdict(result)
        if scenario.name == "base":
            detail["sensitivity"] = [asdict(cell) for cell in sensitivity]
        connection.execute(
            """INSERT INTO valuation_scenarios(company_id, as_of_date, method, scenario,
                assumptions_json, estimated_price, model_version, analysis_run_id,
                calculated_at, results_json, quality_flags)
               VALUES (?, ?, 'DCF_FCFF', ?, ?, ?, ?, ?, ?, ?, ?)""",
            (company_id, as_of_date, scenario.name,
             json.dumps(assumptions, default=str, sort_keys=True),
             str(result.estimated_price) if result.estimated_price is not None else None,
             MODEL_VERSION, run_id, now, json.dumps(detail, default=str, sort_keys=True),
             json.dumps(result.quality_flags)),
        )
    return run_id
