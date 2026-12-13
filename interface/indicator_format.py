"""Formatação pt-BR compartilhada pelos cartões e pelo histórico."""

from decimal import Decimal, ROUND_HALF_UP, localcontext

from indicator_catalog import INDICATOR_GROUPS, PERCENT_INDICATORS

MONEY_INDICATORS = frozenset({
    *INDICATOR_GROUPS["Resultados"], "gross_debt", "net_debt", "market_cap",
    "shareholders_equity", "earnings_per_share_ltm", "eps_ltm", "lpa_ltm",
    "book_value_per_share", "bvps", "vpa",
})
MULTIPLES = frozenset({"pl_ratio", "p_vp", "ev_ebitda", "net_debt_ebitda"})


def _money(value: str | Decimal | None, unit: str | None = None) -> str:
    if value is None:
        return "Ausente"
    number = Decimal(str(value))
    with localcontext() as context:
        context.rounding = ROUND_HALF_UP
        formatted = f"{number:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if formatted == "-0,00":
        formatted = "0,00"
    return f"{formatted} {unit}" if unit else formatted


def _percent(value: Decimal | None) -> str | None:
    return f"{value:+.2f}%".replace(".", ",") if value is not None else None


def _fundamental_value(value: str | None) -> str:
    """Formata somente a apresentação; mantém a precisão original no SQLite."""
    if value is None:
        return "Ausente"
    with localcontext() as context:
        context.rounding = ROUND_HALF_UP
        formatted = f"{Decimal(value):,.2f}"
    if formatted == "-0.00":
        formatted = "0.00"
    integer, fraction = formatted.split(".")
    fraction = fraction.rstrip("0")
    return integer.replace(",", ".") + (f",{fraction}" if fraction else "")


def _indicator_value(code: str, value: str | None) -> str:
    if value is None:
        return "Ausente"
    if code in PERCENT_INDICATORS:
        return f"{_money(Decimal(value) * 100)}%"
    return _fundamental_value(value)


def _currency_prefix(currency: str) -> str:
    return {"BRL": "R$", "USD": "US$", "EUR": "€"}.get(currency, currency)


def _full_decimal(value: str) -> str:
    number = Decimal(value)
    formatted = format(number.copy_abs(), "f")
    integer, _, fraction = formatted.partition(".")
    grouped = f"{int(integer):,}".replace(",", ".")
    fraction = fraction.rstrip("0")
    sign = "−" if number < 0 else ""
    return f"{sign}{grouped}" + (f",{fraction}" if fraction else "")


def _compact_indicator_value(code: str, value: str | None, currency: str, *, digits: int = 1) -> tuple[str, str]:
    if value is None:
        return "Ausente", "Ausente"
    number = Decimal(value)
    if code in MONEY_INDICATORS:
        magnitude = abs(number)
        unit = "bi" if magnitude >= Decimal("1000000000") else (
            "mi" if magnitude >= Decimal("1000000") else None
        )
        if unit:
            scale = Decimal("1000000000") if unit == "bi" else Decimal("1000000")
            with localcontext() as context:
                context.rounding = ROUND_HALF_UP
                compact = f"{number / scale:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
            display = f"{_currency_prefix(currency)} {compact} {unit}"
            full = f"{_currency_prefix(currency)} {_full_decimal(value)}"
            return display, full
        full = f"{_currency_prefix(currency)} {_full_decimal(value)}"
        return full, full
    if code in MULTIPLES:
        return f"{_fundamental_value(value)}x", f"{_full_decimal(value)}x"
    if code == "current_ratio":
        with localcontext() as context:
            context.rounding = ROUND_HALF_UP
            formatted = f"{number:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        return formatted, _full_decimal(value)
    if code in PERCENT_INDICATORS:
        return _indicator_value(code, value), f"{_full_decimal(str(number * 100))}%"
    return _indicator_value(code, value), _full_decimal(value)
