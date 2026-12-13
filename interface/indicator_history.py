"""Comparativo dos fundamentos OBM e consultas por período fiscal."""

from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import streamlit as st

from analyzer.analytics.history import years_before
from analyzer.analytics.price_statistics import percentage_change
from chart_specs import GRID, NEUTRAL, _tooltip
from indicator_catalog import INDICATOR_GROUPS, PERCENT_INDICATORS, indicator_name
from indicator_format import MONEY_INDICATORS, MULTIPLES, _compact_indicator_value, _currency_prefix, _money

_FILES = Path(__file__).with_name("history_table")
_table = st.components.v2.component(
    "indicator_history_table", html='<div class="history-grid"></div>',
    css=(_FILES / "table.css").read_text(encoding="utf-8"),
    js=(_FILES / "table.js").read_text(encoding="utf-8"),
)


HISTORY_GROUPS = {
    "Resultado": (*INDICATOR_GROUPS["Resultados"], *INDICATOR_GROUPS["Margens"],
                  "earnings_per_share_ltm", "eps_ltm", "lpa_ltm"),
    "Rentabilidade": INDICATOR_GROUPS["Retorno sobre capital"],
    "Valuation": ("pl_ratio", "p_vp", "ev_ebitda", "market_cap", "book_value_per_share", "bvps", "vpa"),
    "Dividendos": ("dy_12m", "payout"),
    "Endividamento": (*INDICATOR_GROUPS["Dívida e liquidez"], "shareholders_equity"),
    "Crescimento": (),
}


def history_group(code: str) -> str:
    for group, codes in HISTORY_GROUPS.items():
        if code in codes:
            return group
    if {"growth", "cagr", "crescimento"} & set(code.lower().split("_")):
        return "Crescimento"
    return "Outros indicadores"


def indicator_series_spec(code: str, points: list, currency: str) -> dict:
    name = indicator_name(code)
    unit, scale = "", Decimal(1)
    if code in MONEY_INDICATORS:
        unit = _currency_prefix(currency)
        largest = max((abs(Decimal(v)) for _, v in points if v is not None), default=0)
        for divisor, suffix in ((10**9, "bi"), (10**6, "mi")):
            if largest >= divisor:
                scale = Decimal(divisor)
                unit = f"{unit} {suffix}"
                break
    elif code in PERCENT_INDICATORS:
        unit, scale = "%", Decimal("0.01")
    elif code in MULTIPLES:
        unit = "x"
    labels = [_date_label(day) if len(day) == 10 else day for day, _ in points]
    return {
        "animation": False, "backgroundColor": "transparent", "color": [NEUTRAL],
        "grid": {"left": 12, "right": 18, "top": 40, "bottom": 12, "containLabel": True},
        "tooltip": {**_tooltip(), "renderMode": "richText"},
        "xAxis": {"type": "category", "data": labels, "axisLabel": {"hideOverlap": True}},
        "yAxis": {"type": "value", "name": unit, "scale": True,
                  "splitLine": {"lineStyle": {"color": GRID}}},
        "series": [{"type": "line", "name": f"{name} ({unit})" if unit else name,
                    "symbolSize": 7, "connectNulls": False,
                    "data": [float(Decimal(v) / scale) if v is not None else None for _, v in points]}],
    }


def _date_label(day: str) -> str:
    return date.fromisoformat(day).strftime("%d/%m/%Y")


def _cell(row: dict | None, observations: dict, currency: str, detailed: bool) -> dict:
    if row is None or row["value"] is None:
        return {"text": "—", "missing": True}
    code, period = row["metric_code"], row["fiscal_period"]
    short, full = _compact_indicator_value(code, row["value"], currency, digits=2)
    cell = {"text": full if detailed else short, "tip": f"{full} · {_date_label(period)}"}
    fiscal_date = date.fromisoformat(period)
    previous_date = years_before(fiscal_date, 1)
    if fiscal_date.day == monthrange(fiscal_date.year, fiscal_date.month)[1]:
        previous_date = previous_date.replace(day=monthrange(previous_date.year, previous_date.month)[1])
    prior_date = previous_date.isoformat()
    prior = observations.get(prior_date)
    if prior and prior["value"] is not None:
        value, base = Decimal(row["value"]), Decimal(prior["value"])
        cell["direction"] = "up" if value > base else "down" if value < base else "flat"
        previous = _compact_indicator_value(code, prior["value"], currency, digits=2)[1]
        comparison = f"Comparado a {previous} em {_date_label(prior_date)}"
        change = percentage_change(base, value)
        if change is not None:
            comparison += f" ({_money(change)}%)"
        cell["tip"] += f" · {comparison}"
    return cell


