from datetime import date
from decimal import Decimal

from analyzer.analytics.fair_value import analyze_graham, estimate_graham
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


def test_graham_prefers_published_values_and_does_not_require_a_quote():
    rows = [
        _ratio("eps_ltm", "3"), _ratio("book_value_per_share", "20"),
        _ratio("net_income_ltm", "1000"), _ratio("weighted_average_shares_ltm", "100"),
        _ratio("shareholders_equity", "2000"), _ratio("shares_outstanding", "200"),
    ]
    estimate = estimate_graham([], rows, currency="BRL")
    assert estimate is not None
    assert estimate.earnings_per_share == Decimal("3")
    assert estimate.book_value_per_share == Decimal("20")
    assert estimate.fair_price == Decimal("1350").sqrt()
    assert estimate.earnings_source == estimate.book_value_source == "published"
    assert estimate.reference_price is None
    assert estimate.difference_percent is None


def test_graham_calculates_lpa_and_vpa_from_financials_with_different_share_counts():
    prices = [_price("2026-12-02", "25")]
    rows = [
        _ratio("net_income_ltm", "300"), _ratio("weighted_average_shares_ltm", "100"),
        _ratio("shareholders_equity", "2400"), _ratio("shares_outstanding", "120"),
        _ratio("pl_ratio", None), _ratio("p_vp", None),
    ]
    estimate = estimate_graham(prices, rows)
    assert estimate is not None
    assert estimate.earnings_per_share == Decimal("3")
    assert estimate.book_value_per_share == Decimal("20")
    assert estimate.earnings_source == estimate.book_value_source == "financials"
    assert estimate.reference_price is None
    assert estimate.difference_percent == (estimate.fair_price / Decimal("25") - 1) * 100


def test_graham_can_calculate_one_missing_input_and_keep_the_published_input():
    rows = [
        _ratio("eps_ltm", None), _ratio("vpa", "20"),
        _ratio("net_income_ltm", "300"), _ratio("weighted_average_shares_ltm", "100"),
    ]
    estimate = estimate_graham([], rows, currency="BRL")
    assert estimate is not None
    assert estimate.earnings_source == "financials"
    assert estimate.book_value_source == "published"


def test_graham_does_not_use_closing_share_count_or_an_older_lpa():
    rows = [
        _ratio("net_income_ltm", "300"),
        _ratio("shares_outstanding", "120"), _ratio("vpa", "20"),
        _ratio("eps_ltm", "3", period="2026-06-30"),
    ]
    result = analyze_graham([], rows, currency="BRL")
    assert result.estimate is None
    assert result.reason == "missing_earnings"


def test_graham_explains_ltm_loss_when_pl_is_null():
    rows = [_ratio("pl_ratio", None), _ratio("p_vp", "0.49524758"),
            _ratio("net_income_ltm", "-8799000")]
    result = analyze_graham([_price("2026-09-30", "8.29")], rows)
    assert result.estimate is None
    assert result.reason == "nonpositive_earnings"
    assert result.fiscal_period == date(2026, 9, 30)
