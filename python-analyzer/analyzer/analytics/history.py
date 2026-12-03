"""Seleção de janelas históricas sem alterar os pregões observados."""

from datetime import date

from analyzer.database.reader import MarketPrice


def years_before(day: date, years: int) -> date:
    if not 1 <= years <= 10:
        raise ValueError("O intervalo deve ter de 1 a 10 anos")
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 de fevereiro em ano não bissexto
        return day.replace(year=day.year - years, day=28)


def select_history(prices: list[MarketPrice], years: int, end: date | None = None) -> list[MarketPrice]:
    if not prices:
        return []
    last = end or max(price.date for price in prices)
    first = years_before(last, years)
    return sorted((price for price in prices if first <= price.date <= last),
                  key=lambda price: price.date)


def missing_years(prices: list[MarketPrice], start: date, end: date) -> list[int]:
    present = {price.date.year for price in prices}
    return [year for year in range(start.year, end.year + 1) if year not in present]
