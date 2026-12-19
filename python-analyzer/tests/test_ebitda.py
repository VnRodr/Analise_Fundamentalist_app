"""Regras de EBITDA alternativo e preservação das observações no SQLite."""

from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import sqlite3

import pytest

from analyzer.analytics.ebitda import analyze_ebitda, with_ebitda_fallback
from analyzer.analytics.fundamentals import list_fundamentals
from analyzer.database.dashboard import list_obm_fundamentals


COMPONENTS = {"ebit_ltm": "400000.10", "depreciation_ltm": "50000.02", "amortization_ltm": "30000.03"}


def observation(code, value, *, period="2025-12-31", **metadata):
    return {
        "metric_code": code, "value": value, "fiscal_period": period,
        "reference_date": "2026-02-27", "source_uri": "https://api.obm.com.br/v1/equities/TEST3/fundamentals",
        "checksum": "revision-1", "collected_at": "2026-02-27T00:00:00Z",
        "upstream_source_code": "cvm", **metadata,
    }


@pytest.mark.parametrize("value", ["12.34", "0", "-123.456"])
def test_published_ebitda_including_zero_and_losses_always_wins(value):
    result = analyze_ebitda({**COMPONENTS, "ebitda_ltm": value})
    assert result.value == Decimal(value)
    assert result.origin == "published" and result.inputs == ()


@pytest.mark.parametrize("missing", [None, "", "None", "null", "NaN", "sNaN", "Infinity", "-Infinity", "N/A", True])
def test_null_and_invalid_ebitda_uses_the_operating_formula(missing):
    result = analyze_ebitda({**COMPONENTS, "ebitda_ltm": missing})
    assert result.value == Decimal("480000.15")
    assert result.origin == "calculated"
    assert result.inputs == ("ebit_ltm", "depreciation_ltm", "amortization_ltm")


def test_omitted_ebitda_can_use_combined_da_without_counting_components_twice():
    result = analyze_ebitda({**COMPONENTS, "depreciation_amortization_ltm": "90000.01"})
    assert result.value == Decimal("490000.11")
    assert result.inputs == ("ebit_ltm", "depreciation_amortization_ltm")


@pytest.mark.parametrize("ebit,expected", [("-100", "-20"), ("-80", "0"), ("0", "80")])
def test_calculated_zero_and_negative_ebitda_are_valid(ebit, expected):
    result = analyze_ebitda({"operating_income_ltm": ebit, "depreciation_amortization_ltm": "80"})
    assert result.value == Decimal(expected)


def test_explicit_zero_expenses_are_accepted():
    assert analyze_ebitda({"ebit_ltm": "40", "depreciation_ltm": "0", "amortization_ltm": "0"}).value == Decimal("40")


@pytest.mark.parametrize("financial,tax,expected", [("20", "10", "160"), ("-20", "-10", "100")])
def test_net_income_formula_preserves_net_financial_expenses_and_tax_benefit_signs(financial, tax, expected):
    result = analyze_ebitda({
        "net_income_ltm": "100", "net_financial_expense_ltm": financial,
        "income_tax_expense_ltm": tax, "depreciation_amortization_ltm": "30",
    })
    assert result.value == Decimal(expected)
    assert result.inputs == ("net_income_ltm", "income_tax_expense_ltm", "net_financial_expense_ltm", "depreciation_amortization_ltm")


@pytest.mark.parametrize("metrics", [
    {"ebit_ltm": "400", "depreciation_ltm": "50"},
    {"ebit_ltm": "400", "depreciation_ltm": "50", "amortization_ltm": "NaN"},
    {"ebit_ltm": "400", "depreciation_amortization_ltm": "-80"},
    {"net_income_ltm": "100", "depreciation_amortization_ltm": "30"},
    {"ebit": "400", "depreciation_ltm": "50", "amortization_ltm": "30"},
    {"ebit_ltm": "400", "depreciation": "50", "amortization": "30"},
    {"revenue_ltm": "1000", "operating_margin": "0.4", "ebitda_margin": "0.48"},
])
def test_missing_ambiguous_or_non_ltm_operands_do_not_produce_a_number(metrics):
    result = analyze_ebitda(metrics)
    assert result.value is None and result.origin == "unavailable" and result.reason


