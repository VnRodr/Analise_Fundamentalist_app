"""Ordem das etapas, falhas parciais e retomada sem repetir preços."""

from datetime import date
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "interface"))
import collection_flow
import collector_bridge


START, END = date(2025, 1, 1), date(2025, 12, 31)


@pytest.fixture
def calls(monkeypatch):
    recorded = []

    def prices(database, ticker, start, end):
        recorded.append(("prices", ticker, start, end))
        return "Preços importados: 10"

    def fundamentals(database, ticker):
        recorded.append(("fundamentals", ticker))
        return "Fundamentos importados: 20"

    monkeypatch.setattr(collector_bridge, "collect_prices", prices)
    monkeypatch.setattr(collector_bridge, "collect_fundamentals", fundamentals)
    monkeypatch.setattr(collection_flow, "sleep", lambda seconds: recorded.append(("wait", seconds)))
    return recorded


def test_equity_collection_orders_stages_and_reports_progress(tmp_path, calls):
    events = []
    result = collection_flow.collect_asset(tmp_path / "test.db", "TEST3", "equities", START, END,
                                           progress=lambda stage, state: events.append((stage, state)))
    assert calls == [("prices", "TEST3", START, END), ("wait", 6.5), ("fundamentals", "TEST3")]
    assert events == [("prices", "running"), ("prices", "complete"),
                      ("fundamentals", "running"), ("fundamentals", "complete")]
    assert result.complete and result.prices and result.fundamentals


@pytest.mark.parametrize("asset_type", ["bdrs", "fiis", "etfs"])
def test_other_asset_classes_only_collect_prices(tmp_path, calls, asset_type):
    result = collection_flow.collect_asset(tmp_path / "test.db", "TEST11", asset_type, START, END)
    assert calls == [("prices", "TEST11", START, END)]
    assert result.complete and result.fundamentals is None


def test_price_failure_stops_before_fundamentals(tmp_path, calls, monkeypatch):
    def fail(*args):
        raise collector_bridge.CollectorError("Falha nas cotações")

    monkeypatch.setattr(collector_bridge, "collect_prices", fail)
    events = []
    result = collection_flow.collect_asset(tmp_path / "test.db", "TEST3", "equities", START, END,
                                           progress=lambda stage, state: events.append((stage, state)))
    assert calls == []
    assert events == [("prices", "running"), ("prices", "error")]
    assert not result.complete and result.failed_stage == "prices"
    assert result.prices is None and result.fundamentals is None
    assert result.error == "Falha nas cotações"


def test_fundamental_failure_keeps_prices_and_retry_only_runs_the_pending_stage(tmp_path, calls, monkeypatch):
    attempts = []

    def fundamentals(database, ticker):
        attempts.append(ticker)
        if len(attempts) == 1:
            raise collector_bridge.CollectorError("Fundamentos indisponíveis")
        return "Fundamentos importados: 20"

    monkeypatch.setattr(collector_bridge, "collect_fundamentals", fundamentals)
    database = tmp_path / "test.db"
    events = []
    result = collection_flow.collect_asset(database, "TEST3", "equities", START, END,
                                           progress=lambda stage, state: events.append((stage, state)))
    assert not result.complete and result.failed_stage == "fundamentals"
    assert result.prices == "Preços importados: 10"
    assert result.fundamentals is None and result.error == "Fundamentos indisponíveis"
    assert events[-1] == ("fundamentals", "error")
    restored = collection_flow.retry_fundamentals(database, result)
    assert restored.complete and restored.prices == result.prices and restored.fundamentals
    assert attempts == ["TEST3", "TEST3"]
    assert sum(call[0] == "prices" for call in calls) == 1
    assert calls.count(("wait", 6.5)) == 2


@pytest.mark.parametrize("previous", [
    collection_flow.CollectionResult("TEST3", "equities"),
    collection_flow.CollectionResult("TEST3", "equities", failed_stage="prices"),
    collection_flow.CollectionResult("TEST11", "fiis", prices="10", failed_stage="fundamentals"),
])
def test_retry_rejects_results_without_a_pending_fundamental_stage(tmp_path, calls, previous):
    with pytest.raises(collector_bridge.CollectorError, match="pendente"):
        collection_flow.retry_fundamentals(tmp_path / "test.db", previous)
    assert calls == []


def test_invalid_asset_type_does_not_start_collection(tmp_path, calls):
    with pytest.raises(collector_bridge.CollectorError, match="Classe"):
        collection_flow.collect_asset(tmp_path / "test.db", "TEST3", "unknown", START, END)
    assert calls == []


@pytest.mark.parametrize("fundamentals_fail", [False, True])
def test_collection_calls_java_commands_in_order_and_redacts_credentials(tmp_path, monkeypatch, fundamentals_fail):
    executable = tmp_path / "collector"
    executable.touch()
    executable.chmod(0o700)
    monkeypatch.setattr(collector_bridge, "COLLECTOR", executable)
    monkeypatch.setenv("OBM_API_KEY", "test-secret")
    monkeypatch.setattr(collection_flow, "sleep", lambda seconds: None)
    calls = []

    def run(arguments, **kwargs):
        calls.append(arguments)
        assert "test-secret" not in arguments
        assert kwargs["env"]["OBM_API_KEY"] == "test-secret"
        if arguments[1] == "collect-fundamentals" and fundamentals_fail:
            return SimpleNamespace(returncode=1, stderr="Falha com test-secret", stdout="")
        return SimpleNamespace(returncode=0, stderr="", stdout="Observações coletadas")

    monkeypatch.setattr(collector_bridge.subprocess, "run", run)
    result = collection_flow.collect_asset(tmp_path / "test.db", "TEST3", "equities", START, END)
    assert [command[1] for command in calls] == ["collect-prices", "collect-fundamentals"]
    assert calls[0][-3:] == ["TEST3", START.isoformat(), END.isoformat()]
    assert calls[1][-1] == "TEST3"
    assert result.prices == "Observações coletadas"
    if fundamentals_fail:
        assert not result.complete and "[redigido]" in result.error
        assert "test-secret" not in result.error
    else:
        assert result.complete
