from datetime import date
from decimal import Decimal

from analyzer.analytics.fair_value import estimate_graham
from analyzer.database.reader import MarketPrice


def _price(day: str, close: str, currency: str = "BRL") -> MarketPrice:
    return MarketPrice(date.fromisoformat(day), Decimal(close), None, None,
                       currency, "obm", "2026-12-03")


def _ratio(code: str, value: str | None, period: str = "2026-09-30",
           reference: str | None = "2026-09-30") -> dict:
    return {"metric_code": code, "value": value, "fiscal_period": period,
            "reference_date": reference}


def test_graham_uses_matching_ratio_snapshot_and_decimal_prices():
    prices = [_price("2026-09-30", "30"), _price("2026-12-02", "25")]
    rows = [_ratio("pl_ratio", "10"), _ratio("p_vp", "1.5")]
    estimate = estimate_graham(prices, rows)
    assert estimate is not None
    assert estimate.earnings_per_share == Decimal("3")
    assert estimate.book_value_per_share == Decimal("20")
    assert estimate.fair_price == Decimal("1350").sqrt()
    assert estimate.difference_percent == (estimate.fair_price / Decimal("25") - 1) * 100
    assert estimate.reference_price_date == date(2026, 9, 30)


def test_graham_rejects_missing_stale_or_nonpositive_inputs():
    prices = [_price("2026-09-30", "30"), _price("2026-12-02", "25")]
    assert estimate_graham(prices, [_ratio("pl_ratio", "10")]) is None
    assert estimate_graham(prices, [_ratio("pl_ratio", "10"), _ratio("p_vp", "1", "2026-06-30")]) is None
    assert estimate_graham(prices, [_ratio("pl_ratio", "0"), _ratio("p_vp", "1")]) is None
    assert estimate_graham(prices, [_ratio("pl_ratio", "10"), _ratio("p_vp", "-1")]) is None
    assert estimate_graham([_price("2026-09-20", "30"), prices[-1]],
                           [_ratio("pl_ratio", "10"), _ratio("p_vp", "1")]) is None
    assert estimate_graham([_price("2026-09-30", "30", "USD"), prices[-1]],
                           [_ratio("pl_ratio", "10"), _ratio("p_vp", "1")]) is None
    assert estimate_graham(prices, [_ratio("pl_ratio", "10"), _ratio("p_vp", "1", "2026-09-30", "2026-10-01")]) is None
    assert estimate_graham(prices, [_ratio("pl_ratio", "10", "2026-09-30"),
                                   _ratio("p_vp", "1", "2026-09-30"),
                                   _ratio("pl_ratio", "8", "2026-12-01")]) is None
