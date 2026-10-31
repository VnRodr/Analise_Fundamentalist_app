"""Inspeciona um demonstrativo importado: python -m analyzer.database DB TICKER MERCADO."""

import argparse
from pathlib import Path

from .reader import items_for_period, list_periods


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("ticker")
    parser.add_argument("market")
    args = parser.parse_args()

    periods = list_periods(args.database, args.ticker, args.market)
    if not periods:
        parser.exit(1, "Nenhum período encontrado para o ticker e mercado informados.\n")
    for period in periods:
        print(f"{period.ticker}/{period.market} {period.start} a {period.end} "
              f"{period.statement_type} {period.scope} revisão {period.revision}")
        for item in items_for_period(args.database, period.id):
            value = "ausente" if item.amount is None else str(item.amount)
            print(f"  {item.account_code}: {value} {item.unit} ({item.source_uri})")


if __name__ == "__main__":
    main()
