# Factor Model Trading Strategy

This project is a lightweight factor-model trading strategy built around the copied Toraniko factor code in `model/`. The top-level entry point is `run.py`, which can run either on a built-in synthetic demo dataset or on your own CSV files.

## Project Structure

- `run.py`: top-level CLI shell for running the full pipeline.
- `strategy.py`: strategy logic that builds factor scores, estimates factor returns, forms portfolio weights, and backtests performance.
- `model/`: Toraniko-style factor model code.
- `dummy_data/`: sample output from `run.py --demo`.
- `requirements.txt`: minimal dependencies needed to run the project.

## Pipeline Logic

The workflow is:

1. Load asset returns, market cap, sector membership, and value inputs.
2. Build style factor scores:
   - `factor_mom`: momentum
   - `factor_sze`: size
   - `factor_val`: value
3. Combine the style scores into a single alpha signal.
4. Estimate factor returns and residual returns with the Toraniko factor model.
5. Turn the alpha signal into a simple long/short portfolio.
6. Backtest the portfolio against the input return series.

## Running The Project

### Demo mode

Run the full pipeline on synthetic data:

```bash
python run.py --demo
```

Write the outputs to a folder:

```bash
python run.py --demo --output-dir dummy_data
```

### Real data mode

Provide all four input CSV files:

```bash
python run.py \
  --returns path/to/returns.csv \
  --market-cap path/to/market_cap.csv \
  --sector path/to/sector.csv \
  --value path/to/value.csv
```

## Input Format

All CSVs must include a `date` column and a `symbol` column.

- `returns.csv`: `date`, `symbol`, `asset_returns`
- `market_cap.csv`: `date`, `symbol`, `market_cap`
- `sector.csv`: `date`, `symbol`, plus one-hot sector columns
- `value.csv`: `date`, `symbol`, `book_price`, `sales_price`, `cf_price`

## Output Files

When `--output-dir` is used, the strategy writes:

- `factor_scores.csv`
- `factor_returns.csv`
- `residual_returns.csv`
- `weights.csv`
- `performance.csv`

## How To Read The Results

- `factor_scores.csv`:
  - `mom_score`, `sze_score`, and `val_score` are the style factor scores.
  - `raw_alpha` is the unscaled combination of the style scores.
  - `alpha_score` is the cross-sectional z-scored alpha used for trading.
- `weights.csv`:
  - Positive weights are longs.
  - Negative weights are shorts.
  - Weights are equal-weighted within each long and short bucket.
- `performance.csv`:
  - `daily_return` is the portfolio return for each date.
  - `positions` is the number of active holdings.
  - `equity_curve` is the compounded growth of the strategy.
- `factor_returns.csv`:
  - Shows estimated market, sector, and style factor returns by date.
- `residual_returns.csv`:
  - Shows the remaining asset-level return after the model factors are removed.

## Notes

- The project is intentionally lightweight and only depends on `numpy` and `polars`.
- The demo data is synthetic and intended to validate the workflow, not to represent live market performance.
- The current strategy is a simple educational long/short signal. It does not yet include transaction costs, slippage, or risk constraints.
