from datetime import date
from decimal import Decimal
from pathlib import Path
import sqlite3

import pytest

from analyzer.analytics.price_statistics import summarize_prices, twelve_month_change
from analyzer.database.reader import MarketPrice, list_market_prices


SCHEMA = (Path(__file__).resolve().parents[2] / "java-collector/src/main/resources/schema.sql")


def sample_price(day: str, close: str, high: str | None, currency: str = "BRL") -> MarketPrice:
    return MarketPrice(date.fromisoformat(day), Decimal(close), None,
                       Decimal(high) if high is not None else None,
                       currency, "https://api.obm.com.br/v1/equities/WEGE3/prices", "2026-01-01T00:00:00Z")


def test_reader_chooses_newest_snapshot_per_day_and_preserves_decimals(tmp_path):
    database = tmp_path / "prices.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA.read_text(encoding="utf-8"))
        connection.executemany(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) VALUES ('obm', ?, ?, ?)",
            [
                ("https://api.obm.com.br/v1/equities/WEGE3", "2026-01-05T11:00:00Z", "detail"),
                ("https://api.obm.com.br/v1/equities/WEGE3/prices?page=1", "2026-01-05T12:00:00Z", "old"),
                ("https://api.obm.com.br/v1/equities/WEGE3/prices?page=2", "2026-01-05T12:00:00.100Z", "new"),
            ],
        )
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
            "VALUES ('WEGE3', 'B3', 'WEG', 'Industrial', 'BRL', 'equities', 1)"
        )
        connection.executemany(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (1, ?, ?, ?, 'BRL', ?)",
            [
                ("2026-01-02", "10.00", "10.20", 2),
                ("2026-01-02", "11.001", "11.500", 3),
                ("2026-01-05", "12.00", None, 3),
            ],
        )

    prices = list_market_prices(database, "WEGE3", "B3", date(2026, 1, 2), date(2026, 1, 5))
    assert len(prices) == 2
    assert prices[0].close == Decimal("11.001")
    assert prices[0].high == Decimal("11.500")
    assert prices[0].source_uri == "https://api.obm.com.br/v1/equities/WEGE3/prices?page=2"
    assert prices[1].high is None
    assert list_market_prices(database, "WEGE3", "B3", end=date(2026, 1, 2)) == prices[:1]
    with pytest.raises(ValueError, match="data inicial"):
        list_market_prices(database, "WEGE3", "B3", date(2026, 1, 5), date(2026, 1, 2))


def test_week_and_month_use_each_trading_day_once_and_decimal_arithmetic():
    prices = [
        sample_price("2025-12-31", "10.01", "10.50"),
        sample_price("2026-01-01", "11.02", "11.40"),
        sample_price("2026-01-05", "12.03", "13.00"),
    ]
    weeks = summarize_prices(prices, "week")
    assert [(summary.period_start, summary.period_end) for summary in weeks] == [
        (date(2025, 12, 29), date(2026, 1, 4)),
        (date(2026, 1, 5), date(2026, 1, 11)),
    ]
    assert weeks[0].average_close == Decimal("10.515")
    assert weeks[0].maximum_close == Decimal("11.02")
    assert weeks[0].maximum_high == Decimal("11.40")
    assert weeks[0].maximum_high_date == date(2026, 1, 1)
    months = summarize_prices(prices, "month")
    assert [(summary.period_start, summary.trading_days) for summary in months] == [
        (date(2025, 12, 1), 1), (date(2026, 1, 1), 2)
    ]
    assert months[1].average_close == Decimal("11.525")
    assert summarize_prices(prices, "latest")[0].average_close == Decimal("12.03")


def test_missing_high_does_not_invent_period_maximum():
    prices = [sample_price("2026-01-02", "10", "11"), sample_price("2026-01-05", "12", None)]
    summary = summarize_prices(prices, "all")[0]
    assert summary.maximum_close == Decimal("12")
    assert summary.maximum_high is None
    assert summary.maximum_high_date is None
    assert summarize_prices(prices, "day")[0].maximum_high == Decimal("11")


def test_rejects_mixed_currencies_and_repeated_days():
    first = sample_price("2026-01-02", "10", "11")
    with pytest.raises(ValueError, match="moedas"):
        summarize_prices([first, sample_price("2026-01-05", "12", "13", "USD")], "month")
    with pytest.raises(ValueError, match="mais de uma cotação"):
        summarize_prices([first, first], "month")


def test_twelve_month_change_requires_coverage_and_uses_one_price_basis():
    older = MarketPrice(date(2025, 12, 3), Decimal("100"), Decimal("80"), None,
                        "BRL", "obm", "2025-12-03")
    latest = MarketPrice(date(2026, 12, 2), Decimal("110"), Decimal("100"), None,
                         "BRL", "obm", "2026-12-02")
    change = twelve_month_change([latest, older])
    assert change.percentage == Decimal("25.00")
    assert (change.start_date, change.end_date, change.basis) == (
        date(2025, 12, 3), date(2026, 12, 2), "adjusted",
    )
    assert twelve_month_change([older]) is None
    assert twelve_month_change([
        MarketPrice(date(2026, 1, 1), Decimal("100"), None, None, "BRL", "obm", "2026-01-01"),
        latest,
    ]) is None
    raw_change = twelve_month_change([
        older,
        MarketPrice(latest.date, latest.close, None, None, "BRL", "obm", "2026-12-02"),
    ])
    assert raw_change.percentage == Decimal("10.0")
    assert raw_change.basis == "raw"
    assert twelve_month_change([
        older,
        MarketPrice(latest.date, latest.close, None, None, "USD", "obm", "2026-12-02"),
    ]) is None
