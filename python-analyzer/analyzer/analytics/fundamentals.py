"""Leitura dos fundamentos observados e aplicação dos cálculos alternativos."""

from pathlib import Path

from analyzer.analytics.ebitda import with_ebitda_fallback
from analyzer.database.dashboard import list_obm_fundamentals


def list_fundamentals(database: Path, company_id: int) -> list[dict]:
    return with_ebitda_fallback(list_obm_fundamentals(database, company_id))
