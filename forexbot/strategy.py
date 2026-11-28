"""Trading strategy: EMA crossover in the direction of a long-term trend, confirmed by RSI.

Rules (evaluated on *completed* candles only, so there is no look-ahead):
  LONG  when fast EMA crosses above slow EMA, close > trend EMA, RSI in [long_min, long_max]
  SHORT when fast EMA crosses below slow EMA, close < trend EMA, RSI in [short_min, short_max]
Optional ADX filter: only trade when trend strength (ADX) >= adx_min.
Stops and targets are set as multiples of ATR so they adapt to volatility.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import StrategyConfig
from .indicators import adx, atr, ema, rsi

LONG = 1
SHORT = -1


@dataclass
class TradeSignal:
    direction: int          # LONG (+1) or SHORT (-1)
    time: pd.Timestamp      # close time of the candle that produced the signal
    stop_distance: float    # in price units
    tp_distance: float      # in price units


class EmaRsiStrategy:
    def __init__(self, cfg: StrategyConfig):
        if not cfg.ema_fast < cfg.ema_slow:
            raise ValueError("ema_fast must be smaller than ema_slow")
        self.cfg = cfg

    @property
    def min_bars(self) -> int:
        """Candles needed before indicators are fully warmed up."""
        return max(self.cfg.ema_trend, self.cfg.ema_slow, self.cfg.rsi_period, self.cfg.atr_period,
                   self.cfg.adx_period * 2) * 2

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        c = self.cfg
        out = df.copy()
        out["ema_fast"] = ema(out["close"], c.ema_fast)
        out["ema_slow"] = ema(out["close"], c.ema_slow)
        out["ema_trend"] = ema(out["close"], c.ema_trend)
        out["rsi"] = rsi(out["close"], c.rsi_period)
        out["atr"] = atr(out, c.atr_period)
        out["adx"] = adx(out, c.adx_period)

        above = out["ema_fast"] > out["ema_slow"]
        prev_above = above.shift(1, fill_value=False).astype(bool)
        valid = out[["ema_fast", "ema_slow", "ema_trend", "rsi", "atr"]].notna().all(axis=1)
        valid &= out["ema_slow"].shift(1).notna()
        if c.adx_min > 0:
            valid &= out["adx"].notna() & (out["adx"] >= c.adx_min)

        cross_up = above & ~prev_above
        cross_down = ~above & prev_above

        long_ok = (
            cross_up
            & (out["close"] > out["ema_trend"])
            & out["rsi"].between(c.rsi_long_min, c.rsi_long_max)
        )
        short_ok = (
            cross_down
            & (out["close"] < out["ema_trend"])
            & out["rsi"].between(c.rsi_short_min, c.rsi_short_max)
        )
        out["signal"] = np.select([long_ok & valid, short_ok & valid], [LONG, SHORT], 0)
        out["stop_distance"] = out["atr"] * c.stop_atr_mult
        out["tp_distance"] = out["atr"] * c.take_profit_atr_mult
        return out

    def latest_signal(self, candles: pd.DataFrame) -> TradeSignal | None:
        """Signal from the last row of a frame of completed candles, if any."""
        if len(candles) < self.min_bars:
            return None
        row = self.compute(candles).iloc[-1]
        if row["signal"] == 0:
            return None
        return TradeSignal(
            direction=int(row["signal"]),
            time=candles.index[-1],
            stop_distance=float(row["stop_distance"]),
            tp_distance=float(row["tp_distance"]),
        )
