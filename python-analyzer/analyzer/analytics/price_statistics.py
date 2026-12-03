"""Estatísticas de fechamentos e máximas para cotações diárias."""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from analyzer.database.reader import MarketPrice

Grouping = Literal["latest", "day", "week", "month", "year", "all"]


def percentage_change(first: Decimal, last: Decimal) -> Decimal | None:
    """Variação percentual entre dois fechamentos positivos."""
    if first <= 0:
        return None
    return (last - first) / first * 100


@dataclass(frozen=True)
class PriceSummary:
    period_start: date
    period_end: date
    trading_days: int
    average_close: Decimal
    maximum_close: Decimal
    maximum_high: Decimal | None
    maximum_high_date: date | None
    currency: str


def _bounds(day: date, grouping: Grouping) -> tuple[date, date]:
    if grouping in ("latest", "day"):
        return day, day
    if grouping == "week":
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if grouping == "month":
        return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])
    if grouping == "year":
        return date(day.year, 1, 1), date(day.year, 12, 31)
    raise ValueError("Agrupamento inválido")


def summarize_prices(prices: list[MarketPrice], grouping: Grouping) -> list[PriceSummary]:
    """Calcula média dos fechamentos e maior máxima de cada período.

    A máxima fica ausente se algum pregão do período não tiver o campo `high`.
    """
    if grouping not in ("latest", "day", "week", "month", "year", "all"):
        raise ValueError("Agrupamento inválido")
    if not prices:
        return []
    prices = sorted(prices, key=lambda price: price.date)
    if len({price.date for price in prices}) != len(prices):
        raise ValueError("Há mais de uma cotação para o mesmo pregão")
    if grouping == "latest":
        prices = prices[-1:]
    currencies = {price.currency for price in prices}
    if len(currencies) != 1:
        raise ValueError("Não é possível agregar cotações de moedas diferentes")

    groups: dict[tuple[date, date], list[MarketPrice]] = {}
    for price in prices:
        bounds = (prices[0].date, prices[-1].date) if grouping == "all" else _bounds(price.date, grouping)
        groups.setdefault(bounds, []).append(price)

    result = []
    for (period_start, period_end), days in groups.items():
        max_high_day = max(days, key=lambda price: price.high) if all(
            price.high is not None for price in days
        ) else None
        result.append(PriceSummary(
            period_start, period_end, len(days),
            sum((price.close for price in days), Decimal(0)) / len(days),
            max(price.close for price in days),
            max_high_day.high if max_high_day else None,
            max_high_day.date if max_high_day else None,
            days[0].currency,
        ))
    return result
