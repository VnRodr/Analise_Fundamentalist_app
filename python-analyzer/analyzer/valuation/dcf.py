"""DCF de firma com projeções explícitas de receita e FCFF."""

from dataclasses import dataclass, replace
from decimal import Decimal

MODEL_VERSION = "revenue-fcff-dcf-v1"
SCENARIOS = ("conservative", "base", "optimistic")
ZERO = Decimal(0)
ONE = Decimal(1)


@dataclass(frozen=True)
class ScenarioParameters:
    name: str
    revenue_growth: Decimal
    ebit_margin: Decimal
    tax_rate: Decimal
    depreciation_rate: Decimal
    capex_rate: Decimal
    working_capital_rate: Decimal
    wacc: Decimal
    terminal_growth: Decimal


@dataclass(frozen=True)
class DcfInputs:
    base_revenue: Decimal
    net_debt: Decimal
    diluted_shares: Decimal
    amount_unit: str
    currency: str
    years: int
    market_price: Decimal | None = None


@dataclass(frozen=True)
class Projection:
    year: int
    revenue: Decimal
    ebit: Decimal
    cash_tax: Decimal
    depreciation: Decimal
    capex: Decimal
    change_in_working_capital: Decimal
    fcff: Decimal
    present_value: Decimal


@dataclass(frozen=True)
class DcfResult:
    scenario: str
    projections: tuple[Projection, ...]
    terminal_value: Decimal | None
    present_value_terminal: Decimal | None
    enterprise_value: Decimal | None
    equity_value: Decimal | None
    estimated_price: Decimal | None
    margin_of_safety: Decimal | None
    quality_flags: tuple[str, ...]


@dataclass(frozen=True)
class SensitivityCell:
    wacc: Decimal
    terminal_growth: Decimal
    estimated_price: Decimal | None


def default_sensitivity_axes(base: ScenarioParameters) -> tuple[tuple[Decimal, ...], tuple[Decimal, ...]]:
    """Amostra WACC em ±1 p.p. e g em ±0,5 p.p. ao redor do cenário base."""
    return (
        (base.wacc - Decimal("0.01"), base.wacc, base.wacc + Decimal("0.01")),
        (base.terminal_growth - Decimal("0.005"), base.terminal_growth,
         base.terminal_growth + Decimal("0.005")),
    )


def amount_scale(unit: str, currency: str) -> Decimal:
    if unit == currency:
        return ONE
    if unit == f"{currency}_THOUSANDS":
        return Decimal(1000)
    raise ValueError(f"Unidade monetária não suportada pelo DCF: {unit}")


def _validate(inputs: DcfInputs, scenario: ScenarioParameters) -> None:
    values = (inputs.base_revenue, inputs.net_debt, inputs.diluted_shares,
              scenario.revenue_growth, scenario.ebit_margin, scenario.tax_rate,
              scenario.depreciation_rate, scenario.capex_rate,
              scenario.working_capital_rate, scenario.wacc, scenario.terminal_growth)
    if inputs.market_price is not None:
        values += (inputs.market_price,)
    if any(not value.is_finite() for value in values):
        raise ValueError("Premissas devem conter somente decimais finitos")
    if inputs.base_revenue <= 0 or inputs.diluted_shares <= 0:
        raise ValueError("Receita-base e ações diluídas devem ser positivas")
    if inputs.years < 1 or inputs.years > 10:
        raise ValueError("O horizonte deve ter de 1 a 10 anos")
    amount_scale(inputs.amount_unit, inputs.currency)
    if inputs.market_price is not None and inputs.market_price <= 0:
        raise ValueError("Cotação de mercado deve ser positiva")
    if scenario.revenue_growth <= -ONE:
        raise ValueError("Crescimento da receita deve ser maior que -100%")
    if scenario.ebit_margin < -ONE or scenario.ebit_margin > ONE:
        raise ValueError("Margem EBIT deve estar entre -100% e 100%")
    if scenario.tax_rate < 0 or scenario.tax_rate > ONE:
        raise ValueError("Alíquota de impostos deve estar entre 0% e 100%")
    if min(scenario.depreciation_rate, scenario.capex_rate, scenario.working_capital_rate) < 0:
        raise ValueError("Taxas de depreciação e reinvestimento não podem ser negativas")
    if scenario.wacc <= 0 or scenario.wacc > ONE:
        raise ValueError("WACC deve ser maior que 0% e no máximo 100%")
    if scenario.terminal_growth <= -ONE or scenario.wacc <= scenario.terminal_growth:
        raise ValueError("Crescimento terminal deve ser maior que -100% e menor que o WACC")


