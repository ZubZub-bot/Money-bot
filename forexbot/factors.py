"""Evidence-based FX strategies (see reports/Evidence based forex strategies.md).

Every strategy returns target *exposures to the foreign currency versus USD* as a fraction
of equity (+0.5 = long 50% of equity worth of EUR against USD, whatever way the OANDA pair
is quoted). A shared overlay then scales the whole book to a volatility target, caps
leverage and cuts exposure in drawdowns.

  trend      time-series momentum: sign of 12-month total return (Moskowitz, Ooi & Pedersen 2012)
  carry      long the 2 highest-yielding, short the 2 lowest, only if net financing > 0
             (Lustig, Roussanov & Verdelhan 2011), halved in FX volatility spikes
  value      long the 2 cheapest, short the 2 dearest on 5-year real-exchange-rate change
             (Asness, Moskowitz & Pedersen 2013; Menkhoff et al. 2017)
  combined   equal-risk blend of the three (recommended by the research)
  session    EUR/USD home-hours seasonal (Breedon & Ranaldo 2013) - experimental, hourly data

Signals use data up to the rebalance date's close; positions start the next day.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import FactorConfig
from .risk import pip_size
from .sources import foreign_ccy, usd_is_base

TRADING_DAYS = 252


# --------------------------------------------------------------------------- helpers
def fx_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Daily return of holding the foreign currency against USD."""
    out = {}
    for inst in prices:
        p = prices[inst]
        out[inst] = (p.shift(1) / p - 1) if usd_is_base(inst) else p.pct_change()
    return pd.DataFrame(out)


def ewma_vol(returns: pd.DataFrame, halflife: int) -> pd.DataFrame:
    return np.sqrt((returns ** 2).ewm(halflife=halflife, min_periods=halflife).mean() * TRADING_DAYS)


def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby([index.year, index.month]).max().values)


def daily_rate_diff(rates: pd.DataFrame, index: pd.DatetimeIndex, instruments) -> pd.DataFrame:
    """Foreign minus USD short rate per day, using last month's published average (no look-ahead)."""
    lagged = rates.copy()
    lagged.index = lagged.index + pd.offsets.MonthBegin(1)   # usable from the following month
    daily = lagged.reindex(lagged.index.union(index)).ffill().reindex(index)
    return pd.DataFrame({i: daily[foreign_ccy(i)] - daily["USD"] for i in instruments})


def _rank_long_short(score: pd.Series, n: int) -> pd.Series:
    score = score.dropna()
    w = pd.Series(0.0, index=score.index)
    if len(score) < 2 * n:
        return w
    order = score.sort_values()
    w[order.index[-n:]] = 1.0
    w[order.index[:n]] = -1.0
    return w


# --------------------------------------------------------------------------- signals
def trend_signals(prices, rates, cpi, cfg: FactorConfig) -> pd.DataFrame:
    """At each month end: average sign of the total-return over each lookback."""
    rets = fx_returns(prices).fillna(0)
    carry = daily_rate_diff(rates, prices.index, prices.columns).fillna(0) / TRADING_DAYS
    total = (1 + rets + carry).cumprod()
    me = month_ends(prices.index)
    sig = sum(np.sign(total / total.shift(21 * m) - 1) for m in cfg.trend_lookbacks_months)
    sig = sig / len(cfg.trend_lookbacks_months)
    need = 21 * max(cfg.trend_lookbacks_months)
    sig.iloc[:need] = np.nan
    return sig.reindex(me)


def carry_signals(prices, rates, cpi, cfg: FactorConfig) -> pd.DataFrame:
    diff = daily_rate_diff(rates, prices.index, prices.columns)
    me = month_ends(prices.index)
    rets = fx_returns(prices)
    basket_vol = rets.rolling(21).std().mean(axis=1) * np.sqrt(TRADING_DAYS)
    spike = basket_vol > cfg.carry_vol_spike * basket_vol.rolling(252, min_periods=126).median()
    rows = {}
    for d in me:
        score = diff.loc[d]
        w = _rank_long_short(score, cfg.carry_n)
        # Only keep positions that still earn after the broker's fee on that side.
        net = score * np.sign(w) - cfg.financing_fee
        w[(w != 0) & (net <= 0)] = 0.0
        if spike.get(d, False):
            w *= 0.5
        rows[d] = w
    return pd.DataFrame(rows).T.reindex(columns=prices.columns)


