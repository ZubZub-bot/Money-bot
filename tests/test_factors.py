import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from forexbot.broker.base import AccountInfo, OpenTrade, Quote
from forexbot.evidence import (deflated_benchmark, evaluate, may_trade_real_money, probabilistic_sharpe,
                               _norm_ppf)
from forexbot.factors import (FactorConfig, backtest, carry_signals, drawdown_scale, fx_returns,
                              latest_target, overlay, session_weights, trend_signals, value_signals)
from forexbot.portfolio_engine import (TAG, PortfolioEngine, exposure_to_units, implied_fee,
                                       units_to_exposure)
from forexbot.sources import UNIVERSE

IDX = pd.bdate_range("2005-01-03", "2014-12-31")


def make_data(seed=3, drift=None):
    """Synthetic universe: EUR trends up, JPY trends down vs USD; others random."""
    rng = np.random.default_rng(seed)
    drift = drift or {"EUR_USD": 0.0004, "USD_JPY": 0.0004}
    prices = {}
    start = {"EUR_USD": 1.2, "GBP_USD": 1.6, "AUD_USD": 0.8, "NZD_USD": 0.7, "USD_JPY": 110.0,
             "USD_CHF": 1.1, "USD_CAD": 1.2}
    for inst in UNIVERSE:
        r = rng.normal(drift.get(inst, 0.0), 0.005, len(IDX))
        prices[inst] = start[inst] * np.exp(np.cumsum(r))
    months = pd.date_range("2004-01-01", "2015-01-01", freq="MS")
    rates = pd.DataFrame({"USD": 0.02, "EUR": 0.01, "GBP": 0.03, "JPY": 0.0, "CHF": 0.005,
                          "AUD": 0.05, "NZD": 0.06, "CAD": 0.025}, index=months)
    cpi = pd.DataFrame({c: 100 * (1.02 ** (np.arange(len(months)) / 12)) for c in rates}, index=months)
    return {"prices": pd.DataFrame(prices, index=IDX), "rates": rates, "cpi": cpi}


def test_fx_returns_flip_for_usd_base():
    p = pd.DataFrame({"EUR_USD": [1.0, 1.1], "USD_JPY": [100.0, 110.0]})
    r = fx_returns(p).iloc[1]
    assert r["EUR_USD"] == pytest.approx(0.1)          # EUR up 10%
    assert r["USD_JPY"] == pytest.approx(100 / 110 - 1)  # JPY down


def test_trend_signal_follows_the_trend():
    sig = trend_signals(**{k: v for k, v in make_data().items()}, cfg=FactorConfig()).dropna()
    assert (sig["EUR_USD"].iloc[-24:] > 0).mean() > 0.8     # EUR rising -> long EUR
    assert (sig["USD_JPY"].iloc[-24:] < 0).mean() > 0.8     # USD_JPY rising = JPY falling -> short JPY


def test_carry_longs_high_rates_and_respects_fee():
    d = make_data()
    sig = carry_signals(d["prices"], d["rates"], d["cpi"], FactorConfig(financing_fee=0.0)).iloc[-1]
    assert sig["NZD_USD"] > 0 and sig["AUD_USD"] > 0        # 6%, 5% vs USD 2%
    assert sig["USD_JPY"] < 0 and sig["USD_CHF"] < 0        # 0%, 0.5%: the two lowest
    assert sig["EUR_USD"] == 0
    # A 3.5% fee wipes out every trade except NZD (6-2=4%); AUD earns only 3%.
    sig2 = carry_signals(d["prices"], d["rates"], d["cpi"], FactorConfig(financing_fee=0.035)).iloc[-1]
    assert sig2["NZD_USD"] > 0 and sig2["AUD_USD"] == 0 and sig2["USD_JPY"] == 0


def test_value_shorts_currency_that_got_dear():
    d = make_data(drift={"EUR_USD": 0.0006})   # EUR rises in real terms -> expensive
    sig = value_signals(d["prices"], d["rates"], d["cpi"], FactorConfig()).dropna(how="all").iloc[-1]
    assert sig["EUR_USD"] < 0


