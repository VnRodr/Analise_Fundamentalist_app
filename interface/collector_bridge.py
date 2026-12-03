"""Executa o coletor Java sem expor a chave da OBM na interface."""

import json
import os
import subprocess
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COLLECTOR = ROOT / "java-collector" / "build" / "install" / "java-collector" / "bin" / "java-collector"


class CollectorError(RuntimeError):
    """Falha apresentável ao usuário ao executar o coletor."""


def collector_available() -> bool:
    return COLLECTOR.is_file() and os.access(COLLECTOR, os.X_OK)


def _api_key() -> str | None:
    if value := os.environ.get("OBM_API_KEY", "").strip():
        return value
    local_env = ROOT / ".env"
    if local_env.is_file():
        for line in local_env.read_text(encoding="utf-8").splitlines():
            if line.startswith("OBM_API_KEY="):
                return line.partition("=")[2].strip().strip('"\'') or None
    return None


def api_key_available() -> bool:
    return _api_key() is not None


def _run(arguments: list[str], *, needs_api: bool, timeout: int = 120) -> str:
    if not collector_available():
        raise CollectorError("Prepare o coletor com `mise exec -- gradle -p java-collector installDist`.")
    environment = os.environ.copy()
    key = None
    if needs_api:
        key = _api_key()
        if key is None:
            raise CollectorError("Defina OBM_API_KEY no ambiente ou no arquivo .env local.")
        environment["OBM_API_KEY"] = key
    try:
        result = subprocess.run(
            [str(COLLECTOR), *arguments], cwd=ROOT, env=environment,
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise CollectorError("O coletor excedeu o tempo limite. Consulte os logs antes de tentar novamente.") from error
    except OSError as error:
        raise CollectorError(f"Não foi possível iniciar o coletor Java: {error.strerror or error}") from error
    if result.returncode:
        first_line = (result.stderr or result.stdout).strip().splitlines()
        detail = first_line[0][:240] if first_line else "Falha desconhecida"
        if needs_api and key:
            detail = detail.replace(key, "[redigido]")
        raise CollectorError(f"Coleta OBM falhou: {detail}")
    return result.stdout.strip()


def initialize_database(database: Path) -> None:
    _run(["init-db", str(database.resolve())], needs_api=False)


def search_assets(query: str, page: int = 1) -> dict:
    query = query.strip()
    if not query or len(query) > 200 or page < 1:
        raise CollectorError("Informe um nome ou ticker válido para pesquisar.")
    output = _run(["search-assets", query, str(page)], needs_api=True)
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as error:
        raise CollectorError("A busca da OBM não retornou um resultado válido.") from error
    if (not isinstance(payload, dict) or not isinstance(payload.get("results"), list)
            or not isinstance(payload.get("total"), int)
            or not isinstance(payload.get("page_size"), int)):
        raise CollectorError("A busca da OBM não retornou um resultado válido.")
    return payload


def collect_prices(database: Path, ticker: str, start: date, end: date) -> str:
    if start > end:
        raise CollectorError("A data inicial deve ser anterior à data final.")
    return _run(["collect-prices", str(database.resolve()), ticker, str(start), str(end)],
                needs_api=True, timeout=1200)


def collect_fundamentals(database: Path, ticker: str) -> str:
    return _run(["collect-fundamentals", str(database.resolve()), ticker],
                needs_api=True, timeout=300)