def value_signals(prices, rates, cpi, cfg: FactorConfig) -> pd.DataFrame:
    """Long cheap / short dear currencies by the change in real exchange rate over N years."""
    me = month_ends(prices.index)
    # CPI is published with a lag: use it 2 months later; drop values older than 18 months.
    c = cpi.copy()
    c.index = c.index + pd.offsets.MonthBegin(2)
    # One row per month, so the 18-month staleness limit really is 18 months.
    months = me.to_period("M").to_timestamp()
    c = c.resample("MS").last()
    c = c.reindex(c.index.union(months)).ffill(limit=18).reindex(months)
    c.index = me
    px = prices.reindex(me)
    rows = {}
    for d in me:
        score = {}
        for inst in prices.columns:
            f = foreign_ccy(inst)
            usd_per_f = 1 / px.at[d, inst] if usd_is_base(inst) else px.at[d, inst]
            rer = np.log(usd_per_f) + np.log(c.at[d, f]) - np.log(c.at[d, "USD"])
            score[inst] = rer
        rows[d] = pd.Series(score)
    rer = pd.DataFrame(rows).T
    value = -(rer - rer.shift(12 * cfg.value_years))
    return pd.DataFrame({d: _rank_long_short(value.loc[d], cfg.carry_n) for d in me}).T.reindex(
        columns=prices.columns)


SLEEVES = {"trend": trend_signals, "carry": carry_signals, "value": value_signals}


def raw_weights(name: str, prices, rates, cpi, cfg: FactorConfig) -> pd.DataFrame:
    """Month-end exposures before the portfolio overlay (inverse-vol, equal risk per sleeve)."""
    vol = ewma_vol(fx_returns(prices), cfg.vol_halflife_days).reindex(month_ends(prices.index))
    inv = (1 / vol).replace([np.inf], np.nan)
    names = ["trend", "carry", "value"] if name == "combined" else [name]
    total = None
    for n in names:
        sig = SLEEVES[n](prices, rates, cpi, cfg)
        w = (sig * inv).fillna(0)
        # Normalise each sleeve to unit gross so sleeves get comparable risk budgets.
        gross = w.abs().sum(axis=1).replace(0, np.nan)
        w = w.div(gross, axis=0).fillna(0)
        total = w if total is None else total.add(w, fill_value=0)
    return total / len(names)


def overlay(w: pd.Series, cov: pd.DataFrame, cfg: FactorConfig) -> pd.Series:
    """Scale to target volatility, then apply leverage and per-pair caps."""
    w = w.fillna(0)
    if w.abs().sum() == 0:
        return w
    sigma = float(np.sqrt(max(w.values @ cov.values @ w.values, 0) * TRADING_DAYS))
    if sigma > 0:
        w = w * cfg.target_vol / sigma
    w = w.clip(-cfg.max_pair_exposure, cfg.max_pair_exposure)
    gross = w.abs().sum()
    if gross > cfg.max_gross_leverage:
        w = w * cfg.max_gross_leverage / gross
    return w


def drawdown_scale(equity: float, peak: float, alpha: float) -> float:
    """Grossman-Zhou cushion: 1 at a new high, shrinking toward 0.25 near alpha x peak."""
    if alpha <= 0 or peak <= 0:
        return 1.0
    return float(np.clip((equity - alpha * peak) / ((1 - alpha) * peak), 0.25, 1.0))


# --------------------------------------------------------------------------- backtest
@dataclass
class FactorResult:
    returns: pd.Series            # daily net returns
    equity: pd.Series
    weights: pd.DataFrame         # daily exposures held
    costs: pd.Series              # daily trading-cost drag
    financing: pd.Series          # daily financing (+ earned / - paid)
    gross_returns: pd.Series      # price moves only


