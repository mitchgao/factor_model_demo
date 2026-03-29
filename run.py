"""Top-level CLI for the lightweight factor model trading strategy."""

from __future__ import annotations

import argparse
from pathlib import Path

from strategy import demo_inputs, load_inputs, run_strategy, summarize_performance


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a lightweight factor-model trading strategy.")
    parser.add_argument("--demo", action="store_true", help="Run against a built-in synthetic dataset.")
    parser.add_argument("--returns", type=Path, help="CSV with columns: date, symbol, asset_returns")
    parser.add_argument("--market-cap", type=Path, help="CSV with columns: date, symbol, market_cap")
    parser.add_argument("--sector", type=Path, help="CSV with columns: date, symbol, plus sector one-hot columns")
    parser.add_argument("--value", type=Path, help="CSV with columns: date, symbol, book_price, sales_price, cf_price")
    parser.add_argument("--output-dir", type=Path, help="Directory where outputs will be written as CSVs.")
    parser.add_argument("--momentum-days", type=int, default=60, help="Lookback window for momentum.")
    parser.add_argument("--momentum-half-life", type=int, default=20, help="Half-life for the momentum weighting.")
    parser.add_argument("--momentum-lag", type=int, default=5, help="Lag applied before momentum estimation.")
    parser.add_argument("--long-quantile", type=float, default=0.2, help="Top quantile to long.")
    parser.add_argument("--short-quantile", type=float, default=0.2, help="Bottom quantile to short.")
    parser.add_argument("--demo-days", type=int, default=90, help="Number of synthetic days when running demo mode.")
    parser.add_argument("--demo-symbols", type=int, default=20, help="Number of synthetic symbols when running demo mode.")
    return parser.parse_args()


def write_outputs(output_dir: Path, result) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    result.factor_scores.write_csv(output_dir / "factor_scores.csv")
    result.factor_returns.write_csv(output_dir / "factor_returns.csv")
    result.residual_returns.write_csv(output_dir / "residual_returns.csv")
    result.weights.write_csv(output_dir / "weights.csv")
    result.performance.write_csv(output_dir / "performance.csv")


def main() -> int:
    args = parse_args()

    provided_inputs = [args.returns, args.market_cap, args.sector, args.value]
    use_demo = args.demo or all(item is None for item in provided_inputs)

    if not use_demo and any(item is None for item in provided_inputs):
        raise SystemExit("Provide all four CSV paths or use --demo.")

    if use_demo:
        returns_df, market_cap_df, sector_df, value_df = demo_inputs(
            num_days=args.demo_days,
            num_symbols=args.demo_symbols,
        )
    else:
        returns_df, market_cap_df, sector_df, value_df = load_inputs(
            args.returns,
            args.market_cap,
            args.sector,
            args.value,
        )

    result = run_strategy(
        returns_df=returns_df,
        market_cap_df=market_cap_df,
        sector_df=sector_df,
        value_df=value_df,
        momentum_days=args.momentum_days,
        momentum_half_life=args.momentum_half_life,
        momentum_lag=args.momentum_lag,
        long_quantile=args.long_quantile,
        short_quantile=args.short_quantile,
    )

    summary = summarize_performance(result.performance)
    print("Strategy summary")
    print(f"  days: {int(summary['days'])}")
    print(f"  total return: {summary['total_return']:.4%}")
    print(f"  avg daily return: {summary['avg_daily_return']:.4%}")
    print(f"  final equity: {summary['final_equity']:.4f}")
    print()
    print("Performance sample")
    print(result.performance.head(5))
    print()
    print("Factor return sample")
    print(result.factor_returns.head(5))

    if args.output_dir is not None:
        write_outputs(args.output_dir, result)
        print()
        print(f"Wrote CSV outputs to {args.output_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
