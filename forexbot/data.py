"""Loading/saving candle CSVs and generating synthetic data for demos and tests."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def load_csv(path: str | Path) -> pd.DataFrame:
    """CSV with columns time,open,high,low,close[,volume]; time parsed as UTC."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    missing = {"time", "open", "high", "low", "close"} - set(df.columns)
    if missing:
        raise ValueError(f"{path}: missing columns {sorted(missing)}")
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df.set_index("time").sort_index()


def save_csv(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index_label="time")


def synthetic_candles(start: str = "2025-01-06", days: int = 60, freq: str = "5min",
                      start_price: float = 1.10, vol: float = 0.00025, seed: int = 7) -> pd.DataFrame:
    """Random-walk candles with drifting trend regimes. FOR TESTING ONLY - not real market data."""
    rng = np.random.default_rng(seed)
    periods = int(days * 86400 / pd.Timedelta(freq).total_seconds())
    idx = pd.date_range(start, periods=periods, freq=freq, tz="UTC")
    idx = idx[idx.day_of_week < 5]
    n = len(idx)
    regime = np.repeat(rng.normal(0, vol / 4, n // 300 + 1), 300)[:n]
    rets = rng.normal(regime, vol)
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]])
    wiggle = np.abs(rng.normal(0, vol / 2, (2, n))) * close
    high = np.maximum(open_, close) + wiggle[0]
    low = np.minimum(open_, close) - wiggle[1]
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.integers(50, 500, n)}, index=pd.DatetimeIndex(idx, name="time"))
