"""Configurações ECharts; valores Decimal viram números somente para renderização."""

from analyzer.analytics.price_statistics import PriceSummary
from analyzer.database.reader import MarketPrice


NEUTRAL = "#3a536d"
MUTED = "#697586"
POSITIVE = "#147a48"
NEGATIVE = "#b83232"
GRID = "#e5e9ef"
TEXT = "#606d7e"
LABEL_SIZE = 15


def _tooltip() -> dict:
    return {"trigger": "axis", "backgroundColor": "#ffffff",
            "borderColor": GRID, "textStyle": {"color": TEXT, "fontSize": LABEL_SIZE}}


def _value_axis(currency: str) -> dict:
    return {"type": "value", "name": f"Preço ({currency})" if currency else "Preço",
            "nameTextStyle": {"color": TEXT, "fontSize": LABEL_SIZE, "fontWeight": 600},
            "axisLabel": {"color": TEXT, "fontSize": LABEL_SIZE, "margin": 12},
            "splitLine": {"lineStyle": {"color": GRID}}}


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
        "grid": {"top": 48, "right": 25, "bottom": 95, "left": 25, "containLabel": True},
        "tooltip": _tooltip(),
        "xAxis": {"type": "time", "axisLine": {"lineStyle": {"color": GRID}},
                  "axisLabel": {"color": TEXT, "fontSize": LABEL_SIZE, "margin": 14}},
        "yAxis": {**_value_axis(prices[0].currency if prices else ""), "scale": True},
        "dataZoom": [{"type": "inside"}, {"type": "slider", "bottom": 14, "height": 28,
                                                     "textStyle": {"color": TEXT, "fontSize": 13}}],
        "series": [{"name": "Fechamento ajustado" if adjusted else "Fechamento bruto",
                    "type": "line", "showSymbol": False, "connectNulls": False,
                    "sampling": "lttb", "lineStyle": {"width": 3, "color": color},
                    "areaStyle": {"color": color, "opacity": 0.13},
                    "itemStyle": {"color": color},
                    "data": [[day, float(value) if value is not None else None]
                             for day, value in values]}],
    }


def annual_comparison_spec(summaries: list[PriceSummary]) -> dict:
    return {
        "backgroundColor": "transparent",
        "animation": False,
        "color": [MUTED, NEUTRAL, "#8393a8"],
        "grid": {"top": 80, "right": 24, "bottom": 52, "left": 25, "containLabel": True},
        "legend": {"type": "scroll", "top": 4,
                   "textStyle": {"color": TEXT, "fontSize": LABEL_SIZE}},
        "tooltip": {**_tooltip(), "axisPointer": {"type": "shadow"}},
        "xAxis": {"type": "category", "data": [str(item.period_start.year) for item in summaries],
                  "axisLine": {"lineStyle": {"color": GRID}},
                  "axisLabel": {"color": TEXT, "fontSize": LABEL_SIZE, "margin": 14}},
        "yAxis": _value_axis(summaries[0].currency if summaries else ""),
        "series": [
            {"name": "Média dos fechamentos", "type": "bar",
             "data": [float(item.average_close) for item in summaries]},
            {"name": "Maior fechamento", "type": "bar",
             "data": [float(item.maximum_close) for item in summaries]},
            {"name": "Maior máxima diária", "type": "bar",
             "data": [float(item.maximum_high) if item.maximum_high is not None else None
                      for item in summaries]},
        ],
    }
