"""Resume preços: python -m analyzer.analytics DB TICKER [--period week]."""

import argparse
from datetime import date
from pathlib import Path

from analyzer.analytics.price_statistics import summarize_prices
from analyzer.database.reader import list_market_prices


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("ticker")
    parser.add_argument("--market", default="B3")
    parser.add_argument("--start", type=date.fromisoformat, help="Data inicial inclusiva (AAAA-MM-DD)")
    parser.add_argument("--end", type=date.fromisoformat, help="Data final inclusiva (AAAA-MM-DD)")
    parser.add_argument("--period", choices=("latest", "day", "week", "month", "year", "all"),
                        default="month")
    args = parser.parse_args()

    try:
        prices = list_market_prices(args.database, args.ticker, args.market, args.start, args.end)
        summaries = summarize_prices(prices, args.period)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Erro: {error}\n")
    if not summaries:
        parser.exit(1, "Nenhuma cotação encontrada para o ticker e intervalo informados.\n")
    for summary in summaries:
        high = (f"{summary.maximum_high} {summary.currency} em {summary.maximum_high_date}"
                if summary.maximum_high is not None else "indisponível (máxima ausente em algum pregão)")
        print(f"{args.ticker}/{args.market} {summary.period_start} a {summary.period_end}: "
              f"{summary.trading_days} pregão(ões); média dos fechamentos "
              f"{summary.average_close} {summary.currency}; maior fechamento "
              f"{summary.maximum_close} {summary.currency}; maior máxima diária {high}")


if __name__ == "__main__":
    main()
