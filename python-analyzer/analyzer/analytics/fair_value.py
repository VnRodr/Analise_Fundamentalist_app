"""Estimativa de Graham calculada somente com observações OBM compatíveis."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from analyzer.database.reader import MarketPrice

LPA_CODES = ("earnings_per_share_ltm", "eps_ltm", "lpa_ltm")
VPA_CODES = ("book_value_per_share", "bvps", "vpa")
GRAHAM_METRICS = {
    *LPA_CODES, *VPA_CODES, "net_income_ltm", "weighted_average_shares_ltm",
    "shareholders_equity", "shares_outstanding", "pl_ratio", "p_vp",
}


@dataclass(frozen=True)
class GrahamEstimate:
    fair_price: Decimal
    difference_percent: Decimal | None
    earnings_per_share: Decimal
    book_value_per_share: Decimal
    current_price: Decimal | None
    current_date: date | None
    reference_price: Decimal | None
    reference_price_date: date | None
    fiscal_period: date
    reference_date: date
    currency: str
    earnings_source: str
    book_value_source: str


@dataclass(frozen=True)
class GrahamAnalysis:
    estimate: GrahamEstimate | None
    reason: str | None = None
    fiscal_period: date | None = None


def _number(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _published(metrics: dict[str, Decimal | None], codes: tuple[str, ...]) -> Decimal | None:
    for code in codes:
        value = metrics.get(code)
        if value is not None:
            return value
    return None


def _per_share(total: Decimal | None, shares: Decimal | None) -> Decimal | None:
    if total is None or shares is None or shares <= 0:
        return None
    return total / shares


def analyze_graham(prices: list[MarketPrice], fundamentals: list[dict], *,
                   currency: str | None = None) -> GrahamAnalysis:
    """Resolve LPA de 12 meses e VPA no mesmo recorte fiscal da OBM."""
    snapshots: dict[tuple[str, str], dict[str, Decimal | None]] = {}
    for row in fundamentals:
        code = row["metric_code"]
        if code in GRAHAM_METRICS:
            key = (row["fiscal_period"], row["reference_date"] or row["fiscal_period"])
            snapshots.setdefault(key, {})[code] = _number(row["value"])
    if not snapshots:
        return GrahamAnalysis(None, "no_fundamentals")

    fiscal_text, reference_text = max(snapshots)
    fiscal_period = date.fromisoformat(fiscal_text)
    reference_date = date.fromisoformat(reference_text)
    metrics = snapshots[(fiscal_text, reference_text)]
    latest = max(prices, key=lambda price: price.date, default=None)
    if currency is None and latest is not None:
        currency = latest.currency

    earnings_source = "published"
    earnings = _published(metrics, LPA_CODES)
    net_income = metrics.get("net_income_ltm")
    if earnings is None:
        earnings_source = "financials"
        earnings = _per_share(net_income, metrics.get("weighted_average_shares_ltm"))
        if earnings is None and net_income is not None and net_income <= 0:
            return GrahamAnalysis(None, "nonpositive_earnings", fiscal_period)
    if earnings is not None and earnings <= 0:
        return GrahamAnalysis(None, "nonpositive_earnings", fiscal_period)

    book_value_source = "published"
    book_value = _published(metrics, VPA_CODES)
    equity = metrics.get("shareholders_equity")
    if book_value is None:
        book_value_source = "financials"
        book_value = _per_share(equity, metrics.get("shares_outstanding"))
        if book_value is None and equity is not None and equity <= 0:
            return GrahamAnalysis(None, "nonpositive_book_value", fiscal_period)

    if book_value is not None and book_value <= 0:
        return GrahamAnalysis(None, "nonpositive_book_value", fiscal_period)

    reference = None
    if earnings is None or book_value is None:
        pe, pb = metrics.get("pl_ratio"), metrics.get("p_vp")
        if earnings is None and (pe is None or pe == 0):
            return GrahamAnalysis(None, "missing_earnings", fiscal_period)
        if book_value is None and (pb is None or pb == 0):
            return GrahamAnalysis(None, "missing_book_value", fiscal_period)
        if earnings is None and pe < 0:
            return GrahamAnalysis(None, "nonpositive_earnings", fiscal_period)
        if book_value is None and pb < 0:
            return GrahamAnalysis(None, "nonpositive_book_value", fiscal_period)
        if latest is not None and latest.date >= reference_date:
            reference = max(
                (price for price in prices
                 if reference_date - timedelta(days=7) <= price.date <= reference_date
                 and price.currency == currency and price.close > 0),
                key=lambda price: price.date, default=None,
            )
        if reference is None:
            return GrahamAnalysis(None, "missing_reference_price", fiscal_period)
        if earnings is None:
            earnings, earnings_source = reference.close / pe, "pl_ratio"
        if book_value is None:
            book_value, book_value_source = reference.close / pb, "p_vp"

    if currency is None:
        return GrahamAnalysis(None, "missing_currency", fiscal_period)

    current = (latest if latest is not None and latest.currency == currency
               and latest.close > 0 and latest.date >= fiscal_period else None)
    fair_price = (Decimal("22.5") * earnings * book_value).sqrt()
    difference = (fair_price / current.close - 1) * 100 if current else None
    estimate = GrahamEstimate(
        fair_price=fair_price, difference_percent=difference,
        earnings_per_share=earnings, book_value_per_share=book_value,
        current_price=current.close if current else None,
        current_date=current.date if current else None,
        reference_price=reference.close if reference else None,
        reference_price_date=reference.date if reference else None,
        fiscal_period=fiscal_period, reference_date=reference_date, currency=currency,
        earnings_source=earnings_source, book_value_source=book_value_source,
    )
    return GrahamAnalysis(estimate, fiscal_period=fiscal_period)


def estimate_graham(prices: list[MarketPrice], fundamentals: list[dict], *,
                    currency: str | None = None) -> GrahamEstimate | None:
    return analyze_graham(prices, fundamentals, currency=currency).estimate
