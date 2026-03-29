"""Lightweight factor strategy built on top of the Toraniko-style factor model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from model import estimate_factor_returns, factor_mom, factor_sze, factor_val


@dataclass(slots=True)
class StrategyResult:
    """Container for the main outputs of the strategy run."""

    factor_scores: pl.DataFrame
    factor_returns: pl.DataFrame
    residual_returns: pl.DataFrame
    weights: pl.DataFrame
    performance: pl.DataFrame


def _read_frame(path: str | Path) -> pl.DataFrame:
    frame = pl.read_csv(path)
    if "date" in frame.columns:
        return frame
    raise ValueError(f"{path} must contain a 'date' column")


def _clean_date_col(frame: pl.DataFrame) -> pl.DataFrame:
    if "date" not in frame.columns:
        raise ValueError("Input data must contain a 'date' column")
    return frame.with_columns(pl.col("date").cast(pl.Utf8))


def load_inputs(
    returns_path: str | Path,
    market_cap_path: str | Path,
    sector_path: str | Path,
    value_path: str | Path,
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Load the four required input tables from CSV."""

    returns_df = _clean_date_col(_read_frame(returns_path))
    market_cap_df = _clean_date_col(_read_frame(market_cap_path))
    sector_df = _clean_date_col(_read_frame(sector_path))
    value_df = _clean_date_col(_read_frame(value_path))
    return returns_df, market_cap_df, sector_df, value_df


def build_factor_scores(
    returns_df: pl.DataFrame,
    market_cap_df: pl.DataFrame,
    value_df: pl.DataFrame,
    momentum_days: int = 60,
    momentum_half_life: int = 20,
    momentum_lag: int = 5,
) -> pl.DataFrame:
    """Generate the style factor scores used by the strategy."""

    mom_df = factor_mom(
        returns_df,
        trailing_days=momentum_days,
        half_life=momentum_half_life,
        lag=momentum_lag,
    ).collect()
    sze_df = factor_sze(market_cap_df).collect()
    val_df = factor_val(value_df).collect()
    alpha = pl.col("raw_alpha")
    alpha_mean = alpha.mean().over("date")
    alpha_std = alpha.std().over("date")

    return (
        mom_df.join(sze_df, on=["date", "symbol"], how="inner")
        .join(val_df, on=["date", "symbol"], how="inner")
        .drop_nulls(["mom_score", "sze_score", "val_score"])
        .with_columns(pl.mean_horizontal("mom_score", "sze_score", "val_score").alias("raw_alpha"))
        .with_columns(pl.when(alpha_std.is_null() | (alpha_std == 0)).then(0.0).otherwise((alpha - alpha_mean) / alpha_std).alias("alpha_score"))
    )


