# Factor Model Trading Strategy

This project is a lightweight factor-model trading strategy built around the copied Toraniko factor code in `model/`. The top-level entry point is `run.py`, which can run either on a built-in synthetic demo dataset or on your own CSV files.

## Project Structure

- `run.py`: top-level CLI shell for running the full pipeline.
- `strategy.py`: strategy logic that builds factor scores, estimates factor returns, forms portfolio weights, and backtests performance.
- `model/`: Toraniko-style factor model code.
- `dummy_data/`: sample output from `run.py --demo`.
- `requirements.txt`: minimal dependencies needed to run the project.

## How The Code Fits Together

If you are new to factor models, the easiest way to think about this project is as a pipeline with four stages:

1. Collect input data.
2. Turn raw data into factor signals.
3. Convert signals into trades.
4. Measure how those trades performed.

`run.py` is the entry point. It does not contain the trading logic itself. Instead, it reads command line arguments and calls functions in `strategy.py`.

`strategy.py` is the main coordinator. It combines the model code from `model/` into one workflow:

- build factor scores
- estimate factor returns
- create portfolio weights
- backtest the result

The `model/` folder contains the reusable math and factor-model pieces copied from Toraniko. Those functions do the lower-level work, while `strategy.py` decides how to use them for a trading strategy.

## Factor Model Logic

The workflow is:

1. Load asset returns, market cap, sector membership, and value inputs.
2. Build style factor scores.
3. Combine the style scores into one alpha signal.
4. Estimate factor returns and residual returns.
5. Turn the alpha signal into a long/short portfolio.
6. Backtest the portfolio against the input return series.

### 1. Load data

The strategy expects daily cross-sectional data. That means each row is one symbol on one date.

- `returns.csv` holds the actual asset returns.
- `market_cap.csv` holds company size information.
- `sector.csv` tells the model which sector each asset belongs to.
- `value.csv` holds accounting/valuation inputs.

### 2. Build factor scores

This project uses three style factors:

- `factor_mom`: momentum, which looks at how the asset performed in the recent past.
- `factor_sze`: size, which favors smaller companies.
- `factor_val`: value, which compares book, sales, and cash-flow style ratios.

Each factor function turns raw columns into a score per symbol per date. A higher score means a stronger signal for that factor.

### 3. Combine scores into alpha

In `strategy.py`, the three style scores are averaged into `raw_alpha`, then normalized into `alpha_score`.

This is important because raw factor scores can live on different scales. Normalizing them makes the signal easier to compare across symbols on the same date.

### 4. Estimate factor returns

The Toraniko model in `model/model.py` estimates how much return came from:

- the market
- sector exposure
- style exposure

Anything left over after that is treated as residual return.

In simple terms, the model asks:

“How much of this stock’s move was due to broad market behavior, sector behavior, or style behavior, and how much was just stock-specific noise?”

### 5. Create trades

The strategy turns `alpha_score` into a very simple long/short book:

- buy the strongest names
- short the weakest names
- keep the portfolio roughly balanced

This is a basic educational construction, not a production-ready risk-managed portfolio.

### 6. Backtest performance

The backtest multiplies the portfolio weights by the asset returns for each day.

That gives:

- `daily_return`: return of the strategy for that day
- `equity_curve`: what your capital would look like if you compounded those returns over time
- `positions`: how many names were active that day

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

## Beginner Mental Model

If you only know Python basics, here is the shortest mental model:

- `run.py` is the script you execute.
- `strategy.py` is where the trading logic lives.
- `model/` is the math engine underneath.
- CSV files are the input and output data.
- The strategy reads tables, adds new calculated columns, makes a portfolio, and then checks the result.

You do not need to understand every line of the Toraniko code to use the project. The most important idea is that raw stock data goes in, factor scores are calculated, trades are built from those scores, and the output files show whether the strategy made or lost money.

## Notes

- The project is intentionally lightweight and only depends on `numpy` and `polars`.
- The demo data is synthetic and intended to validate the workflow, not to represent live market performance.
- The current strategy is a simple educational long/short signal. It does not yet include transaction costs, slippage, or risk constraints.
