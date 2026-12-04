"""Estimativa de Graham calculada somente com observações OBM compatíveis."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from analyzer.database.reader import MarketPrice


@dataclass(frozen=True)
class GrahamEstimate:
    fair_price: Decimal
    difference_percent: Decimal
    earnings_per_share: Decimal
    book_value_per_share: Decimal
    current_price: Decimal
    current_date: date
    reference_price: Decimal
    reference_price_date: date
    fiscal_period: date
    reference_date: date
    currency: str


def estimate_graham(prices: list[MarketPrice], fundamentals: list[dict]) -> GrahamEstimate | None:
    """Usa P/L e P/VP do mesmo período e a cotação bruta da data de referência.

    Ausência, razões não positivas, moedas diferentes ou cotação distante deixam
    a estimativa indisponível. Não reaproveita um período mais antigo em silêncio.
    """
    if not prices:
        return None
    latest = max(prices, key=lambda price: price.date)
    ratios: dict[str, dict[tuple[str, str], dict]] = {"pl_ratio": {}, "p_vp": {}}
    for row in fundamentals:
        code = row["metric_code"]
        if code in ratios:
            key = (row["fiscal_period"], row["reference_date"] or row["fiscal_period"])
            ratios[code][key] = row
    available = ratios["pl_ratio"].keys() | ratios["p_vp"].keys()
    common = ratios["pl_ratio"].keys() & ratios["p_vp"].keys()
    if not common or max(common) != max(available):
        return None
    fiscal_text, reference_text = max(common)
    fiscal_period = date.fromisoformat(fiscal_text)
    reference_date = date.fromisoformat(reference_text)
    pe_text = ratios["pl_ratio"][(fiscal_text, reference_text)]["value"]
    pb_text = ratios["p_vp"][(fiscal_text, reference_text)]["value"]
    if pe_text is None or pb_text is None or latest.date < reference_date:
        return None
    pe, pb = Decimal(str(pe_text)), Decimal(str(pb_text))
    if pe <= 0 or pb <= 0 or latest.close <= 0:
        return None
    reference = max((price for price in prices
                     if reference_date - timedelta(days=7) <= price.date <= reference_date
                     and price.currency == latest.currency and price.close > 0),
                    key=lambda price: price.date, default=None)
    if reference is None:
        return None
    earnings = reference.close / pe
    book_value = reference.close / pb
    fair_price = (Decimal("22.5") * earnings * book_value).sqrt()
    difference = (fair_price / latest.close - 1) * 100
    return GrahamEstimate(fair_price, difference, earnings, book_value,
                          latest.close, latest.date, reference.close, reference.date,
                          fiscal_period, reference_date, latest.currency)