@pytest.mark.parametrize("omit_target", [False, True])
def test_enrichment_preserves_observations_and_attaches_calculation_provenance(omit_target):
    rows = [observation(code, value) for code, value in COMPONENTS.items()]
    if not omit_target:
        rows.append(observation("ebitda_ltm", None))
    original = deepcopy(rows)
    result = with_ebitda_fallback(rows)
    derived = next(row for row in result if row["metric_code"] == "ebitda_ltm")
    assert derived["value"] == "480000.15" and derived["value_origin"] == "calculated"
    assert derived["calculation_inputs"] == COMPONENTS
    assert derived["calculation_formula"] == "ebit_ltm + depreciation_ltm + amortization_ltm"
    assert derived["checksum"] == "revision-1"
    assert rows == original
    assert with_ebitda_fallback(result) == result


@pytest.mark.parametrize("changed", [
    {"period": "2025-09-30"}, {"reference_date": "2026-03-01"},
    {"checksum": "revision-2"}, {"collected_at": "2026-03-01T00:00:00Z"},
    {"upstream_source_code": "other"}, {"currency": "USD"},
])
def test_enrichment_does_not_mix_periods_currencies_or_revisions(changed):
    rows = [observation("ebitda_ltm", None), observation("ebit_ltm", "400"),
            observation("depreciation_ltm", "50"), observation("amortization_ltm", "30", **changed)]
    derived = next(row for row in with_ebitda_fallback(rows) if row["metric_code"] == "ebitda_ltm")
    assert derived["value"] is None


def test_omitted_ebitda_does_not_reuse_complete_old_inputs():
    rows = [observation(code, value) for code, value in COMPONENTS.items()]
    rows.append(observation("net_income_ltm", "200", checksum="revision-2", collected_at="2026-03-01T00:00:00Z"))
    assert all(row["metric_code"] != "ebitda_ltm" for row in with_ebitda_fallback(rows))


def test_database_latest_revision_fallback_is_read_only_and_published_recovery_wins(tmp_path):
    database = tmp_path / "ebitda.db"
    schema = Path(__file__).resolve().parents[2] / "java-collector/src/main/resources/schema.sql"
    with sqlite3.connect(database) as connection:
        connection.executescript(schema.read_text(encoding="utf-8"))
        for revision in range(1, 4):
            connection.execute(
                "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) VALUES ('obm', ?, ?, ?)",
                ("https://api.obm.com.br/v1/equities/TEST3/fundamentals", f"2026-03-0{revision}T00:00:00Z", str(revision)),
            )
        connection.execute("INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
                           "VALUES ('TEST3', 'B3', 'Test', 'Industrial', 'BRL', 'equities', 1)")

    def save(revision, metrics):
        with sqlite3.connect(database) as connection:
            connection.executemany(
                "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, upstream_source_code, reference_date, source_id) "
                "VALUES (1, ?, '2025-12-31', ?, 'cvm', '2026-02-27', ?)",
                [(code, value, revision) for code, value in metrics.items()],
            )

    save(1, {**COMPONENTS, "ebitda_ltm": "900000"})
    save(2, {**COMPONENTS, "ebitda_ltm": None})
    result = next(row for row in list_fundamentals(database, 1) if row["metric_code"] == "ebitda_ltm")
    assert result["value"] == "480000.15" and result["value_origin"] == "calculated"
    assert next(row for row in list_obm_fundamentals(database, 1) if row["metric_code"] == "ebitda_ltm")["value"] is None
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM obm_fundamentals").fetchone()[0] == 8

    save(3, {"ebitda_ltm": "0"})
    result = next(row for row in list_fundamentals(database, 1) if row["metric_code"] == "ebitda_ltm")
    assert result["value"] == "0" and "value_origin" not in result