def backtest(name: str, data: dict, cfg: FactorConfig | None = None) -> FactorResult:
    cfg = cfg or FactorConfig(strategy=name)
    prices = data["prices"].dropna(how="all")
    instruments = list(prices.columns)
    rets = fx_returns(prices).fillna(0)
    raw = raw_weights(name, prices, data["rates"], data.get("cpi"), cfg)
    diff = daily_rate_diff(data["rates"], prices.index, instruments).fillna(0)
    cost_frac = pd.Series({
        i: (cfg.spread_pips.get(i, 2.0) / 2 + cfg.slippage_pips) * pip_size(i) * cfg.cost_multiplier
        for i in instruments})

    rebal_dates = set(raw.index[raw.abs().sum(axis=1) > 0])
    halflife = cfg.vol_halflife_days
    equity, peak = 1.0, 1.0
    eq_hist: list[float] = []
    held = pd.Series(0.0, index=instruments)
    out_ret, out_cost, out_fin, out_gross, out_w = [], [], [], [], []
    dates = prices.index
    ewm_cov = None
    lam = 0.5 ** (1 / halflife)
    for k, d in enumerate(dates):
        r = rets.iloc[k]
        # 1) P&L of positions held through today.
        gross = float((held * r).sum())
        dt = (d - dates[k - 1]).days if k else 1
        fin = float(((held * diff.iloc[k]) - held.abs() * cfg.financing_fee).sum() * dt / 365)
        # 2) Update covariance with today's returns (used only for tomorrow's sizing).
        x = r.values.reshape(-1, 1)
        ewm_cov = x @ x.T if ewm_cov is None else lam * ewm_cov + (1 - lam) * (x @ x.T)
        # 3) Rebalance at month end using information through today's close.
        cost = 0.0
        if d in rebal_dates and halflife < k < len(dates) - 1:  # no trade on the last data point
            target = overlay(raw.loc[d], pd.DataFrame(ewm_cov, index=instruments, columns=instruments), cfg)
            target *= drawdown_scale(equity * (1 + gross + fin), peak, cfg.drawdown_alpha)
            change = target - held
            small = change.abs() < cfg.rebalance_threshold * held.abs().clip(lower=1e-12)
            change[small & (target.abs() > 0) & (np.sign(target) == np.sign(held))] = 0
            px = prices.iloc[k]
            cost = float((change.abs() * cost_frac / px).sum())
            held = held + change
        net = gross + fin - cost
        equity *= 1 + net
        eq_hist.append(equity)
        peak = max(eq_hist[-cfg.drawdown_window_days:])
        out_ret.append(net); out_cost.append(cost); out_fin.append(fin); out_gross.append(gross)
        out_w.append(held.copy())
    idx = dates
    returns = pd.Series(out_ret, index=idx)
    return FactorResult(
        returns=returns, equity=(1 + returns).cumprod(),
        weights=pd.DataFrame(out_w, index=idx), costs=pd.Series(out_cost, index=idx),
        financing=pd.Series(out_fin, index=idx), gross_returns=pd.Series(out_gross, index=idx))


# --------------------------------------------------------------------------- latest target (live)
def latest_target(name: str, data: dict, cfg: FactorConfig, equity_peak_ratio: float = 1.0) -> pd.Series:
    """Target exposures for *now*, from data through the most recent close."""
    prices = data["prices"].dropna(how="all")
    raw = raw_weights(name, prices, data["rates"], data.get("cpi"), cfg)
    raw = raw[raw.abs().sum(axis=1) > 0]
    if raw.empty:
        return pd.Series(0.0, index=prices.columns)
    rets = fx_returns(prices).fillna(0)
    cov = rets.ewm(halflife=cfg.vol_halflife_days).cov().iloc[-len(prices.columns):]
    cov.index = cov.index.droplevel(0)
    target = overlay(raw.iloc[-1], cov.loc[prices.columns, prices.columns], cfg)
    return target * drawdown_scale(equity_peak_ratio, 1.0, cfg.drawdown_alpha)


# --------------------------------------------------------------------------- session (hourly)
def session_weights(index: pd.DatetimeIndex) -> pd.Series:
    """EUR/USD: short 03:00-09:00 New York, long 11:00-15:00 New York, flat otherwise."""
    ny = index.tz_convert("America/New_York") if index.tz is not None else index.tz_localize("UTC").tz_convert(
        "America/New_York")
    h = ny.hour
    w = np.where((h >= 3) & (h < 9), -1.0, np.where((h >= 11) & (h < 15), 1.0, 0.0))
    w[ny.dayofweek >= 5] = 0.0
    return pd.Series(w, index=index)


def backtest_session(close: pd.Series, cfg: FactorConfig | None = None,
                     instrument: str = "EUR_USD") -> FactorResult:
    """Hourly EUR/USD seasonal. ``close`` indexed by bar open time (UTC); position from bar t
    earns the return from close t to close t+1."""
    cfg = cfg or FactorConfig(strategy="session")
    w = session_weights(close.index) * min(cfg.target_vol / 0.07, cfg.max_gross_leverage)
    ret = close.pct_change().shift(-1).fillna(0)
    held = w
    gross = held * ret
    change = held.diff().abs().fillna(held.abs())
    cost_frac = (cfg.spread_pips.get(instrument, 1.0) / 2 + cfg.slippage_pips) * pip_size(instrument) \
        * cfg.cost_multiplier
    cost = change * cost_frac / close
    fin = pd.Series(0.0, index=close.index)  # intraday only: no overnight financing
    net = gross - cost
    return FactorResult(net, (1 + net).cumprod(), held.to_frame(instrument), cost, fin, gross)
