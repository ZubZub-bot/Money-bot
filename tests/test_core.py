from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from forexbot.config import Config, SessionConfig, StrategyConfig
from forexbot.indicators import adx, atr, ema, rsi
from forexbot.risk import (RiskManager, pip_size, position_units, price_precision,
                           quote_to_account_rate)
from forexbot.session import TradingSession
from forexbot.strategy import LONG, SHORT, EmaRsiStrategy


def test_ema_matches_manual():
    s = pd.Series([1.0, 2, 3, 4, 5])
    out = ema(s, 3)
    k = 2 / 4
    expected = [1.0]
    for v in s[1:]:
        expected.append(v * k + expected[-1] * (1 - k))
    assert np.isnan(out.iloc[0]) and np.isnan(out.iloc[1])
    assert out.iloc[2:].tolist() == pytest.approx(expected[2:])


def test_rsi_extremes():
    up = pd.Series(np.arange(1, 40, dtype=float))
    down = up[::-1].reset_index(drop=True)
    assert rsi(up, 14).iloc[-1] == pytest.approx(100)
    assert rsi(down, 14).iloc[-1] == pytest.approx(0)


def test_atr_constant_range():
    df = pd.DataFrame({"high": [1.1] * 30, "low": [1.0] * 30, "close": [1.05] * 30})
    assert atr(df, 14).iloc[-1] == pytest.approx(0.1)


def test_pip_and_precision():
    assert pip_size("EUR_USD") == 0.0001 and pip_size("USD_JPY") == 0.01
    assert price_precision("EUR_USD") == 5 and price_precision("GBP_JPY") == 3


def test_quote_conversion():
    assert quote_to_account_rate("EUR_USD", 1.1, "USD") == 1.0
    assert quote_to_account_rate("USD_JPY", 150.0, "USD") == pytest.approx(1 / 150)
    assert quote_to_account_rate("EUR_GBP", 0.85, "USD", {"GBP_USD": 1.25}) == 1.25
    with pytest.raises(ValueError):
        quote_to_account_rate("EUR_GBP", 0.85, "USD")


def test_position_sizing_risks_exact_amount():
    # $10k, 1% risk = $100; 20 pip stop on EUR_USD = 0.0020 -> 50,000 units
    assert position_units(10_000, 1.0, 0.0020, 1.0) == 50_000
    # USD_JPY at 150, 20 pip stop = 0.20 JPY/unit = 0.001333 USD/unit -> 75,000 units
    assert position_units(10_000, 1.0, 0.20, 1 / 150) == 75_000
    assert position_units(10_000, 1.0, 0.0, 1.0) == 0


def test_risk_manager_daily_halt_and_reset():
    rm = RiskManager(max_daily_loss_pct=2.0, max_open_trades=2, max_spread_pips=2.0)
    rm.update(date(2025, 1, 6), 10_000)
    assert rm.can_open(0, 1.0)[0]
    assert not rm.can_open(2, 1.0)[0]
    assert not rm.can_open(0, 3.0)[0]
    rm.update(date(2025, 1, 6), 9_799)
    assert rm.halted and not rm.can_open(0)[0]
    rm.update(date(2025, 1, 7), 9_799)
    assert not rm.halted


def test_session_window():
    s = TradingSession(SessionConfig(start="07:00", end="16:00", flatten_at="16:30"))
    mon = lambda h, m=0: datetime(2025, 1, 6, h, m, tzinfo=timezone.utc)
    assert s.in_entry_window(mon(7)) and not s.in_entry_window(mon(16))
    assert not s.should_flatten(mon(16, 15)) and s.should_flatten(mon(16, 30))
    assert s.should_flatten(mon(3))
    sat = datetime(2025, 1, 11, 10, tzinfo=timezone.utc)
    assert s.should_flatten(sat) and not s.in_entry_window(sat)


def _frame(closes):
    idx = pd.date_range("2025-01-06", periods=len(closes), freq="5min", tz="UTC")
    c = np.asarray(closes, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 0.0002, "low": c - 0.0002, "close": c}, index=idx)


def test_strategy_signals_on_crossovers_with_trend():
    cfg = StrategyConfig(ema_fast=3, ema_slow=6, ema_trend=10, rsi_period=5,
                         rsi_long_min=0, rsi_long_max=100, rsi_short_min=0, rsi_short_max=100)
    strat = EmaRsiStrategy(cfg)
    # Long uptrend, a dip (fast crosses below slow), then resumption (cross back up above trend).
    closes = list(np.linspace(1.0, 1.1, 40)) + list(np.linspace(1.1, 1.095, 4)) + list(np.linspace(1.095, 1.12, 10))
    out = strat.compute(_frame(closes))
    assert (out["signal"] == LONG).any()
    first_long = out.index[out["signal"] == LONG][0]
    assert out.loc[first_long, "close"] > out.loc[first_long, "ema_trend"]
    # Mirror image produces a short.
    out2 = strat.compute(_frame([2.2 - c for c in closes]))
    assert (out2["signal"] == SHORT).any()


def test_strategy_has_no_lookahead():
    cfg = StrategyConfig()
    strat = EmaRsiStrategy(cfg)
    from forexbot.data import synthetic_candles
    df = synthetic_candles(days=10)
    full = strat.compute(df)["signal"]
    cut = 1500
    partial = strat.compute(df.iloc[:cut])["signal"]
    assert (full.iloc[:cut].values == partial.values).all()


def test_adx_high_in_trend_low_in_chop():
    n = 200
    trend = pd.DataFrame({"close": np.linspace(1, 2, n)})
    trend["high"], trend["low"] = trend["close"] + 0.001, trend["close"] - 0.001
    chop_c = 1 + 0.01 * np.tile([1, -1], n // 2)
    chop = pd.DataFrame({"close": chop_c, "high": chop_c + 0.005, "low": chop_c - 0.005})
    assert adx(trend, 14).iloc[-1] > 50
    assert adx(chop, 14).iloc[-1] < 20


def test_adx_filter_reduces_signals():
    from forexbot.data import synthetic_candles
    df = synthetic_candles(days=20)
    base = EmaRsiStrategy(StrategyConfig()).compute(df)["signal"].abs().sum()
    filt = EmaRsiStrategy(StrategyConfig(adx_min=25)).compute(df)["signal"].abs().sum()
    assert 0 <= filt < base


def test_config_roundtrip_excludes_secrets(tmp_path):
    from forexbot.config import load_config, save_config, save_env
    cfg = Config()
    cfg.broker.api_token = "SECRET"
    cfg.strategy.adx_min = 22
    cfg.instruments = ["USD_JPY"]
    save_config(cfg, tmp_path / "c.yaml")
    assert "SECRET" not in (tmp_path / "c.yaml").read_text()
    save_env(tmp_path / ".env", "tok123", "acct-9")
    loaded = load_config(tmp_path / "c.yaml", env_path=tmp_path / ".env")
    assert loaded.strategy.adx_min == 22 and loaded.instruments == ["USD_JPY"]
    assert loaded.broker.api_token == "tok123" and loaded.broker.account_id == "acct-9"
