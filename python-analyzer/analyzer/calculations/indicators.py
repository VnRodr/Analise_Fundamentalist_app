"""Fórmulas iniciais para demonstrativos consolidados obtidos pela OBM."""

from dataclasses import dataclass
from decimal import Decimal

FORMULA_VERSION = "1.0"
MODEL_VERSION = "obm-statement-indicators-v1"

INPUT_CODES = {
    "DRE": ("3.01", "3.03", "3.05", "3.11"),
    "BPA": ("1.01.01",),
    "BPP": ("2.01.04", "2.02.01"),
    "DFC_MI": ("6.01", "6.02.02", "6.02.03"),
}


@dataclass(frozen=True)
class Account:
    amount: Decimal | None
    unit: str
    currency: str
    source_id: int
    source_uri: str
    source_checksum: str
    source_collected_at: str


@dataclass(frozen=True)
class Statement:
    id: int
    start: str
    end: str
    statement_type: str
    scope: str
    published_at: str
    revision: int
    source_id: int
    source_uri: str
    source_checksum: str
    source_collected_at: str
    accounts: dict[str, Account]


@dataclass(frozen=True)
class IndicatorResult:
    code: str
    formula: str
    value: Decimal | None
    unit: str | None
    quality_flags: tuple[str, ...]


def _inputs(
    statements: dict[str, Statement | None],
    missing_reasons: dict[str, str],
    references: tuple[tuple[str, str], ...],
) -> tuple[list[Account], tuple[str, ...]]:
    accounts = []
    flags = []
    for statement_type, code in references:
        statement = statements.get(statement_type)
        if statement is None:
            flag = f"{missing_reasons[statement_type]}:{statement_type}"
            if flag not in flags:
                flags.append(flag)
            continue
        account = statement.accounts.get(code)
        if account is None or account.amount is None:
            flags.append(f"MISSING_INPUT:{statement_type}.{code}")
        else:
            accounts.append(account)
    if flags:
        return [], tuple(flags)
    if len({(account.unit, account.currency) for account in accounts}) != 1:
        return [], ("UNIT_MISMATCH",)
    return accounts, ()


def _ratio(
    code: str,
    formula: str,
    numerator_code: str,
    statements: dict[str, Statement | None],
    missing_reasons: dict[str, str],
) -> IndicatorResult:
    accounts, flags = _inputs(statements, missing_reasons,
                              (("DRE", numerator_code), ("DRE", "3.01")))
    if flags:
        return IndicatorResult(code, formula, None, "RATIO", flags)
    numerator, revenue = (account.amount for account in accounts)
    if revenue <= 0:
        return IndicatorResult(code, formula, None, "RATIO", ("NONPOSITIVE_REVENUE",))
    flags = ("NEGATIVE_NET_INCOME",) if code == "NET_MARGIN" and numerator < 0 else (
        ("NEGATIVE_NUMERATOR",) if numerator < 0 else ())
    return IndicatorResult(code, formula, numerator / revenue, "RATIO", flags)


def calculate_indicators(
    statements: dict[str, Statement | None],
    missing_reasons: dict[str, str],
) -> list[IndicatorResult]:
    """Calcula cinco indicadores sem transformar ausências em zero."""
    results = [
        _ratio("GROSS_MARGIN", "DRE.3.03 / DRE.3.01", "3.03", statements, missing_reasons),
        _ratio("OPERATING_MARGIN", "DRE.3.05 / DRE.3.01", "3.05", statements, missing_reasons),
        _ratio("NET_MARGIN", "DRE.3.11 / DRE.3.01", "3.11", statements, missing_reasons),
    ]
    dre = statements.get("DRE")
    revenue_account = dre.accounts.get("3.01") if dre is not None else None
    reference_unit = revenue_account.unit if revenue_account is not None else None

    debt_formula = "BPP.2.01.04 + BPP.2.02.01 - BPA.1.01.01"
    debt_accounts, flags = _inputs(statements, missing_reasons,
                                   (("BPP", "2.01.04"), ("BPP", "2.02.01"),
                                    ("BPA", "1.01.01")))
    if flags:
        results.append(IndicatorResult("NET_DEBT", debt_formula, None, reference_unit, flags))
    else:
        short_debt, long_debt, cash = (account.amount for account in debt_accounts)
        if min(short_debt, long_debt, cash) < 0:
            results.append(IndicatorResult("NET_DEBT", debt_formula, None,
                                           debt_accounts[0].unit, ("INVALID_BALANCE_SIGN",)))
        else:
            value = short_debt + long_debt - cash
            results.append(IndicatorResult("NET_DEBT", debt_formula, value,
                                           debt_accounts[0].unit,
                                           ("NET_CASH_POSITION",) if value < 0 else ()))

    fcf_formula = "OCF - CAPEX; OCF=DFC_MI.6.01; CAPEX=-(DFC_MI.6.02.02 + DFC_MI.6.02.03)"
    cash_accounts, flags = _inputs(statements, missing_reasons,
                                   (("DFC_MI", "6.01"), ("DFC_MI", "6.02.02"),
                                    ("DFC_MI", "6.02.03")))
    if flags:
        results.append(IndicatorResult("FREE_CASH_FLOW", fcf_formula, None, reference_unit, flags))
    else:
        operating, fixed_assets, intangibles = (account.amount for account in cash_accounts)
        if fixed_assets > 0 or intangibles > 0:
            results.append(IndicatorResult("FREE_CASH_FLOW", fcf_formula, None,
                                           cash_accounts[0].unit, ("INVALID_CAPEX_SIGN",)))
        else:
            results.append(IndicatorResult("FREE_CASH_FLOW", fcf_formula,
                                           operating + fixed_assets + intangibles,
                                           cash_accounts[0].unit,
                                           ("NEGATIVE_OPERATING_CASH_FLOW",) if operating < 0 else ()))
    return results
