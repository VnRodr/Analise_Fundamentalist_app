"""EBITDA de 12 meses: valor publicado ou cálculo com contas compatíveis."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Mapping


EBIT_CODES = ("ebit_ltm", "operating_income_ltm")
DA_CODE = "depreciation_amortization_ltm"
DA_CODES = ("depreciation_ltm", "amortization_ltm")
NET_INCOME_CODES = ("net_income_ltm", "income_tax_expense_ltm", "net_financial_expense_ltm")
INPUT_CODES = frozenset((*EBIT_CODES, DA_CODE, *DA_CODES, *NET_INCOME_CODES))


@dataclass(frozen=True)
class EbitdaAnalysis:
    value: Decimal | None
    origin: str
    inputs: tuple[str, ...] = ()
    reason: str | None = None


def _number(value: object) -> Decimal | None:
    # O contrato SQLite usa texto decimal. Booleanos não são valores financeiros.
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def analyze_ebitda(metrics: Mapping[str, object]) -> EbitdaAnalysis:
    """Exige contas de uma empresa, moeda, período e revisão, todas em base LTM.

    Depreciação/amortização são despesas positivas (ou zero), já deduzidas do
    EBIT. Na rota pelo lucro líquido, tributos são despesas de IR/CSLL; despesa
    financeira líquida = despesas menos receitas financeiras, com sinal.
    """
    published = _number(metrics.get("ebitda_ltm"))
    if published is not None:
        return EbitdaAnalysis(published, "published")

    values = {code: _number(metrics.get(code)) for code in INPUT_CODES}
    if values[DA_CODE] is not None:
        da_codes = (DA_CODE,)
    elif all(values[code] is not None for code in DA_CODES):
        da_codes = DA_CODES
    else:
        return EbitdaAnalysis(None, "unavailable", reason="missing_depreciation_amortization")
    if any(values[code] < 0 for code in da_codes):
        return EbitdaAnalysis(None, "unavailable", reason="negative_depreciation_amortization")

    ebit_code = next((code for code in EBIT_CODES if values[code] is not None), None)
    if ebit_code is not None:
        inputs = (ebit_code, *da_codes)
    elif all(values[code] is not None for code in NET_INCOME_CODES):
        inputs = (*NET_INCOME_CODES, *da_codes)
    else:
        return EbitdaAnalysis(None, "unavailable", reason="missing_operating_income")
    return EbitdaAnalysis(sum((values[code] for code in inputs), Decimal(0)), "calculated", inputs)


def _snapshot(row: dict) -> tuple:
    return tuple(row.get(key) for key in (
        "company_id", "currency", "reference_date", "upstream_source_code",
        "source_uri", "collected_at", "checksum",
    ))


def with_ebitda_fallback(rows: list[dict]) -> list[dict]:
    """Enriquece as últimas observações por métrica/período, sem gravar no banco.

    Não recupera valor publicado de uma revisão antiga nem mistura insumos de
    coletas diferentes. A consulta deve selecionar uma única empresa e a última
    revisão de cada observação antes de chamar esta função.
    """
    result = [dict(row) for row in rows]
    periods = defaultdict(list)
    for row in result:
        periods[row["fiscal_period"]].append(row)

    for period, observations in periods.items():
        published = next((row for row in observations if row["metric_code"] == "ebitda_ltm"), None)
        if published is not None and _number(published.get("value")) is not None:
            continue
        candidates = [row for row in observations if row["metric_code"] in INPUT_CODES]
        if published is not None:
            candidates = [row for row in candidates if _snapshot(row) == _snapshot(published)]
            template = published
        elif candidates:
            template = max(candidates, key=lambda row: (
                row.get("collected_at") or "", row.get("reference_date") or "",
            ))
            candidates = [row for row in candidates if _snapshot(row) == _snapshot(template)]
        else:
            continue

        metrics = {row["metric_code"]: row.get("value") for row in candidates}
        analysis = analyze_ebitda(metrics)
        if analysis.value is None:
            if published is not None:
                published.update(value=None, calculation_reason=analysis.reason)
            continue
        derived = {
            **template,
            "metric_code": "ebitda_ltm", "fiscal_period": period,
            "value": str(analysis.value), "value_origin": "calculated",
            "calculation_formula": " + ".join(analysis.inputs),
            "calculation_inputs": {code: str(_number(metrics[code])) for code in analysis.inputs},
        }
        if published is not None:
            published.update(derived)
        else:
            result.append(derived)
    result.sort(key=lambda row: row["metric_code"])
    result.sort(key=lambda row: row["fiscal_period"], reverse=True)
    return result
