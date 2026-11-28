"""Evidence test: decides whether a strategy may send real orders.

A strategy is APPROVED only if ALL of these hold on real historical data:
  1. Probabilistic / Deflated Sharpe Ratio >= 0.95: the edge is unlikely to be luck, adjusted for
     fat tails and for how many variants have been tried (Bailey & Lopez de Prado 2012, 2014).
  2. Still profitable (Sharpe > 0) when trading costs are doubled.
  3. Profitable in at least 3 of 4 sub-periods (not one lucky era).
  4. Profitable over the most recent 5 years (the edge hasn't decayed away).
  5. Worst drawdown smaller than 35%.
Everything else is PAPER ONLY: the app will run it in dry-run mode but not with real money.

Expected live Sharpe is reported after a 50% haircut: live results typically fall 50-75% short
of backtests (Suhonen, Lennkh & Perez 2017; McLean & Pontiff 2016).
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .factors import FactorConfig, FactorResult, backtest, backtest_session

EULER_GAMMA = 0.5772156649015329
HAIRCUT = 0.5
STRATEGY_INFO = {
    "combined": ("Trend + carry + value", "Monthly. Recommended by the research: the three sleeves crash at "
                 "different times."),
    "trend": ("Trend following", "Monthly. Sign of 12-month return; a century of evidence, weak in the 2010s."),
    "carry": ("Carry", "Monthly. Long high-rate, short low-rate currencies; crash-prone; fee-sensitive."),
    "value": ("Value", "Monthly. Cheap vs dear on 5-year real exchange rate; a diversifier."),
    "session": ("EUR/USD session pattern", "Intraday. Experimental; needs hourly data; costs likely exceed "
                "the edge."),
}


def _norm_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def _norm_ppf(p: float) -> float:
    """Inverse normal CDF (Acklam's rational approximation, |error| < 1.2e-9)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    lo, hi = 0.02425, 1 - 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > hi:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def probabilistic_sharpe(returns: np.ndarray, sr_benchmark: float = 0.0) -> float:
    """P(true Sharpe > benchmark) given sample length, skewness and kurtosis (per-period units)."""
    r = np.asarray(returns, dtype=float)
    n = len(r)
    if n < 3 or r.std(ddof=1) == 0:
        return 0.0
    sr = r.mean() / r.std(ddof=1)
    z = (r - r.mean()) / r.std(ddof=0)
    skew = float(np.mean(z ** 3))
    kurt = float(np.mean(z ** 4))          # non-excess (normal = 3)
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    if denom <= 0:
        return 0.0
    return _norm_cdf((sr - sr_benchmark) * math.sqrt(n - 1) / math.sqrt(denom))


def deflated_benchmark(trial_sharpes: list[float]) -> float:
    """Expected max Sharpe of N unskilled trials (per-period units); 0 for a single trial."""
    n = len(trial_sharpes)
    if n < 2:
        return 0.0
    var = float(np.var(trial_sharpes, ddof=1))
    return math.sqrt(var) * ((1 - EULER_GAMMA) * _norm_ppf(1 - 1 / n)
                             + EULER_GAMMA * _norm_ppf(1 - 1 / (n * math.e)))


def _sharpe(x: pd.Series, periods: int) -> float:
    return float(x.mean() / x.std() * math.sqrt(periods)) if len(x) > 2 and x.std() > 0 else 0.0


def metrics(res: FactorResult, periods: int = 252) -> dict:
    x = res.returns
    eq = (1 + x).cumprod()
    years = len(x) / periods
    yearly = (1 + x).groupby(x.index.year).prod() - 1
    return {
        "start": f"{x.index[0]:%Y-%m-%d}", "end": f"{x.index[-1]:%Y-%m-%d}",
        "cagr_pct": round((eq.iloc[-1] ** (1 / years) - 1) * 100, 2) if years > 0 else 0.0,
        "vol_pct": round(float(x.std() * math.sqrt(periods)) * 100, 2),
        "sharpe": round(_sharpe(x, periods), 2),
        "max_drawdown_pct": round(float((eq / eq.cummax() - 1).min()) * 100, 1),
        "worst_year_pct": round(float(yearly.min()) * 100, 1),
        "positive_years_pct": round(float((yearly > 0).mean()) * 100, 0),
        "cost_drag_pct_yr": round(float(res.costs.mean() * periods) * 100, 2),
        "financing_pct_yr": round(float(res.financing.mean() * periods) * 100, 2),
        "avg_gross_leverage": round(float(res.weights.abs().sum(axis=1).mean()), 2),
    }


def config_hash(cfg: FactorConfig) -> str:
    return hashlib.sha1(json.dumps(asdict(cfg), sort_keys=True, default=str).encode()).hexdigest()[:10]


class TrialRegistry:
    """Every distinct configuration ever tested, per strategy - needed to deflate the Sharpe."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {}

    def record(self, strategy: str, key: str, monthly_sharpe: float) -> list[float]:
        trials = self.data.setdefault(strategy, {})
        trials[key] = monthly_sharpe
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1))
        return list(trials.values())


def evaluate(strategy: str, data: dict, cfg: FactorConfig | None = None, evidence_dir: Path | None = None,
             start: str = "2001-01-01", progress=None) -> dict:
    """Run the full evidence test and (optionally) save the verdict for the live engine."""
    progress = progress or (lambda msg, frac=None: None)
    cfg = cfg or FactorConfig(strategy=strategy)
    periods = 252

    def run(c: FactorConfig) -> FactorResult:
        if strategy == "session":
            close = data["hourly_close"]
            return backtest_session(close, c)
        res = backtest(strategy, data, c)
        keep = res.returns.index >= start
        rets = res.returns[keep]
        return FactorResult(rets, (1 + rets).cumprod(), res.weights[keep], res.costs[keep],
                            res.financing[keep], res.gross_returns[keep])

    if strategy == "session":
        periods = 24 * 260
    progress(f"Backtesting {strategy}…", 0.1)
    base = run(cfg)
    progress("Stress-testing costs…", 0.4)
    stressed = run(replace(cfg, cost_multiplier=2.0))
    fee_curve = {}
    if strategy != "session":
        for fee in (0.0, 0.01, 0.025):
            progress(f"Financing fee {fee:.1%}…", 0.5 + fee * 10)
            fee_curve[f"{fee:.3f}"] = round(_sharpe(run(replace(cfg, financing_fee=fee)).returns, periods), 2)

    x = base.returns
    monthly = (1 + x).groupby([x.index.year, x.index.month]).prod() - 1
    m_sr = float(monthly.mean() / monthly.std()) if monthly.std() > 0 else 0.0
    trials = [m_sr]
    if evidence_dir is not None:
        trials = TrialRegistry(Path(evidence_dir) / "trials.json").record(strategy, config_hash(cfg), m_sr)
    psr = probabilistic_sharpe(monthly.values, deflated_benchmark(trials))

    chunks = np.array_split(np.arange(len(x)), 4)
    sub = [round(_sharpe(x.iloc[c], periods), 2) for c in chunks]
    last5 = x[x.index >= x.index[-1] - pd.DateOffset(years=5)]
    m = metrics(base, periods)
    checks = {
        "Edge unlikely to be luck (deflated Sharpe probability ≥ 95%)": psr >= 0.95,
        "Profitable with double trading costs": _sharpe(stressed.returns, periods) > 0,
        "Profitable in at least 3 of 4 periods": sum(s > 0 for s in sub) >= 3,
        "Profitable over the last 5 years": _sharpe(last5, periods) > 0,
        "Worst drawdown under 35%": m["max_drawdown_pct"] > -35,
    }
    approved = all(checks.values())
    report = {
        "strategy": strategy,
        "tested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config_hash": config_hash(cfg),
        "financing_fee": cfg.financing_fee,
        "metrics": m,
        "deflated_sharpe_probability": round(psr, 3),
        "trials": len(trials),
        "sharpe_double_costs": round(_sharpe(stressed.returns, periods), 2),
        "sharpe_by_period": sub,
        "sharpe_last_5y": round(_sharpe(last5, periods), 2),
        "sharpe_by_financing_fee": fee_curve,
        "expected_live_sharpe": round(m["sharpe"] * HAIRCUT, 2),
        "checks": checks,
        "approved": approved,
        "verdict": "APPROVED" if approved else "PAPER ONLY",
        "equity_monthly": {f"{d:%Y-%m}": round(float(v), 4)
                           for d, v in base.equity.resample("ME").last().items()},
    }
    if evidence_dir is not None:
        path = Path(evidence_dir) / f"{strategy}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=1))
    progress("Done", 1.0)
    return report


def load_verdict(evidence_dir: Path, strategy: str, max_age_days: int = 90) -> dict | None:
    path = Path(evidence_dir) / f"{strategy}.json"
    if not path.exists():
        return None
    rep = json.loads(path.read_text())
    tested = datetime.fromisoformat(rep["tested_at"])
    rep["stale"] = (datetime.now(timezone.utc) - tested).days > max_age_days
    return rep


def may_trade_real_money(evidence_dir: Path, strategy: str, cfg: FactorConfig) -> tuple[bool, str]:
    rep = load_verdict(evidence_dir, strategy)
    if rep is None:
        return False, "it has not been tested on real data yet"
    if rep["stale"]:
        return False, "its last test is more than 90 days old"
    if rep["config_hash"] != config_hash(cfg):
        return False, "its settings changed since it was tested"
    if not rep["approved"]:
        failed = [k for k, ok in rep["checks"].items() if not ok]
        return False, "it failed: " + "; ".join(failed)
    return True, "approved"
