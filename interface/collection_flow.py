"""Coordena as etapas de coleta pelos comandos Java existentes."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from time import sleep

import collector_bridge


STAGE_INTERVAL_SECONDS = 6.5
Progress = Callable[[str, str], None]


@dataclass(frozen=True)
class CollectionResult:
    ticker: str
    asset_type: str
    prices: str | None = None
    fundamentals: str | None = None
    failed_stage: str | None = None
    error: str | None = None

    @property
    def complete(self) -> bool:
        return (self.failed_stage is None and self.prices is not None
                and (self.asset_type != "equities" or self.fundamentals is not None))


def _notify(progress: Progress | None, stage: str, state: str) -> None:
    if progress is not None:
        progress(stage, state)


def _fundamental_stage(database: Path, ticker: str, prices: str,
                       progress: Progress | None) -> CollectionResult:
    _notify(progress, "fundamentals", "running")
    # Cada comando abre um cliente Java. Mantém o intervalo entre os processos.
    sleep(STAGE_INTERVAL_SECONDS)
    try:
        fundamentals = collector_bridge.collect_fundamentals(database, ticker)
    except collector_bridge.CollectorError as error:
        _notify(progress, "fundamentals", "error")
        return CollectionResult(ticker, "equities", prices=prices,
                                failed_stage="fundamentals", error=str(error))
    _notify(progress, "fundamentals", "complete")
    return CollectionResult(ticker, "equities", prices=prices, fundamentals=fundamentals)


def collect_asset(database: Path, ticker: str, asset_type: str, start: date, end: date,
                  *, progress: Progress | None = None) -> CollectionResult:
    if asset_type not in {"equities", "bdrs", "fiis", "etfs"}:
        raise collector_bridge.CollectorError("Classe de ativo inválida para coleta.")
    _notify(progress, "prices", "running")
    try:
        prices = collector_bridge.collect_prices(database, ticker, start, end)
    except collector_bridge.CollectorError as error:
        _notify(progress, "prices", "error")
        return CollectionResult(ticker, asset_type, failed_stage="prices", error=str(error))
    _notify(progress, "prices", "complete")
    if asset_type == "equities":
        return _fundamental_stage(database, ticker, prices, progress)
    return CollectionResult(ticker, asset_type, prices=prices)


def retry_fundamentals(database: Path, previous: CollectionResult,
                       *, progress: Progress | None = None) -> CollectionResult:
    if (previous.asset_type != "equities" or previous.failed_stage != "fundamentals"
            or previous.prices is None):
        raise collector_bridge.CollectorError("Não há uma etapa de fundamentos pendente.")
    return _fundamental_stage(database, previous.ticker, previous.prices, progress)