def calculate_dcf(inputs: DcfInputs, scenario: ScenarioParameters) -> DcfResult:
    """Projeta FCFF e desconta fluxos anuais no fim de cada ano."""
    _validate(inputs, scenario)
    previous_revenue = inputs.base_revenue
    projections = []
    for year in range(1, inputs.years + 1):
        revenue = previous_revenue * (ONE + scenario.revenue_growth)
        ebit = revenue * scenario.ebit_margin
        cash_tax = max(ebit, ZERO) * scenario.tax_rate
        depreciation = revenue * scenario.depreciation_rate
        capex = revenue * scenario.capex_rate
        change_in_working_capital = (revenue - previous_revenue) * scenario.working_capital_rate
        fcff = ebit - cash_tax + depreciation - capex - change_in_working_capital
        present_value = fcff / (ONE + scenario.wacc) ** year
        projections.append(Projection(
            year, revenue, ebit, cash_tax, depreciation, capex,
            change_in_working_capital, fcff, present_value,
        ))
        previous_revenue = revenue

    flags = []
    if any(projection.ebit < 0 for projection in projections):
        flags.append("NEGATIVE_EBIT")
    if any(projection.fcff < 0 for projection in projections):
        flags.append("NEGATIVE_FORECAST_FCFF")
    terminal_fcff = projections[-1].fcff * (ONE + scenario.terminal_growth)
    if terminal_fcff <= 0:
        flags.append("NONPOSITIVE_TERMINAL_FCFF")
        return DcfResult(scenario.name, tuple(projections), None, None, None, None,
                         None, None, tuple(flags))

    terminal_value = terminal_fcff / (scenario.wacc - scenario.terminal_growth)
    present_value_terminal = terminal_value / (ONE + scenario.wacc) ** inputs.years
    enterprise_value = sum((p.present_value for p in projections), ZERO) + present_value_terminal
    equity_value = enterprise_value - inputs.net_debt
    if enterprise_value > 0 and present_value_terminal / enterprise_value > Decimal("0.80"):
        flags.append("TERMINAL_VALUE_DOMINATES")
    if equity_value <= 0:
        flags.append("NONPOSITIVE_EQUITY_VALUE")
        estimated_price = None
    else:
        estimated_price = equity_value * amount_scale(inputs.amount_unit, inputs.currency) / inputs.diluted_shares
    margin_of_safety = (
        (estimated_price - inputs.market_price) / estimated_price
        if estimated_price is not None and inputs.market_price is not None else None
    )
    return DcfResult(scenario.name, tuple(projections), terminal_value,
                     present_value_terminal, enterprise_value, equity_value,
                     estimated_price, margin_of_safety, tuple(flags))


def sensitivity_grid(
    inputs: DcfInputs,
    base: ScenarioParameters,
    wacc_values: tuple[Decimal, ...],
    terminal_growth_values: tuple[Decimal, ...],
) -> tuple[SensitivityCell, ...]:
    if not wacc_values or not terminal_growth_values or len(wacc_values) > 7 or len(terminal_growth_values) > 7:
        raise ValueError("A sensibilidade exige de 1 a 7 valores por eixo")
    cells = []
    for wacc in wacc_values:
        for growth in terminal_growth_values:
            if not wacc.is_finite() or not growth.is_finite():
                raise ValueError("A sensibilidade aceita somente decimais finitos")
            if wacc <= 0 or wacc > ONE or growth <= -ONE or growth >= wacc:
                cells.append(SensitivityCell(wacc, growth, None))
            else:
                value = calculate_dcf(inputs, replace(base, wacc=wacc, terminal_growth=growth))
                cells.append(SensitivityCell(wacc, growth, value.estimated_price))
    return tuple(cells)