def history_table(rows: list[dict], currency: str, years: int, include_missing: bool,
                  detailed: bool = False, period: str | None = None, all_dates: bool = False):
    """Cada observação já é a revisão mais recente da OBM para a métrica e data."""
    by_code = defaultdict(dict)
    for row in rows:
        by_code[row["metric_code"]][row["fiscal_period"]] = row
    base = max(row["fiscal_period"] for row in rows)
    base_year = int(base[:4])
    previous_years = list(range(base_year - 1, base_year - years - 1, -1))
    annual = period is None
    columns = ([f"Atual · {_date_label(base)}", *map(str, previous_years)] if annual else
               ["Valor", "Período fiscal", "Data de referência"])
    groups = defaultdict(list)
    series = {}
    for code, observations in by_code.items():
        dates = sorted(observations)
        label = indicator_name(code)
        subtitle = ""
        for suffix in (" (últimos 12 meses)", " (12 meses)"):
            if label.endswith(suffix):
                label, subtitle = label.removesuffix(suffix), "Últimos 12 meses"
                break
        metric = {"code": code, "label": label, "subtitle": subtitle}
        section = groups[history_group(code)]

        if annual:
            by_year = {int(day[:4]): observations[day] for day in dates}
            latest = observations[dates[-1]]
            points = [latest, *(by_year.get(year) for year in previous_years)]
            if not include_missing and all(p is None or p["value"] is None for p in points):
                continue
            cells = [_cell(p, observations, currency, detailed) for p in points]
            if dates[-1] != base:
                cells[0]["date"] = _date_label(dates[-1])
            section.append({**metric, "cells": cells})
            # Inclui lacunas dos anos ocultos e representa uma observação apenas uma vez.
            chart_points = {p["fiscal_period"] if p else str(year): p["value"] if p else None
                            for year, p in zip(previous_years, points[1:])}
            chart_points[dates[-1]] = latest["value"]
            series[code] = sorted(chart_points.items())
        else:
            matching = [observations[d] for d in dates if d.startswith(period)]
            filtered = matching if include_missing else [r for r in matching if r["value"] is not None]
            if not filtered:
                continue
            series[code] = [(r["fiscal_period"], r["value"]) for r in matching]
            for point in reversed(filtered if all_dates else filtered[-1:]):
                reference = point["reference_date"]
                cells = [_cell(point, observations, currency, detailed),
                         {"text": _date_label(point["fiscal_period"])},
                         {"text": _date_label(reference) if reference else "—"}]
                section.append({**metric, "cells": cells})

    hidden = 0
    if annual and not include_missing:
        lines = [line for group in groups.values() for line in group]
        keep = [0] + [i for i in range(1, len(columns))
                      if any(not line["cells"][i].get("missing") for line in lines)]
        hidden = len(columns) - len(keep)
        columns = [columns[i] for i in keep]
        for line in lines:
            line["cells"] = [line["cells"][i] for i in keep]
    sections = [{"name": name, "rows": sorted(groups[name], key=lambda r: r["label"].casefold())}
                for name in (*HISTORY_GROUPS, "Outros indicadores") if groups[name]]
    return {"annual": annual, "columns": columns, "groups": sections}, series, hidden


def show_indicator_history(rows: list[dict], company: dict) -> None:
    company_id = company["id"]
    with st.container(key="indicator-history-controls"):
        heading, window, missing, filters = st.columns([1.55, 1.15, 1.05, .8], vertical_alignment="center")
        heading.subheader("Histórico de indicadores", anchor=False)
        include_missing = missing.toggle("Mostrar ausentes", key=f"fundamental_history_missing_{company_id}",
                                         help="Inclui indicadores e anos sem valor registrado.")
        with filters.popover("Filtros", icon=":material/tune:"):
            mode = st.radio("Visualização", ("Comparativo anual", "Ano fiscal", "Mês fiscal"),
                            key=f"history_view_{company_id}")
            detail = st.radio("Valores", ("Simples", "Detalhados"), horizontal=True,
                              key=f"history_format_{company_id}")
            all_dates = mode == "Mês fiscal" or (mode == "Ano fiscal" and st.toggle(
                "Mostrar todos os períodos do ano", key=f"history_dates_{company_id}"))
        period, years = None, 5
        if mode == "Comparativo anual":
            value = window.segmented_control("Janela de comparação", ("5 anos", "10 anos"),
                                             default="5 anos", required=True, label_visibility="collapsed",
                                             key=f"indicator_history_years_{company_id}")
            years = 10 if value == "10 anos" else 5
        else:
            length = 4 if mode == "Ano fiscal" else 7
            periods = sorted({r["fiscal_period"][:length] for r in rows}, reverse=True)
            period = window.selectbox(mode, periods, key=f"history_period_{company_id}_{length}",
                                      format_func=lambda d: d if length == 4 else f"{d[5:]}/{d[:4]}")
    data, series, hidden = history_table(rows, company["currency"], years, include_missing,
                                        detail == "Detalhados", period, all_dates)
    if not data["groups"]:
        st.info("Sem indicadores com valor nesse período. Ative Mostrar ausentes para consultar os registros.")
        return
    choice = _table(data=data, key=f"history_grid_{company_id}", on_indicator_change=lambda: None)
    note = "— Valor ausente"
    if hidden:
        note += f" · {hidden} " + ("ano sem dados ocultado" if hidden == 1 else "anos sem dados ocultados")
    st.caption(f"{note} · Selecione uma linha para ver o gráfico.")
    code = choice.indicator
    if isinstance(code, str) and code in series:
        name = indicator_name(code)
        with st.container(border=True, key="panel-indicator-chart"):
            st.subheader(f"{name} · evolução", anchor=False)
            if any(value is not None for _, value in series[code]):
                st.echarts_chart(indicator_series_spec(code, series[code], company["currency"]),
                                 renderer="svg", theme=None, height=300,
                                 key=f"indicator_chart_{company_id}", alt=f"Evolução de {name} para {company['ticker']}")
            else:
                st.info("Sem valores para traçar o gráfico deste indicador no período.")
