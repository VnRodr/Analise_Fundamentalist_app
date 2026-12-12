"""Nomes e agrupamento de apresentação das métricas recebidas da OBM."""

INDICATOR_NAMES = {
    "current_ratio": "Liquidez corrente",
    "debt_equity": "Dívida / patrimônio líquido",
    "dy_12m": "Dividend yield (12 meses)",
    "ebitda_ltm": "EBITDA (últimos 12 meses)",
    "ebitda_margin": "Margem EBITDA",
    "ev_ebitda": "EV/EBITDA",
    "gross_debt": "Dívida bruta",
    "gross_margin": "Margem bruta",
    "market_cap": "Valor de mercado",
    "net_debt": "Dívida líquida",
    "net_debt_ebitda": "Dívida líquida / EBITDA",
    "net_income_ltm": "Lucro líquido (últimos 12 meses)",
    "net_margin": "Margem líquida",
    "operating_margin": "Margem operacional",
    "p_vp": "Preço / valor patrimonial (P/VP)",
    "pl_ratio": "Preço / lucro (P/L)",
    "revenue_ltm": "Receita (últimos 12 meses)",
    "roa": "Retorno sobre ativos (ROA)",
    "roe": "Retorno sobre patrimônio líquido (ROE)",
    "roe_ltm": "ROE (últimos 12 meses)",
    "roic": "Retorno sobre capital investido (ROIC)",
    "roic_simple": "ROIC simplificado",
}

INDICATOR_GROUPS = {
    "Resultados": ("revenue_ltm", "ebitda_ltm", "net_income_ltm"),
    "Margens": ("gross_margin", "ebitda_margin", "operating_margin", "net_margin"),
    "Retorno sobre capital": ("roa", "roe", "roe_ltm", "roic", "roic_simple"),
    "Dívida e liquidez": (
        "gross_debt", "net_debt", "debt_equity", "net_debt_ebitda", "current_ratio",
    ),
    "Preço e dividendos": ("market_cap", "pl_ratio", "p_vp", "ev_ebitda", "dy_12m"),
}

# Métricas destacadas na aba Principais; não representam recomendação financeira.
MAIN_INDICATOR_GROUPS = {
    "Resultado": ("revenue_ltm", "net_income_ltm", "net_margin"),
    "Rentabilidade": ("roe", "roe_ltm", "dy_12m"),
    "Valuation e liquidez": ("pl_ratio", "current_ratio"),
}
MAIN_INDICATORS = tuple(code for group in MAIN_INDICATOR_GROUPS.values() for code in group)
MAIN_CARD_LABELS = {
    "revenue_ltm": "Receita",
    "net_income_ltm": "Lucro líquido",
    "net_margin": "Margem líquida",
    "roe": "ROE",
    "roe_ltm": "ROE (12M)",
    "dy_12m": "Dividend yield",
    "pl_ratio": "P/L",
    "current_ratio": "Liquidez corrente",
}
OTHER_GROUP = "Outros indicadores"

PERCENT_INDICATORS = frozenset({
    "dy_12m", "gross_margin", "ebitda_margin", "operating_margin", "net_margin",
    "roa", "roe", "roe_ltm", "roic", "roic_simple",
})


def indicator_name(code: str) -> str:
    return INDICATOR_NAMES.get(code, code.replace("_", " ").capitalize())


def group_codes(group: str, available_codes: set[str]) -> set[str]:
    if group == OTHER_GROUP:
        categorized = {code for codes in INDICATOR_GROUPS.values() for code in codes}
        return available_codes - categorized
    return set(INDICATOR_GROUPS[group]) & available_codes
