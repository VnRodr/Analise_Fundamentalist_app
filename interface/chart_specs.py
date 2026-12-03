"""Configurações ECharts; valores Decimal viram números somente para renderização."""

from analyzer.analytics.price_statistics import PriceSummary
from analyzer.database.reader import MarketPrice


NEUTRAL = "#334155"
MUTED = "#94a3b8"
POSITIVE = "#15803d"
NEGATIVE = "#b91c1c"
GRID = "#e5e7eb"


def price_history_spec(prices: list[MarketPrice], adjusted: bool) -> dict:
    values = [(str(item.date), item.adjusted_close if adjusted else item.close) for item in prices]
    available = [value for _, value in values if value is not None]
    color = NEUTRAL
    if len(available) > 1:
        color = POSITIVE if available[-1] > available[0] else (
            NEGATIVE if available[-1] < available[0] else NEUTRAL)
    return {
        "backgroundColor": "transparent",
        "animation": False,
        "grid": {"top": 25, "right": 20, "bottom": 75, "left": 65},
        "tooltip": {"trigger": "axis"},
        "xAxis": {"type": "time", "axisLine": {"lineStyle": {"color": GRID}},
                  "axisLabel": {"color": "#64748b"}},
        "yAxis": {"type": "value", "scale": True,
                  "name": prices[0].currency if prices else "",
                  "splitLine": {"lineStyle": {"color": GRID}},
                  "axisLabel": {"color": "#64748b"}},
        "dataZoom": [{"type": "inside"}, {"type": "slider", "bottom": 18, "height": 22}],
        "series": [{"name": "Fechamento ajustado" if adjusted else "Fechamento bruto",
                    "type": "line", "showSymbol": False, "connectNulls": False,
                    "sampling": "lttb", "lineStyle": {"width": 2, "color": color},
                    "itemStyle": {"color": color},
                    "data": [[day, float(value) if value is not None else None]
                             for day, value in values]}],
    }


def annual_comparison_spec(summaries: list[PriceSummary]) -> dict:
    return {
        "backgroundColor": "transparent",
        "animation": False,
        "color": [MUTED, NEUTRAL, "#cbd5e1"],
        "grid": {"top": 45, "right": 20, "bottom": 45, "left": 65},
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "xAxis": {"type": "category", "data": [str(item.period_start.year) for item in summaries],
                  "axisLine": {"lineStyle": {"color": GRID}}},
        "yAxis": {"type": "value", "name": summaries[0].currency if summaries else "",
                  "splitLine": {"lineStyle": {"color": GRID}}},
        "series": [
            {"name": "Média", "type": "bar",
             "data": [float(item.average_close) for item in summaries]},
            {"name": "Maior fechamento", "type": "bar",
             "data": [float(item.maximum_close) for item in summaries]},
            {"name": "Maior máxima diária", "type": "bar",
             "data": [float(item.maximum_high) if item.maximum_high is not None else None
                      for item in summaries]},
        ],
    }
