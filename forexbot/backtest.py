"""Event-driven bar-by-bar backtester.

Assumptions (deliberately conservative):
  * Candles are mid prices indexed by candle *open* time. Bid/ask = mid -/+ half the spread.
  * A signal on candle i's close is filled at candle i+1's open (no look-ahead).
  * If both stop loss and take profit fall inside one candle, the stop is assumed hit first.
  * Gaps through a stop fill at the candle open (worse than the stop).
  * Open positions are closed at the session flatten time.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import Config
from .risk import RiskManager, pip_size, position_units, quote_to_account_rate
from .session import TradingSession
from .strategy import EmaRsiStrategy


@dataclass
class Position:
    instrument: str
    direction: int
    units: int
    entry_time: pd.Timestamp
    entry_price: float
    stop: float
    take_profit: float
    risk_amount: float


@dataclass
class ClosedTrade:
    instrument: str
    direction: int
    units: int
    entry_time: pd.Timestamp
    entry_price: float
    exit_time: pd.Timestamp
    exit_price: float
    reason: str
    pnl: float
    r_multiple: float


@dataclass
class BacktestResult:
    trades: list[ClosedTrade]
    equity: pd.Series
    initial_balance: float
    stats: dict = field(default_factory=dict)

    def trades_frame(self) -> pd.DataFrame:
        return pd.DataFrame([t.__dict__ for t in self.trades])


class Backtester:
    def __init__(self, cfg: Config, strategy: EmaRsiStrategy | None = None):
        self.cfg = cfg
        self.strategy = strategy or EmaRsiStrategy(cfg.strategy)
        self.session = TradingSession(cfg.session)

    def _conv(self, instrument: str, price: float) -> float:
        bt = self.cfg.backtest
        return quote_to_account_rate(instrument, price, bt.account_currency, bt.conversion_rates)

    def run(self, data: dict[str, pd.DataFrame]) -> BacktestResult:
        bt, rk = self.cfg.backtest, self.cfg.risk
        risk = RiskManager(rk.max_daily_loss_pct, rk.max_open_trades, rk.max_spread_pips)
        frames = {inst: self.strategy.compute(df) for inst, df in data.items()}
        timeline = sorted(set().union(*(f.index for f in frames.values())))

        balance = bt.initial_balance
        positions: dict[str, Position] = {}
        pending: dict[str, tuple[int, float, float]] = {}
        trades: list[ClosedTrade] = []
        equity_points: list[tuple[pd.Timestamp, float]] = []

        def commission(units: int) -> float:
            return bt.commission_per_100k * units / 100_000

        def close(pos: Position, t: pd.Timestamp, price: float, reason: str) -> None:
            nonlocal balance
            pnl = (price - pos.entry_price) * pos.direction * pos.units * self._conv(pos.instrument, price)
            pnl -= commission(pos.units)
            balance += pnl
            trades.append(ClosedTrade(
                pos.instrument, pos.direction, pos.units, pos.entry_time, pos.entry_price,
                t, price, reason, pnl, pnl / pos.risk_amount if pos.risk_amount else 0.0,
            ))
            del positions[pos.instrument]

        for t in timeline:
            dt = t.to_pydatetime()
            risk.update(self.session.trading_day(dt), balance)
            flatten = self.session.should_flatten(dt)

            for inst, f in frames.items():
                if t not in f.index:
                    continue
                bar = f.loc[t]
                hs = bt.spread_pips * pip_size(inst) / 2
                o, h, l = bar["open"], bar["high"], bar["low"]

                # 1) Session end: close at this bar's open.
                if inst in positions and flatten:
                    p = positions[inst]
                    close(p, t, o - hs if p.direction > 0 else o + hs, "session_end")

                # 2) Fill a pending entry at this bar's open.
                if inst in pending:
                    direction, stop_d, tp_d = pending.pop(inst)
                    ok, _ = risk.can_open(len(positions))
                    if ok and not flatten and self.session.in_entry_window(dt) and inst not in positions:
                        entry = o + hs if direction > 0 else o - hs
                        units = position_units(balance, rk.risk_per_trade_pct, stop_d, self._conv(inst, entry))
                        if units > 0:
                            balance -= commission(units)
                            positions[inst] = Position(
                                inst, direction, units, t, entry,
                                stop=entry - direction * stop_d,
                                take_profit=entry + direction * tp_d,
                                risk_amount=balance * rk.risk_per_trade_pct / 100,
                            )

                # 3) Stop loss / take profit inside this bar.
                if inst in positions:
                    p = positions[inst]
                    if p.direction > 0:  # long exits on the bid
                        bo, bl, bh = o - hs, l - hs, h - hs
                        if bo <= p.stop:
                            close(p, t, bo, "stop_gap")
                        elif bl <= p.stop:
                            close(p, t, p.stop, "stop")
                        elif bh >= p.take_profit:
                            close(p, t, p.take_profit, "take_profit")
                    else:  # short exits on the ask
                        ao, ah, al = o + hs, h + hs, l + hs
                        if ao >= p.stop:
                            close(p, t, ao, "stop_gap")
                        elif ah >= p.stop:
                            close(p, t, p.stop, "stop")
                        elif al <= p.take_profit:
                            close(p, t, p.take_profit, "take_profit")

                # 4) New signal at this bar's close -> fill next bar.
                if bar["signal"] != 0 and inst not in positions:
                    pending[inst] = (int(bar["signal"]), float(bar["stop_distance"]), float(bar["tp_distance"]))

            equity_points.append((t, balance))

        # Close anything still open at the last price.
        for inst, p in list(positions.items()):
            last_t = frames[inst].index[-1]
            last = frames[inst]["close"].iloc[-1]
            hs = bt.spread_pips * pip_size(inst) / 2
            close(p, last_t, last - hs if p.direction > 0 else last + hs, "end_of_data")
        if equity_points:
            equity_points[-1] = (equity_points[-1][0], balance)

        equity = pd.Series(dict(equity_points), dtype=float)
        result = BacktestResult(trades, equity, bt.initial_balance)
        result.stats = compute_stats(result)
        return result


def compute_stats(result: BacktestResult) -> dict:
    trades = result.trades
    eq = result.equity
    final = float(eq.iloc[-1]) if len(eq) else result.initial_balance
    stats = {
        "trades": len(trades),
        "initial_balance": round(result.initial_balance, 2),
        "final_balance": round(final, 2),
        "net_pnl": round(final - result.initial_balance, 2),
        "return_pct": round((final / result.initial_balance - 1) * 100, 2),
    }
    if not trades:
        return stats
    pnls = np.array([t.pnl for t in trades])
    wins, losses = pnls[pnls > 0], pnls[pnls <= 0]
    running_max = eq.cummax()
    drawdown = ((eq - running_max) / running_max).min() * 100
    daily = eq.groupby(eq.index.date).last().pct_change().dropna()
    sharpe = float(daily.mean() / daily.std() * np.sqrt(252)) if len(daily) > 1 and daily.std() > 0 else 0.0
    stats.update({
        "win_rate_pct": round(len(wins) / len(pnls) * 100, 1),
        "avg_win": round(float(wins.mean()), 2) if len(wins) else 0.0,
        "avg_loss": round(float(losses.mean()), 2) if len(losses) else 0.0,
        "profit_factor": round(float(wins.sum() / -losses.sum()), 2) if losses.sum() < 0 else float("inf"),
        "avg_r": round(float(np.mean([t.r_multiple for t in trades])), 2),
        "max_drawdown_pct": round(float(drawdown), 2),
        "sharpe_daily": round(sharpe, 2),
    })
    return stats
