import pandas as pd
import pytest

from forexbot.backtest import Backtester
from forexbot.config import Config
from forexbot.data import synthetic_candles
from forexbot.strategy import LONG, SHORT


class ScriptedStrategy:
    """Emits a fixed signal on chosen bars so fill logic can be tested exactly."""

    def __init__(self, signals: dict[int, int], stop=0.0010, tp=0.0020):
        self.signals, self.stop, self.tp = signals, stop, tp

    def compute(self, df):
        out = df.copy()
        out["signal"] = 0
        for i, s in self.signals.items():
            out.iloc[i, out.columns.get_loc("signal")] = s
        out["stop_distance"] = self.stop
        out["tp_distance"] = self.tp
        return out


def bars(rows, start="2025-01-06 08:00"):
    idx = pd.date_range(start, periods=len(rows), freq="5min", tz="UTC")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)


def make_cfg(spread=0.0):
    cfg = Config()
    cfg.backtest.spread_pips = spread
    cfg.backtest.slippage_pips = 0.0
    cfg.risk.risk_per_trade_pct = 1.0
    return cfg


def test_long_take_profit_hits_2r():
    df = bars([
        (1.1000, 1.1001, 1.0999, 1.1000),   # signal here
        (1.1000, 1.1005, 1.0995, 1.1003),   # fill @1.1000, SL 1.0990, TP 1.1020
        (1.1003, 1.1025, 1.1001, 1.1022),   # TP hit
    ])
    res = Backtester(make_cfg(), ScriptedStrategy({0: LONG})).run({"EUR_USD": df})
    assert len(res.trades) == 1
    t = res.trades[0]
    assert t.reason == "take_profit" and t.entry_price == pytest.approx(1.1000)
    assert t.units == 100_000  # $100 risk / 0.0010
    assert t.pnl == pytest.approx(200.0)
    assert t.r_multiple == pytest.approx(2.0)


def test_stop_wins_when_both_levels_in_same_bar():
    df = bars([
        (1.1000, 1.1001, 1.0999, 1.1000),
        (1.1000, 1.1030, 1.0980, 1.1000),   # both SL and TP touched -> assume SL
    ])
    res = Backtester(make_cfg(), ScriptedStrategy({0: LONG})).run({"EUR_USD": df})
    assert res.trades[0].reason == "stop"
    assert res.trades[0].pnl == pytest.approx(-100.0)


def test_short_with_spread_and_gap():
    df = bars([
        (1.1000, 1.1001, 1.0999, 1.1000),
        (1.1000, 1.1002, 1.0998, 1.1000),   # short fill at bid 1.09995
        (1.1030, 1.1035, 1.1025, 1.1030),   # gaps above stop -> fills at ask open
    ])
    res = Backtester(make_cfg(spread=1.0), ScriptedStrategy({0: SHORT})).run({"EUR_USD": df})
    t = res.trades[0]
    assert t.entry_price == pytest.approx(1.09995)
    assert t.reason == "stop_gap" and t.exit_price == pytest.approx(1.10305)
    assert t.pnl < -100  # gap made it worse than 1R


def test_no_entries_outside_session_and_flatten():
    # signal 15:50, fill 15:55 (inside window), flat bars until 16:30 flatten
    df = bars([(1.1000, 1.1001, 1.0999, 1.1000)] * 10, start="2025-01-06 15:50")
    res = Backtester(make_cfg(), ScriptedStrategy({0: LONG})).run({"EUR_USD": df})
    assert len(res.trades) == 1 and res.trades[0].reason == "session_end"
    assert res.trades[0].exit_time == pd.Timestamp("2025-01-06 16:30", tz="UTC")

    late = bars([(1.1, 1.1001, 1.0999, 1.1)] * 3, start="2025-01-06 16:00")
    res = Backtester(make_cfg(), ScriptedStrategy({0: LONG})).run({"EUR_USD": late})
    assert res.trades == []


def test_full_backtest_runs_on_synthetic_data():
    res = Backtester(Config()).run({"EUR_USD": synthetic_candles(days=30)})
    assert res.stats["trades"] == len(res.trades)
    assert res.stats["final_balance"] == pytest.approx(res.equity.iloc[-1], abs=0.01)
    for t in res.trades:  # every trade exits same day, inside the session rules
        assert t.exit_time.date() == t.entry_time.date() or t.reason == "end_of_data"


def test_slippage_costs_money():
    df = bars([
        (1.1000, 1.1001, 1.0999, 1.1000),
        (1.1000, 1.1001, 1.0985, 1.1000),   # stop hit
    ])
    cfg = make_cfg()
    cfg.backtest.slippage_pips = 0.5
    t = Backtester(cfg, ScriptedStrategy({0: LONG})).run({"EUR_USD": df}).trades[0]
    assert t.entry_price == pytest.approx(1.10005)
    assert t.exit_price == pytest.approx(1.09905 - 0.00005)
    assert t.pnl < -100


def test_breakeven_stop_moves_next_bar():
    df = bars([
        (1.1000, 1.1001, 1.0999, 1.1000),
        (1.1000, 1.1012, 1.0998, 1.1010),   # fill 1.1000, reaches +1.2R -> stop to entry
        (1.1010, 1.1011, 1.0995, 1.0996),   # falls back: out at breakeven, not -1R
    ])
    cfg = make_cfg()
    cfg.strategy.breakeven_at_r = 1.0
    t = Backtester(cfg, ScriptedStrategy({0: LONG}, stop=0.0010, tp=0.0030)).run({"EUR_USD": df}).trades[0]
    assert t.reason == "breakeven" and t.pnl == pytest.approx(0.0, abs=1e-6)
