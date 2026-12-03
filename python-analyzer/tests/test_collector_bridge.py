"""A chave fica no ambiente do processo Java, nunca nos argumentos da CLI."""

import sys
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "interface"))
import collector_bridge  # noqa: E402


def test_search_passes_api_key_only_through_environment(tmp_path, monkeypatch):
    executable = tmp_path / "collector"
    executable.write_text("", encoding="utf-8")
    executable.chmod(0o700)
    monkeypatch.setattr(collector_bridge, "COLLECTOR", executable)
    monkeypatch.setenv("OBM_API_KEY", "test-secret")
    captured = {}

    def run(arguments, **kwargs):
        captured["arguments"] = arguments
        captured["environment"] = kwargs["env"]
        return SimpleNamespace(returncode=0, stderr="", stdout='{"results":[],"total":0,"page_size":50}')

    monkeypatch.setattr(collector_bridge.subprocess, "run", run)
    assert collector_bridge.search_assets("Weg")["results"] == []
    assert "test-secret" not in captured["arguments"]
    assert captured["environment"]["OBM_API_KEY"] == "test-secret"
