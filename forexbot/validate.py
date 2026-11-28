"""Honest strategy validation: walk-forward optimisation + Monte Carlo.

Why: tuning parameters on a backtest and then quoting that backtest is the #1 way
traders fool themselves. A walk-forward test tunes on the past, then measures on data
the tuning never saw - which is what live trading actually is.

  timeline:  [ chunk0 | chunk1 | chunk2 | chunk3 | chunk4 ]
  fold 1:     train---  test--
  fold 2:     train------------  test--
  ...        (anchored: each fold trains on everything before its test chunk)

Results are measured in R (multiples of the amount risked), which is independent of
account size and compounding. Monte Carlo reshuffles the out-of-sample trades thousands
of times to show the range of outcomes and drawdowns you should be prepared for.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field, replace
from typing import Callable

import numpy as np
import pandas as pd

from .backtest import Backtester
from .config import Config, StrategyConfig
from .strategy import EmaRsiStrategy

Progress = Callable[[str, float], None]   # (message, fraction 0..1)


@dataclass
class FoldResult:
    fold: int
    train_start: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    params: dict
    train_score: float
    train_avg_r: float
    test_trades: int
    test_avg_r: float
    test_total_r: float


@dataclass
class ValidationReport:
    folds: list[FoldResult]
    oos_r: list[float]                 # out-of-sample R multiple of every trade
    summary: dict = field(default_factory=dict)
    monte_carlo: dict = field(default_factory=dict)
    verdict: str = ""


def param_grid(base: StrategyConfig, grid: dict[str, list]) -> list[StrategyConfig]:
    keys = list(grid)
    out = []
    for combo in itertools.product(*(grid[k] for k in keys)):
        sc = replace(base, **dict(zip(keys, combo)))
        if sc.ema_fast < sc.ema_slow:
            out.append(sc)
    return out


def r_stats(r: list[float] | np.ndarray) -> dict:
    r = np.asarray(r, dtype=float)
    n = len(r)
    if n == 0:
        return {"trades": 0, "avg_r": 0.0, "total_r": 0.0, "win_rate_pct": 0.0,
                "profit_factor": 0.0, "t_stat": 0.0, "p_value": 1.0}
    wins, losses = r[r > 0], r[r <= 0]
    sd = r.std(ddof=1) if n > 1 else 0.0
    t = float(r.mean() / sd * math.sqrt(n)) if sd > 0 else 0.0
    p = 0.5 * math.erfc(t / math.sqrt(2))   # one-sided: P(edge this good | true edge = 0)
    return {
        "trades": n,
        "avg_r": round(float(r.mean()), 3),
        "total_r": round(float(r.sum()), 2),
        "win_rate_pct": round(len(wins) / n * 100, 1),
        "profit_factor": round(float(wins.sum() / -losses.sum()), 2) if losses.sum() < 0 else float("inf"),
        "t_stat": round(t, 2),
        "p_value": round(p, 4),
    }


def score(r: np.ndarray, min_trades: int) -> float:
    """Parameter-selection score: t-statistic of mean R (rewards consistency, not luck)."""
    if len(r) < min_trades:
        return -math.inf
    sd = r.std(ddof=1)
    return float(r.mean() / sd * math.sqrt(len(r))) if sd > 0 else -math.inf


def _slice(data: dict[str, pd.DataFrame], start, end) -> dict[str, pd.DataFrame]:
    out = {}
    for k, df in data.items():
        part = df[(df.index >= start) & (df.index < end)]
        if len(part):
            out[k] = part
    return out


def _with_warmup(data, warmup_bars: int, start, end):
    """Data from ``warmup_bars`` before ``start`` up to ``end`` so indicators are ready."""
    out = {}
    for k, df in data.items():
        i0 = max(0, df.index.searchsorted(start) - warmup_bars)
        part = df.iloc[i0:df.index.searchsorted(end)]
        if len(part):
            out[k] = part
    return out


def _run_r(cfg: Config, sc: StrategyConfig, data, trade_from=None) -> np.ndarray:
    run_cfg = replace(cfg, strategy=sc)
    trades = Backtester(run_cfg, EmaRsiStrategy(sc)).run(data).trades
    if trade_from is not None:
        trades = [t for t in trades if t.entry_time >= trade_from]
    return np.array([t.r_multiple for t in trades], dtype=float)


def monte_carlo(r: list[float], risk_pct: float, runs: int = 5000, seed: int = 1) -> dict:
    """Bootstrap the trade sequence; returns distribution of return and max drawdown (%)."""
    r = np.asarray(r, dtype=float)
    if len(r) < 5:
        return {}
    rng = np.random.default_rng(seed)
    samples = rng.choice(r, size=(runs, len(r)), replace=True)
    equity = np.cumprod(1 + samples * risk_pct / 100, axis=1)
    final = (equity[:, -1] - 1) * 100
    peak = np.maximum.accumulate(equity, axis=1)
    max_dd = ((equity - peak) / peak).min(axis=1) * 100
    pct = lambda a, q: round(float(np.percentile(a, q)), 2)
    return {
        "runs": runs,
        "trades_per_run": len(r),
        "return_pct_p5": pct(final, 5),
        "return_pct_median": pct(final, 50),
        "return_pct_p95": pct(final, 95),
        "prob_loss_pct": round(float((final < 0).mean() * 100), 1),
        "max_drawdown_pct_median": pct(max_dd, 50),
        "max_drawdown_pct_p95": pct(max_dd, 5),   # 5th percentile of (negative) DD = bad case
    }


def walk_forward(cfg: Config, data: dict[str, pd.DataFrame],
                 progress: Progress | None = None) -> ValidationReport:
    v = cfg.validation
    progress = progress or (lambda msg, frac: None)
    combos = param_grid(cfg.strategy, v.grid)
    if not combos:
        raise ValueError("validation.grid produced no valid parameter sets")

    timeline = sorted(set().union(*(df.index for df in data.values())))
    if len(timeline) < 1000:
        raise ValueError("Not enough data for walk-forward testing (need well over 1000 candles)")
    edges = [timeline[int(i * (len(timeline) - 1) / (v.folds + 1))] for i in range(v.folds + 2)]
    edges[-1] = timeline[-1] + pd.Timedelta(seconds=1)
    warmup = max(EmaRsiStrategy(sc).min_bars for sc in combos)

    folds: list[FoldResult] = []
    oos: list[float] = []
    total_steps = v.folds * (len(combos) + 1)
    step = 0
    for k in range(1, v.folds + 1):
        train = _slice(data, edges[0], edges[k])
        best, best_score, best_r = None, -math.inf, np.array([])
        for sc in combos:
            step += 1
            progress(f"Fold {k}/{v.folds}: testing parameter set {combos.index(sc) + 1}/{len(combos)}",
                     step / total_steps)
            r = _run_r(cfg, sc, train)
            s = score(r, v.min_trades)
            if s > best_score:
                best, best_score, best_r = sc, s, r
        step += 1
        if best is None:
            progress(f"Fold {k}: no parameter set had {v.min_trades}+ trades; skipped", step / total_steps)
            continue
        test_data = _with_warmup(data, warmup, edges[k], edges[k + 1])
        r_test = _run_r(cfg, best, test_data, trade_from=edges[k])
        oos.extend(r_test.tolist())
        params = {key: getattr(best, key) for key in v.grid}
        folds.append(FoldResult(
            fold=k, train_start=edges[0], test_start=edges[k], test_end=edges[k + 1],
            params=params, train_score=round(best_score, 2),
            train_avg_r=round(float(best_r.mean()), 3) if len(best_r) else 0.0,
            test_trades=len(r_test),
            test_avg_r=round(float(r_test.mean()), 3) if len(r_test) else 0.0,
            test_total_r=round(float(r_test.sum()), 2),
        ))
        progress(f"Fold {k}: out-of-sample {len(r_test)} trades, avg {folds[-1].test_avg_r:+.3f}R",
                 step / total_steps)

    report = ValidationReport(folds, oos)
    report.summary = r_stats(oos)
    if folds:
        report.summary["in_sample_avg_r"] = round(float(np.mean([f.train_avg_r for f in folds])), 3)
    report.monte_carlo = monte_carlo(oos, cfg.risk.risk_per_trade_pct, v.monte_carlo_runs)
    report.verdict = verdict(report)
    progress("Done", 1.0)
    return report


def verdict(report: ValidationReport) -> str:
    s = report.summary
    if s["trades"] < 30:
        return (f"INCONCLUSIVE: only {s['trades']} out-of-sample trades. Use more history "
                "(a year or more) or more pairs before drawing any conclusion.")
    stable = sum(1 for f in report.folds if f.test_total_r > 0)
    msg = (f"{s['trades']} out-of-sample trades, average {s['avg_r']:+.3f}R per trade, "
           f"{stable}/{len(report.folds)} test periods profitable, p-value {s['p_value']}.")
    if s["avg_r"] <= 0:
        return "NO EDGE: the strategy lost money on unseen data. Do not trade it live. " + msg
    if s["p_value"] > 0.05 or stable < math.ceil(len(report.folds) * 0.75):
        return ("WEAK / UNPROVEN: some profit on unseen data, but it could easily be luck. "
                "Keep it on a practice account. " + msg)
    return ("PROMISING (not guaranteed): positive and statistically significant on unseen data. "
            "Next, run it on a practice account for several weeks and compare with these numbers. " + msg)
