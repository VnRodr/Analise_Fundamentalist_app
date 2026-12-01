"""Executa três cenários DCF sobre dados observados no SQLite."""

import sqlite3
from dataclasses import asdict, dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from analyzer.database.valuation_repository import ObservedInputs, load_observed_inputs, save_valuation
from analyzer.valuation.dcf import (
    SCENARIOS, DcfInputs, DcfResult, ScenarioParameters, SensitivityCell,
    calculate_dcf, sensitivity_grid, MODEL_VERSION,
)


@dataclass(frozen=True)
class ValuationRequest:
    ticker: str
    market: str
    period_id: int
    as_of_date: date
    diluted_shares: Decimal
    years: int
    scenarios: tuple[ScenarioParameters, ...]
    sensitivity_wacc: tuple[Decimal, ...]
    sensitivity_terminal_growth: tuple[Decimal, ...]
    diluted_shares_source: str


@dataclass(frozen=True)
class ValuationOutcome:
    run_id: int
    inputs: DcfInputs
    results: tuple[DcfResult, ...]
    sensitivity: tuple[SensitivityCell, ...]
    source_snapshot: dict


def preview_inputs(database: Path, ticker: str, market: str,
                   period_id: int, as_of_date: date) -> tuple[ObservedInputs, dict]:
    """Lê as entradas observadas antes de preencher o formulário DCF."""
    path = database.resolve(strict=True)
    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return load_observed_inputs(connection, ticker, market, period_id, as_of_date.isoformat())
    finally:
        connection.close()


def run_valuation(database: Path, request: ValuationRequest) -> ValuationOutcome:
    if tuple(scenario.name for scenario in request.scenarios) != SCENARIOS:
        raise ValueError("Informe os cenários conservative, base e optimistic nesta ordem")
    if request.period_id <= 0:
        raise ValueError("Período financeiro inválido")
    if not request.diluted_shares_source.strip() or len(request.diluted_shares_source) > 500:
        raise ValueError("Informe a fonte da quantidade de ações diluídas (até 500 caracteres)")
    shares_uri = urlparse(request.diluted_shares_source.strip())
    if (shares_uri.scheme != "https" or shares_uri.netloc != "api.obm.com.br"
            or not shares_uri.path.startswith("/v1/")):
        raise ValueError("A quantidade de ações diluídas deve ter uma URI da API OBM")
    database = database.resolve(strict=True)
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("BEGIN IMMEDIATE")
        observed, snapshot = load_observed_inputs(
            connection, request.ticker, request.market, request.period_id,
            request.as_of_date.isoformat(),
        )
        inputs = DcfInputs(observed.base_revenue, observed.net_debt,
                           request.diluted_shares, observed.amount_unit,
                           observed.currency, request.years, observed.market_price)
        source_flags = tuple(snapshot["net_debt"]["quality_flags"])
        results = tuple(
            replace(result, quality_flags=tuple(dict.fromkeys(source_flags + result.quality_flags)))
            for result in (calculate_dcf(inputs, scenario) for scenario in request.scenarios)
        )
        sensitivity = sensitivity_grid(
            inputs, request.scenarios[1], request.sensitivity_wacc,
            request.sensitivity_terminal_growth,
        )
        snapshot["model_input"] = {
            "model_version": MODEL_VERSION,
            "as_of_date": request.as_of_date.isoformat(),
            "diluted_shares": str(request.diluted_shares),
            "diluted_shares_source": request.diluted_shares_source.strip(),
            "years": request.years,
            "scenarios": [asdict(scenario) for scenario in request.scenarios],
            "sensitivity_wacc": [str(value) for value in request.sensitivity_wacc],
            "sensitivity_terminal_growth": [str(value) for value in request.sensitivity_terminal_growth],
        }
        run_id = save_valuation(connection, snapshot["company_id"],
                                request.as_of_date.isoformat(), snapshot, inputs,
                                request.scenarios, results, sensitivity)
        connection.commit()
        return ValuationOutcome(run_id, inputs, results, sensitivity, snapshot)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
