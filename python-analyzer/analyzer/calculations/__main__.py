"""Calcula indicadores: python -m analyzer.calculations DB TICKER [--period-end AAAA-MM-DD]."""

import argparse
import sqlite3
from datetime import date
from pathlib import Path

from analyzer.calculations.service import run_indicators


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("ticker")
    parser.add_argument("--market", default="B3")
    parser.add_argument("--scope", choices=("consolidated", "individual"), default="consolidated")
    parser.add_argument("--period-start", type=date.fromisoformat)
    parser.add_argument("--period-end", type=date.fromisoformat)
    parser.add_argument("--period-id", type=int, help="ID exato da DRE, para escolher uma revisão")
    args = parser.parse_args()

    try:
        outcome = run_indicators(args.database, args.ticker, args.market, args.scope,
                                 args.period_end, args.period_start, args.period_id)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f"Erro ao calcular indicadores: {error}\n")
    print(f"Execução {outcome.run_id}: {args.ticker}/{args.market} "
          f"{outcome.anchor.start} a {outcome.anchor.end}, "
          f"{outcome.anchor.scope}, publicação {outcome.anchor.published_at}, "
          f"revisão {outcome.anchor.revision}")
    for result in outcome.results:
        if result.value is None:
            value = f"ausente ({result.unit or 'unidade indisponível'})"
        elif result.unit == "RATIO":
            value = f"{result.value * 100:.2f}%"
        else:
            value = f"{result.value} {result.unit}"
        flags = f" [{', '.join(result.quality_flags)}]" if result.quality_flags else ""
        print(f"  {result.code}: {value}; {result.formula}{flags}")


if __name__ == "__main__":
    main()