def test_overlay_hits_vol_target_and_caps():
    cov = pd.DataFrame(np.diag([0.0001] * 2), index=["A", "B"], columns=["A", "B"])  # 1%/day each
    w = overlay(pd.Series({"A": 1.0, "B": 1.0}), cov, FactorConfig(target_vol=0.10))
    sigma = np.sqrt(w.values @ cov.values @ w.values * 252)
    assert sigma == pytest.approx(0.10)
    big = overlay(pd.Series({"A": 1.0, "B": 0.0}), cov / 10000, FactorConfig(max_gross_leverage=3))
    assert big.abs().sum() <= 1.0 + 1e-9   # per-pair cap 1x


def test_drawdown_brake():
    assert drawdown_scale(1.0, 1.0, 0.8) == 1.0
    assert drawdown_scale(0.9, 1.0, 0.8) == pytest.approx(0.5)
    assert drawdown_scale(0.7, 1.0, 0.8) == 0.25


def test_backtest_no_lookahead_and_costs():
    d = make_data()
    full = backtest("trend", d)
    cut = {**d, "prices": d["prices"].iloc[:1500]}
    part = backtest("trend", cut)
    assert np.allclose(full.returns.iloc[:1500].values, part.returns.values)
    assert full.costs.sum() > 0
    pricey = backtest("trend", d, FactorConfig(strategy="trend", cost_multiplier=3))
    assert pricey.returns.sum() < full.returns.sum()


def test_trend_profits_on_trending_data():
    res = backtest("trend", make_data(), FactorConfig(strategy="trend", financing_fee=0))
    assert res.returns.sum() > 0


def test_session_weights_follow_new_york_time_through_dst():
    idx = pd.DatetimeIndex(["2024-01-15 08:00", "2024-01-15 17:00", "2024-07-15 07:00",
                            "2024-07-15 16:00", "2024-07-13 08:00"], tz="UTC")
    w = session_weights(idx).tolist()
    # 03:00 NY winter = 08 UTC (short); 12:00 NY = 17 UTC (long); summer 03:00 NY = 07 UTC; Saturday flat
    assert w == [-1.0, 1.0, -1.0, 1.0, 0.0]


def test_psr_and_deflation():
    rng = np.random.default_rng(0)
    good = rng.normal(0.01, 0.02, 240)
    assert probabilistic_sharpe(good) > 0.99
    assert probabilistic_sharpe(rng.normal(0, 0.02, 240)) < 0.9
    assert deflated_benchmark([0.1]) == 0
    assert deflated_benchmark([0.1, 0.2, 0.3, 0.05]) > 0
    assert _norm_ppf(0.975) == pytest.approx(1.959964, abs=1e-5)


def test_evaluate_saves_verdict_and_gate(tmp_path):
    d = make_data()
    cfg = FactorConfig(strategy="trend", financing_fee=0)
    rep = evaluate("trend", d, cfg, evidence_dir=tmp_path, start="2006-01-01")
    assert rep["verdict"] in ("APPROVED", "PAPER ONLY") and len(rep["checks"]) == 5
    ok, why = may_trade_real_money(tmp_path, "trend", cfg)
    assert ok == rep["approved"]
    changed = FactorConfig(strategy="trend", financing_fee=0.01)
    assert may_trade_real_money(tmp_path, "trend", changed) == (False, "its settings changed since it was tested")
    assert may_trade_real_money(tmp_path, "carry", cfg)[0] is False


# --- live portfolio engine ---------------------------------------------------------

def test_units_conversion_roundtrip():
    assert exposure_to_units("EUR_USD", 0.5, 10_000, 1.25) == 4000           # 4000 EUR = 5000 USD
    assert exposure_to_units("USD_JPY", 0.5, 10_000, 150.0) == -5000         # long JPY = short USD_JPY
    assert units_to_exposure("USD_JPY", -5000, 10_000, 150.0) == pytest.approx(0.5)
    assert implied_fee(0.01, -0.06) == pytest.approx(0.025)