def estimate_model(
    returns_df: pl.DataFrame,
    market_cap_df: pl.DataFrame,
    sector_df: pl.DataFrame,
    factor_scores: pl.DataFrame,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Estimate factor and residual returns from the factor scores."""

    if factor_scores.is_empty():
        sector_names = sorted(sector_df.select(pl.exclude("date", "symbol")).columns)
        factor_names = ["market"] + sector_names + ["mom_score", "sze_score", "val_score"]
        factor_schema = {"date": pl.Utf8, **{name: pl.Float64 for name in factor_names}}
        return pl.DataFrame(schema=factor_schema), pl.DataFrame(schema={"date": pl.Utf8})

    style_df = factor_scores.select("date", "symbol", "mom_score", "sze_score", "val_score")
    return estimate_factor_returns(returns_df, market_cap_df, sector_df, style_df)


def build_long_short_weights(
    signal_df: pl.DataFrame,
    score_col: str = "alpha_score",
    long_quantile: float = 0.2,
    short_quantile: float = 0.2,
) -> pl.DataFrame:
    """Create equal-weighted long/short portfolio weights by date."""

    if signal_df.is_empty():
        return pl.DataFrame(schema={"date": pl.Utf8, "symbol": pl.Utf8, "weight": pl.Float64})

    if not 0 < long_quantile <= 0.5:
        raise ValueError("long_quantile must be in the interval (0, 0.5]")
    if not 0 < short_quantile <= 0.5:
        raise ValueError("short_quantile must be in the interval (0, 0.5]")

    def _weights(group: pl.DataFrame) -> pl.DataFrame:
        if group.height < 4:
            return group.select("date", "symbol", pl.lit(0.0).alias("weight"))

        long_cut = group[score_col].quantile(1 - long_quantile, interpolation="nearest")
        short_cut = group[score_col].quantile(short_quantile, interpolation="nearest")

        longs = group.filter(pl.col(score_col) > long_cut)
        shorts = group.filter(pl.col(score_col) < short_cut)

        if longs.is_empty() or shorts.is_empty():
            return group.select("date", "symbol", pl.lit(0.0).alias("weight"))

        long_weight = 1.0 / longs.height
        short_weight = -1.0 / shorts.height

        long_book = longs.select("date", "symbol").with_columns(pl.lit(long_weight).alias("weight"))
        short_book = shorts.select("date", "symbol").with_columns(pl.lit(short_weight).alias("weight"))
        return pl.concat([long_book, short_book], how="vertical")

    return (
        signal_df.group_by("date", maintain_order=True)
        .map_groups(_weights)
        .sort(["date", "symbol"])
    )


def backtest_portfolio(weights_df: pl.DataFrame, returns_df: pl.DataFrame) -> pl.DataFrame:
    """Compute daily and cumulative strategy returns."""

    if weights_df.is_empty():
        return pl.DataFrame(schema={"date": pl.Utf8, "daily_return": pl.Float64, "positions": pl.Int64, "equity_curve": pl.Float64})

    return (
        weights_df.join(returns_df.select("date", "symbol", "asset_returns"), on=["date", "symbol"], how="inner")
        .with_columns((pl.col("weight") * pl.col("asset_returns")).alias("pnl"))
        .group_by("date", maintain_order=True)
        .agg(
            pl.sum("pnl").alias("daily_return"),
            pl.len().alias("positions"),
        )
        .sort("date")
        .with_columns(
            (1.0 + pl.col("daily_return")).cum_prod().alias("equity_curve"),
        )
    )


def run_strategy(
    returns_df: pl.DataFrame,
    market_cap_df: pl.DataFrame,
    sector_df: pl.DataFrame,
    value_df: pl.DataFrame,
    momentum_days: int = 60,
    momentum_half_life: int = 20,
    momentum_lag: int = 5,
    long_quantile: float = 0.2,
    short_quantile: float = 0.2,
) -> StrategyResult:
    """Run the full factor pipeline end to end."""

    factor_scores = build_factor_scores(
        returns_df=returns_df,
        market_cap_df=market_cap_df,
        value_df=value_df,
        momentum_days=momentum_days,
        momentum_half_life=momentum_half_life,
        momentum_lag=momentum_lag,
    )
    factor_returns, residual_returns = estimate_model(returns_df, market_cap_df, sector_df, factor_scores)
    weights = build_long_short_weights(
        factor_scores,
        score_col="alpha_score",
        long_quantile=long_quantile,
        short_quantile=short_quantile,
    )
    performance = backtest_portfolio(weights, returns_df)

    return StrategyResult(
        factor_scores=factor_scores,
        factor_returns=factor_returns,
        residual_returns=residual_returns,
        weights=weights,
        performance=performance,
    )


def summarize_performance(performance: pl.DataFrame) -> dict[str, float]:
    """Produce a small performance summary for CLI output."""

    if performance.is_empty():
        return {"days": 0.0, "total_return": 0.0, "avg_daily_return": 0.0, "final_equity": 1.0}

    daily = performance.get_column("daily_return")
    equity = performance.get_column("equity_curve")
    return {
        "days": float(performance.height),
        "total_return": float(equity[-1] - 1.0),
        "avg_daily_return": float(daily.mean()),
        "final_equity": float(equity[-1]),
    }


def demo_inputs(
    num_days: int = 90,
    num_symbols: int = 20,
    num_sectors: int = 4,
    seed: int = 7,
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Create a small synthetic dataset so the pipeline can run without external files."""

    rng = np.random.default_rng(seed)
    start = date(2025, 1, 1)
    dates = [(start + timedelta(days=offset)).isoformat() for offset in range(num_days)]
    symbols = [f"S{idx:03d}" for idx in range(1, num_symbols + 1)]
    sectors = [f"Sector_{idx}" for idx in range(1, num_sectors + 1)]

    return_rows: list[dict[str, object]] = []
    mkt_rows: list[dict[str, object]] = []
    sector_rows: list[dict[str, object]] = []
    value_rows: list[dict[str, object]] = []

    base_sector = {symbol: sectors[idx % num_sectors] for idx, symbol in enumerate(symbols)}
    base_cap = {symbol: float(rng.lognormal(mean=9.5, sigma=0.5)) for symbol in symbols}

    for day_idx, dt in enumerate(dates):
        market_regime = 0.0004 * np.sin(day_idx / 8.0)
        for symbol_idx, symbol in enumerate(symbols):
            sector_name = base_sector[symbol]
            sector_exposure = 0.003 if sector_name in {"Sector_1", "Sector_2"} else -0.002
            idiosyncratic = rng.normal(0.0, 0.02)

            return_rows.append(
                {
                    "date": dt,
                    "symbol": symbol,
                    "asset_returns": market_regime + sector_exposure + idiosyncratic,
                }
            )
            mkt_rows.append(
                {
                    "date": dt,
                    "symbol": symbol,
                    "market_cap": base_cap[symbol] * (1.0 + 0.02 * np.sin(day_idx / 10.0) + rng.normal(0.0, 0.01)),
                }
            )
            sector_row = {"date": dt, "symbol": symbol}
            sector_row.update({name: 1 if name == sector_name else 0 for name in sectors})
            sector_rows.append(sector_row)

            price_scale = 10.0 + (symbol_idx % 5)
            value_rows.append(
                {
                    "date": dt,
                    "symbol": symbol,
                    "book_price": price_scale * (1.0 + rng.normal(0.0, 0.08)),
                    "sales_price": price_scale * (1.2 + rng.normal(0.0, 0.08)),
                    "cf_price": price_scale * (0.9 + rng.normal(0.0, 0.08)),
                }
            )

    return (
        pl.DataFrame(return_rows),
        pl.DataFrame(mkt_rows),
        pl.DataFrame(sector_rows),
        pl.DataFrame(value_rows),
    )
