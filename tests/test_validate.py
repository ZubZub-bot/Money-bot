import numpy as np
import pytest

from forexbot.config import Config, StrategyConfig
from forexbot.data import synthetic_candles
from forexbot.validate import (ValidationReport, monte_carlo, param_grid, r_stats, verdict,
                               walk_forward)


def test_param_grid_skips_invalid_combos():
    combos = param_grid(StrategyConfig(), {"ema_fast": [10, 60], "ema_slow": [50], "adx_min": [0, 20]})
    assert len(combos) == 2 and all(c.ema_fast == 10 for c in combos)


def test_r_stats_and_significance():
    s = r_stats([2, -1, 2, -1, 2, -1] * 20)
    assert s["trades"] == 120 and s["avg_r"] == pytest.approx(0.5)
    assert s["profit_factor"] == pytest.approx(2.0) and s["p_value"] < 0.01
    assert r_stats([1, -1] * 10)["p_value"] >= 0.4


def test_monte_carlo_losing_strategy_mostly_loses():
    mc = monte_carlo([-1, -1, 1.5] * 30, risk_pct=1.0, runs=2000)
    assert mc["prob_loss_pct"] > 80 and mc["return_pct_median"] < 0
    assert mc["max_drawdown_pct_p95"] <= mc["max_drawdown_pct_median"] <= 0


def _report(r, folds_profitable=4):
    rep = ValidationReport(folds=[], oos_r=r, summary=r_stats(r))
    rep.folds = [type("F", (), {"test_total_r": 1 if i < folds_profitable else -1})() for i in range(4)]
    return rep


def test_verdicts():
    assert verdict(_report([1.0] * 10)).startswith("INCONCLUSIVE")
    assert verdict(_report([-1, 0.5] * 40)).startswith("NO EDGE")
    assert verdict(_report([1, -1, 0.1] * 20)).startswith("WEAK")
    assert verdict(_report([2, -1, 2, -1, 2, -1] * 20)).startswith("PROMISING")
    assert verdict(_report([2, -1, 2, -1, 2, -1] * 20, folds_profitable=2)).startswith("WEAK")


def test_walk_forward_runs_end_to_end():
    cfg = Config()
    cfg.validation.folds = 2
    cfg.validation.min_trades = 3
    cfg.validation.monte_carlo_runs = 200
    cfg.validation.grid = {"stop_atr_mult": [1.5, 2.0]}
    seen = []
    rep = walk_forward(cfg, {"EUR_USD": synthetic_candles(days=60)}, lambda m, f: seen.append(f))
    assert rep.summary["trades"] == len(rep.oos_r)
    assert all(fr.test_start >= fr.train_start for fr in rep.folds)
    assert seen[-1] == 1.0 and rep.verdict