class FakeFred:
    def __init__(self, d):
        self.d = d

    def rates(self, ccys):
        return self.d["rates"]

    def cpi(self, ccys):
        return self.d["cpi"]


class PortfolioBroker:
    def __init__(self, d, fee=0.0):
        self.d, self.fee, self.orders, self.trades = d, fee, [], []

    def get_account(self):
        return AccountInfo(10_000, 10_000, "USD")

    def get_candles(self, inst, gran, count):
        c = self.d["prices"][inst].iloc[-count:]
        idx = c.index.tz_localize("UTC")
        return pd.DataFrame({"open": c.values, "high": c.values * 1.003, "low": c.values * 0.997,
                             "close": c.values}, index=idx)

    def get_open_trades(self):
        return list(self.trades)

    def market_order_simple(self, inst, units, tag, stop_loss=None):
        self.orders.append((inst, units, tag, stop_loss))
        self.trades.append(OpenTrade(str(len(self.orders)), inst, units, 1.0, 0.0, tag))
        return {}

    def get_financing(self, instruments):
        return {i: (-self.fee, -self.fee) for i in instruments}


def _engine(tmp_path, broker, d, dry_run, when=datetime(2015, 1, 5, 15, tzinfo=timezone.utc), **kw):
    return PortfolioEngine(broker, "trend", FactorConfig(strategy="trend", financing_fee=0), tmp_path,
                           tmp_path / "evidence", tmp_path, dry_run=dry_run, clock=lambda: when,
                           fred=FakeFred(d), **kw)


def test_portfolio_dry_run_rebalances_once_per_month(tmp_path):
    d = make_data()
    b = PortfolioBroker(d)
    eng = _engine(tmp_path, b, d, dry_run=True)
    orders = eng.step()
    assert orders and b.orders == []                     # dry run sends nothing
    target = latest_target("trend", d, FactorConfig(strategy="trend", financing_fee=0))
    eur = next(o for o in orders if o["instrument"] == "EUR_USD")
    assert eur["target_exposure"] == pytest.approx(target["EUR_USD"], abs=1e-3)
    assert eng.step() == []                              # same month: nothing more


def test_portfolio_real_orders_blocked_without_evidence(tmp_path):
    d = make_data()
    b = PortfolioBroker(d)
    assert _engine(tmp_path, b, d, dry_run=False).step() == [] and b.orders == []


def test_portfolio_real_orders_when_approved_and_fee_ok(tmp_path, monkeypatch):
    import forexbot.portfolio_engine as pe
    d = make_data()
    monkeypatch.setattr(pe, "may_trade_real_money", lambda *a: (True, "approved"))
    b = PortfolioBroker(d, fee=0.0)
    orders = _engine(tmp_path, b, d, dry_run=False).step()
    assert orders and len(b.orders) == len(orders)
    assert all(tag == TAG for _, _, tag, _ in b.orders)
    assert all(stop is not None for _, _, _, stop in b.orders)   # opening trades get a stop
    # Broker fee far above the tested 0% -> blocked
    b2 = PortfolioBroker(d, fee=0.03)
    assert _engine(tmp_path / "x", b2, d, dry_run=False).step() == [] and b2.orders == []


def test_evaluate_equity_curve_starts_at_one(tmp_path):
    rep = evaluate("trend", make_data(), FactorConfig(strategy="trend"), start="2008-01-01")
    first = next(iter(rep["equity_monthly"].values()))
    assert 0.9 < first < 1.1


def test_value_uses_cpi_up_to_18_months_old():
    d = make_data(drift={"EUR_USD": 0.0006})
    d["cpi"] = d["cpi"][d["cpi"].index <= "2014-01-01"]     # last CPI ~12 months before the end
    sig = value_signals(d["prices"], d["rates"], d["cpi"], FactorConfig())
    assert sig.iloc[-1].notna().all() and sig.iloc[-1].abs().sum() > 0
