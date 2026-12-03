from datetime import date
from decimal import Decimal

from analyzer.analytics.history import missing_years, select_history, years_before
from analyzer.database.reader import MarketPrice


def price(day: str) -> MarketPrice:
    return MarketPrice(date.fromisoformat(day), Decimal("10"), Decimal("9"),
                       Decimal("11"), "BRL", "https://api.obm.com.br/test", "2026-11-30")


def test_window_ends_at_latest_available_quote_and_can_shift_to_older_years():
    prices = [price("2013-01-02"), price("2016-01-04"), price("2020-12-30"),
              price("2025-12-30")]
    assert [item.date.year for item in select_history(prices, 10)] == [2016, 2020, 2025]
    assert [item.date.year for item in select_history(prices, 5, date(2020, 12, 31))] == [2016, 2020]
    assert missing_years(select_history(prices, 10), date(2015, 12, 30), date(2025, 12, 30)) == [
        2015, 2017, 2018, 2019, 2021, 2022, 2023, 2024,
    ]


def test_leap_day_uses_february_28_when_prior_year_has_no_day_29():
    assert years_before(date(2024, 2, 29), 5) == date(2019, 2, 28)
