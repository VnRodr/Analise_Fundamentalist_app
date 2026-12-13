"""Regressões do comparativo anual, unidades e pontos usados pelo gráfico."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "interface"))
from indicator_history import history_table, indicator_series_spec


def observation(code, period, value):
    return {"metric_code": code, "fiscal_period": period, "value": value,
            "reference_date": None, "upstream_source_code": "obm"}


def test_annual_money_precision_comparable_dates_and_chart_gaps():
    rows = [
        observation("revenue_ltm", "2026-09-30", "2519999999.997"),
        observation("revenue_ltm", "2025-12-31", "3000000000"),
        observation("revenue_ltm", "2025-09-30", "2000000000"),
        observation("revenue_ltm", "2023-12-31", "0"),
        observation("p_vp", "2025-12-31", "1.2004"),
        observation("dy_12m", "2026-09-30", None),
        observation("revenue_growth", "2026-09-30", "0"),
    ]
    table, series, hidden = history_table(rows, "BRL", 5, False)
    assert table["columns"] == ["Atual · 30/09/2026", "2025", "2023"] and hidden == 3
    assert [g["name"] for g in table["groups"]] == ["Resultado", "Valuation", "Crescimento"]
    revenue, valuation, growth = [g["rows"][0] for g in table["groups"]]
    assert revenue["label"] == "Receita" and revenue["subtitle"] == "Últimos 12 meses"
    assert revenue["cells"][0]["text"] == "R$ 2,52 bi"
    assert "R$ 2.519.999.999,997" in revenue["cells"][0]["tip"]
    assert revenue["cells"][0]["direction"] == "up" and "30/09/2025" in revenue["cells"][0]["tip"]
    assert "direction" not in revenue["cells"][1]
    assert revenue["cells"][2]["text"] == "R$ 0"
    assert valuation["cells"][0]["text"] == "1,2x" and valuation["cells"][0]["date"] == "31/12/2025"
    assert growth["cells"][0]["text"] == "0"
    assert series["p_vp"].count(("2025-12-31", "1.2004")) == 1
    chart = indicator_series_spec("revenue_ltm", series["revenue_ltm"], "BRL")
    assert chart["yAxis"]["name"] == "R$ bi"
    assert chart["series"][0]["data"] == [None, None, 0, None, 3, 2.519999999997]
    assert chart["series"][0]["connectNulls"] is False
    detailed, _, hidden = history_table(rows, "BRL", 10, True, detailed=True)
    assert hidden == 0 and len(detailed["columns"]) == 11
    assert detailed["groups"][0]["rows"][0]["cells"][0]["text"] == "R$ 2.519.999.999,997"


def test_annual_changes_handle_zero_negative_null_and_february_year_end():
    def current(before, after):
        data, _, _ = history_table(
            [observation("net_margin", "2024-02-29", before), observation("net_margin", "2025-02-28", after)],
            "BRL", 5, True,
        )
        return data["groups"][0]["rows"][0]["cells"][0]
    assert current("0", "0")["direction"] == "flat"
    loss = current("-0.02", "-0.03")
    assert loss["direction"] == "down" and "29/02/2024" in loss["tip"]
    assert "(" not in loss["tip"]
    assert "direction" not in current(None, "0.10")
    assert current("0.01", None)["missing"]
