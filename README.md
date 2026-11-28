# Money-bot: Forex day-trading bot

An automated intraday forex trading bot for the **OANDA v20 API**. It includes a
backtester, a dry-run mode, demo (practice) trading and live trading, plus risk
controls that are always on.

> **Read this first.** Most retail forex traders lose money, and automated
> strategies are no exception. The included strategy is a reasonable,
> well-known starting point, **not** a proven money-maker. Backtest it on real
> historical data, run it on a **practice account for weeks**, and never risk
> money you can't afford to lose. Leverage magnifies losses as much as gains.

## What it does

| Piece | Details |
|---|---|
| **Strategy** (`forexbot/strategy.py`) | Trend-following on 5-minute candles (configurable). **Long** when the 20 EMA crosses above the 50 EMA, price is above the 200 EMA, and RSI is between 50 and 70. **Short** is the mirror image. Uses completed candles only, so there is no look-ahead. |
| **Exits** | Stop loss at 1.5×ATR and take profit at 3×ATR (2:1 reward/risk), attached **on the broker side** at fill. Your trades stay protected if the bot crashes. |
| **Day trading** | New entries only between 07:00 and 16:00 UTC (London and New York sessions), Mon–Fri. Everything the bot opened is closed at 16:30, so nothing is held overnight. |
| **Position sizing** | Each trade risks a fixed % of the balance (default 0.5%). Sizing converts correctly for USD-quoted, USD-based (e.g. USD_JPY) and cross pairs. |
| **Risk limits** | A daily loss circuit breaker (default 2%) stops trading and goes flat for the rest of the day. Also: max open trades, max spread filter, one position per pair. |
| **Safety** | Only touches trades tagged `forexbot`, so your manual trades are left alone. A live account needs an explicit `--i-accept-the-risk` flag. `--dry-run` logs orders without sending them. |
| **Backtester** (`forexbot/backtest.py`) | Bar-by-bar with conservative fills: entry on the next bar's open, spread applied, stop assumed hit first when the stop and target fall in the same bar, and gaps fill at the worse price. |

## Setup

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml
cp .env.example .env      # then put your OANDA token + account id in .env
```

Get a free OANDA practice account and API token at oanda.com: open a demo
account, then go to *My Account → Manage API Access*. Keep
`broker.environment: practice` until you have real confidence in the bot.

## Usage

```bash
# 1. Download ~6 months of 5-minute history for the pairs in config.yaml
python -m forexbot fetch --days 180

# 2. Backtest on it
python -m forexbot backtest --data EUR_USD=data/EUR_USD_M5.csv \
                            --data GBP_USD=data/GBP_USD_M5.csv \
                            --data USD_JPY=data/USD_JPY_M5.csv \
                            --trades-out trades.csv

# 3. Watch what it *would* do against live prices, sending no orders
python -m forexbot run --dry-run

# 4. Trade the practice (demo-money) account
python -m forexbot run

# 5. Live money: set broker.environment: live, then
python -m forexbot run --i-accept-the-risk
```

`python -m forexbot backtest --synthetic` runs a smoke test on random
generated data. It checks that everything works, but **its numbers mean
nothing**.

Logs go to `logs/forexbot.log`. Stop the bot with Ctrl+C. Open trades keep
their broker-side stop loss and take profit.

Everything (pairs, timeframe, indicator periods, risk %, session hours) is in
`config.yaml`. See the comments in `config.example.yaml`.

## Running it continuously

The bot has to run during trading hours, on a machine that stays on (a small
VPS is ideal). For example, inside `tmux`/`screen`, or as a systemd service
running `python -m forexbot run` with the repo as the working directory.

## Tests

```bash
python -m pytest
```

The tests cover indicators, position sizing, currency conversion, session
windows, exact backtest fill logic (take profit, stop-first, gaps, spread,
session flatten), and the live engine against a fake broker: order bracketing,
dry run, spread and max-trade limits, the daily loss halt, flattening only bot
trades, and stale data. They also cover the OANDA request and response
handling.

## Project layout

```
forexbot/
  cli.py          command line (backtest / fetch / run)
  config.py       YAML + env-var config
  strategy.py     EMA crossover + RSI + ATR strategy
  indicators.py   EMA, RSI, ATR
  risk.py         sizing, pip math, daily loss breaker
  session.py      trading hours / flatten time
  backtest.py     backtester + statistics
  engine.py       live trading loop
  broker/oanda.py OANDA v20 REST client
  data.py         CSV I/O, synthetic data
```

## Ideas for improving the strategy

- Tune parameters per pair and timeframe. Use walk-forward testing, not a
  single optimised backtest, to avoid curve-fitting.
- Skip trading around high-impact news (NFP, CPI, central bank decisions).
- Add a trailing stop or a move-to-breakeven at +1R.
- Add an ADX filter to avoid choppy, trendless markets.
