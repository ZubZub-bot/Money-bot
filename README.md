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

## Evidence-based strategies (start here)

`reports/Evidence based forex strategies.md` reviews the published research on which FX
strategies make money after costs (notes in `research_notes/`). In short, the research
found no intraday approach that survives a retail spread. The slow factors have decades
of evidence:

| Strategy | Rule | Rebalances |
|---|---|---|
| **Trend** | Long currencies with a positive 12-month total return, short negative ones (Moskowitz, Ooi & Pedersen 2012) | monthly |
| **Carry** | Long the 2 highest-rate currencies, short the 2 lowest, only if they still earn after the broker's fee (Lustig et al. 2011); halved when FX volatility spikes | monthly |
| **Value** | Long the 2 cheapest, short the 2 dearest on the 5-year change in real exchange rate (Asness et al. 2013) | monthly |
| **Combined** | Equal-risk blend of all three, the research's recommendation | monthly |
| Session *(experimental)* | EUR/USD: short 03:00–09:00 and long 11:00–15:00 New York time (Breedon & Ranaldo 2013) | intraday |

All strategies trade the seven USD majors. They share one risk layer:
- a 10% annual volatility target;
- at most 3× gross leverage;
- a drawdown brake that cuts exposure as equity falls toward 80% of its one-year high;
- a wide 3×ATR emergency stop on new positions.

**Testing on real data** uses free Federal Reserve (FRED) data from 2001 to today:
daily exchange rates, interest rates and inflation. A strategy may send real orders only
if it passes all five checks:
1. The deflated Sharpe probability is at least 95%, so the edge is unlikely to be luck,
   even after allowing for how many variants were tried.
2. It is still profitable at double trading costs.
3. It is profitable in at least 3 of 4 sub-periods.
4. It is profitable over the last 5 years.
5. Its worst drawdown is under 35%.

Results from 2001 to November 2026 depend almost entirely on the broker's **financing
fee**:

| Fee per year | Trend | Carry | Value | Combined |
|---|---|---|---|---|
| 0.5% | Sharpe +0.07, paper only | **+0.36, passes** | +0.28, paper only | **+0.48, passes** (+3.6%/yr, −21% worst drawdown) |
| 2.5% (OANDA's published example) | −0.32 | +0.13 | −0.25 | −0.04, paper only |

The fee is charged on every open position, every day, and it turns a modest edge into a
loss. Check your broker's real rate before trading. The live engine reads OANDA's actual
financing rates and refuses real orders if they are higher than the rate the strategy
passed with. Expect live results to be about half the backtest: a Sharpe near 0.25, or
roughly +2% a year at 10% volatility, with long flat stretches. This is not a get-rich
strategy, and nothing here is guaranteed.

```bash
python -m forexbot research --fee 0.5                       # test all four (downloads FRED data)
python -m forexbot run --strategy combined --dry-run        # see what it would hold this month
python -m forexbot run --strategy combined                  # real orders, only if it passed
```

In the app, use the **Strategies** page to test them, then pick one on the **Trade** page.

## Desktop app (GUI)

Everything below is also available in a point-and-click app:

```bash
python -m forexbot.gui        # or double-click MoneyBot.pyw
```

| Tab | What it does |
|---|---|
| **Settings** | OANDA login (with a *Test connection* button), pairs, timeframe, and every strategy and risk setting, each with a one-line explanation |
| **Data** | Download history from OANDA, add your own CSVs, or use synthetic demo data |
| **Backtest** | Run a backtest, then see P/L, win rate, profit factor and drawdown, plus an equity chart and a table of every trade |
| **Validate** | Walk-forward test and Monte Carlo, ending in a plain-English verdict on whether there is a real edge (see below) |
| **Trade** | Start or stop the bot (dry run, or real orders), see live balance and open trades, read the activity log, and use the *Close all bot trades now* button |

Across the top of every page, a 24-hour band shows the Tokyo, London and
New York sessions, the bot's own entry window, and the current time. It also
says whether the bot can open trades right now. The app ships with the IBM
Plex fonts (SIL Open Font License, see `forexbot/fonts/`), so it looks the
same on every computer.

The app keeps its files in `~/MoneyBot/`: `config.yaml`, `.env` (your
credentials, never uploaded), `data/` and `logs/`. Starting a live
(real-money) account asks for confirmation first.

**Standalone app (no Python needed to run it).** Build it once on the
operating system you want to use:

```bash
pip install pyinstaller
python build_app.py     # -> dist/MoneyBot.exe (Windows) / dist/MoneyBot.app (macOS) / dist/MoneyBot (Linux)
```

On Linux the app needs Tk: `sudo apt install python3-tk`. The python.org
installers for Windows and macOS include it.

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

# 2b. Is there a real edge, or was the backtest luck/overfitting?
python -m forexbot validate --data EUR_USD=data/EUR_USD_M5.csv --data GBP_USD=data/GBP_USD_M5.csv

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

## "Will it make money?" How to find out honestly

No strategy guarantees profit. The **validate** command (and the Validate
tab) is the closest you can get to an honest answer before risking money:

1. **Walk-forward test.** The history is split into periods. For each
   period, the bot picks the best parameters using only the data *before*
   it, then trades the period it has never seen. Live trading works the
   same way. The gap between the in-sample and out-of-sample results shows
   how much of a normal backtest is overfitting.
2. **Statistics.** A p-value estimates how likely the out-of-sample result
   is to be plain luck.
3. **Monte Carlo.** The trades are reshuffled thousands of times to show a
   realistic range of returns, the chance of ending at a loss, and the
   drawdowns you should be ready for.
4. **Verdict:** `NO EDGE` / `WEAK / UNPROVEN` / `INCONCLUSIVE` /
   `PROMISING (not guaranteed)`. Only consider real money after
   **PROMISING** on a year or more of data across several pairs, followed
   by several weeks on a practice account with similar results.

Optional strategy features (try them in the validation grid, don't just
switch them on):
- `adx_min`: skip entries when ADX shows the trend is weak or choppy.
- `breakeven_at_r`: once a trade is +1R, move its stop to the entry price.
  This works in backtests and live (the bot moves the stop at OANDA).
- `slippage_pips`: backtests now include slippage, so results are not
  too optimistic.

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
  validate.py     walk-forward optimisation, significance, Monte Carlo
  gui.py          desktop app (Tkinter)
  engine.py       live trading loop
  broker/oanda.py OANDA v20 REST client
  data.py         CSV I/O, synthetic data
```

## Ideas for improving the strategy

- Skip trading around high-impact news (NFP, CPI, central bank decisions).
- Add a trailing stop.
- Run validation separately per pair, since each pair behaves differently.
