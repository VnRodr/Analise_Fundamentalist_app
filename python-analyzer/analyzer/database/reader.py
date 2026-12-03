"""Leitura de preços provenientes da OBM, preservando valores decimais."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class MarketPrice:
    date: date
    close: Decimal
    adjusted_close: Decimal | None
    high: Decimal | None
    currency: str
    source_uri: str
    collected_at: str


def list_market_prices(
    database: Path,
    ticker: str,
    market: str,
    start: date | None = None,
    end: date | None = None,
) -> list[MarketPrice]:
    """Retorna a observação OBM mais recente para cada pregão."""
    if start is not None and end is not None and start > end:
        raise ValueError("A data inicial deve ser anterior ou igual à data final")
    path = database.resolve(strict=True)
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        rows = connection.execute(
            """WITH ranked AS (
                   SELECT p.price_date, p.close, p.adjusted_close, p.high,
                          p.currency, s.source_uri, s.collected_at,
                          ROW_NUMBER() OVER (
                              PARTITION BY p.company_id, p.price_date
                              ORDER BY julianday(s.collected_at) DESC, s.id DESC, p.id DESC
                          ) AS position
                   FROM market_prices AS p
                   JOIN companies AS c ON c.id = p.company_id
                   JOIN data_sources AS cs ON cs.id = c.source_id
                   JOIN data_sources AS s ON s.id = p.source_id
                   WHERE c.ticker = ? AND c.market = ?
                     AND cs.provider = 'obm' AND s.provider = 'obm'
                     AND (? IS NULL OR p.price_date >= ?)
                     AND (? IS NULL OR p.price_date <= ?)
               )
               SELECT price_date, close, adjusted_close, high, currency,
                      source_uri, collected_at
               FROM ranked WHERE position = 1 ORDER BY price_date""",
            (ticker, market, str(start) if start else None, str(start) if start else None,
             str(end) if end else None, str(end) if end else None),
        ).fetchall()
    return [
        MarketPrice(date.fromisoformat(row["price_date"]), Decimal(row["close"]),
                    Decimal(row["adjusted_close"]) if row["adjusted_close"] is not None else None,
                    Decimal(row["high"]) if row["high"] is not None else None,
                    row["currency"], row["source_uri"], row["collected_at"])
        for row in rows
    ]
