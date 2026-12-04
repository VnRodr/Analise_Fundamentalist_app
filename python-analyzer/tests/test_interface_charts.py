"""Confere as bases e cores usadas nos gráficos da interface."""

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from analyzer.analytics.price_statistics import percentage_change, summarize_prices
from analyzer.database.reader import MarketPrice


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "interface"))
from chart_specs import NEGATIVE, POSITIVE, annual_comparison_spec, price_history_spec  # noqa: E402


def quote(day: str, close: str, adjusted: str | None, high: str | None) -> MarketPrice:
    return MarketPrice(date.fromisoformat(day), Decimal(close),
                       Decimal(adjusted) if adjusted else None,
                       Decimal(high) if high else None,
                       "BRL", "https://api.obm.com.br/test", "2026-12-01")


def test_price_chart_keeps_bases_separate_and_uses_direction_colors():
    prices = [quote("2025-01-02", "10", "9", "11"),
              quote("2026-01-02", "8", None, "9")]
    raw = price_history_spec(prices, adjusted=False)
    adjusted = price_history_spec(prices, adjusted=True)
    assert raw["series"][0]["data"] == [["2025-01-02", 10.0], ["2026-01-02", 8.0]]
    assert raw["series"][0]["lineStyle"]["color"] == NEGATIVE
    assert raw["series"][0]["name"] == "Fechamento bruto"
    assert raw["xAxis"]["axisLabel"]["fontSize"] >= 15
    assert raw["yAxis"]["name"] == "Preço (BRL)"
    assert raw["tooltip"]["textStyle"]["fontSize"] >= 15
    assert adjusted["series"][0]["data"] == [["2025-01-02", 9.0], ["2026-01-02", None]]
    assert adjusted["series"][0]["connectNulls"] is False
    rising = price_history_spec([quote("2025-01-02", "8", None, "9"),
                                 quote("2026-01-02", "10", None, "11")], adjusted=False)
    assert rising["series"][0]["lineStyle"]["color"] == POSITIVE
    json.dumps(raw)


def test_annual_chart_and_percent_change_leave_missing_values_missing():
    prices = [quote("2025-01-02", "10", "9", "11"),
              quote("2026-01-02", "12", "11", None)]
    annual = annual_comparison_spec(summarize_prices(prices, "year"))
    assert annual["xAxis"]["data"] == ["2025", "2026"]
    assert [series["name"] for series in annual["series"]] == [
        "Média dos fechamentos", "Maior fechamento", "Maior máxima diária",
    ]
    assert annual["legend"]["textStyle"]["fontSize"] >= 15
    assert annual["series"][2]["data"] == [11.0, None]
    assert percentage_change(Decimal("10"), Decimal("12")) == Decimal("20")
    assert percentage_change(Decimal("0"), Decimal("12")) is None
