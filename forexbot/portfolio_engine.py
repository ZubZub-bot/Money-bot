"""Live engine for the evidence-based factor strategies (monthly rebalancing).

Once per month (the first check in a new month) it:
  1. Downloads daily candles from OANDA and interest-rate / CPI data from FRED.
  2. Computes target exposures with exactly the same code the backtest uses.
  3. Compares them with the positions this bot holds (trades tagged ``forexbot-factor``)
     and sends market orders only for meaningful differences.
New positions get a wide catastrophic stop (3 x 20-day ATR); the main exit is the signal itself.

Real orders are only sent if the strategy passed the evidence test with these exact settings,
and OANDA's live financing fee is no higher than the fee it was tested with.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .broker.base import Broker
from .evidence import may_trade_real_money
from .factors import FactorConfig, latest_target
from .sources import UNIVERSE, Fred, foreign_ccy, usd_is_base

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
TAG = "forexbot-factor"


def implied_fee(long_rate: float, short_rate: float) -> float:
    """Broker fee per side: long = diff - fee and short = -diff - fee, so fee = -(long + short) / 2."""
    return max(0.0, -(long_rate + short_rate) / 2)


def exposure_to_units(instrument: str, exposure: float, nav: float, price: float) -> int:
    """Foreign-currency exposure (x NAV) -> signed OANDA units for this pair."""
    if usd_is_base(instrument):            # USD_JPY: long JPY = short the pair; units are USD
        return int(round(-exposure * nav))
    return int(round(exposure * nav / price))


def units_to_exposure(instrument: str, units: float, nav: float, price: float) -> float:
    if nav <= 0:
        return 0.0
    if usd_is_base(instrument):
        return -units / nav
    return units * price / nav


class PortfolioEngine:
    def __init__(self, broker: Broker, strategy: str, fcfg: FactorConfig, state_dir: Path,
                 evidence_dir: Path, fred_cache: Path, dry_run: bool = True, allow_unapproved: bool = False,
                 instruments: list[str] | None = None, poll_seconds: int = 300,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 fred: Fred | None = None):
        self.broker = broker
        self.strategy = strategy
        self.fcfg = fcfg
        self.dry_run = dry_run
        self.allow_unapproved = allow_unapproved
        self.instruments = instruments or list(UNIVERSE)
        self.poll_seconds = poll_seconds
        self.clock = clock
        self.state_path = Path(state_dir) / f"portfolio_{strategy}{'_dry' if dry_run else ''}.json"
        self.evidence_dir = Path(evidence_dir)
        self.fred = fred or Fred(fred_cache)
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}

    # ------------------------------------------------------------------ state
    def _save(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1))

    def _record_nav(self, now: datetime, nav: float) -> float:
        """Keep a year of daily NAV; return NAV / trailing-year peak (for the drawdown brake)."""
        hist = self.state.setdefault("nav", {})
        hist[f"{now:%Y-%m-%d}"] = nav
        for d in sorted(hist)[:-260]:
            del hist[d]
        return nav / max(hist.values())

    # ------------------------------------------------------------------ data
    def _data(self) -> tuple[dict, dict[str, float]]:
        closes, atr = {}, {}
        for inst in self.instruments:
            c = self.broker.get_candles(inst, "D", count=1800)
            if c.empty:
                raise RuntimeError(f"No daily candles for {inst}")
            closes[inst] = c["close"]
            tr = pd.concat([c["high"] - c["low"], (c["high"] - c["close"].shift()).abs(),
                            (c["low"] - c["close"].shift()).abs()], axis=1).max(axis=1)
            atr[inst] = float(tr.ewm(alpha=1 / 20, adjust=False).mean().iloc[-1])
        prices = pd.DataFrame(closes)
        prices.index = prices.index.tz_convert(None).normalize()
        prices = prices.ffill()
        ccys = ["USD"] + [foreign_ccy(i) for i in self.instruments]
        data = {"prices": prices, "rates": self.fred.rates(ccys), "cpi": self.fred.cpi(ccys)}
        return data, atr

    def bot_positions(self) -> dict[str, float]:
        pos = {i: 0.0 for i in self.instruments}
        for t in self.broker.get_open_trades():
            if t.tag == TAG and t.instrument in pos:
                pos[t.instrument] += t.units
        return pos

    # ------------------------------------------------------------------ checks
    def real_money_check(self) -> tuple[bool, str]:
        ok, reason = may_trade_real_money(self.evidence_dir, self.strategy, self.fcfg)
        if not ok:
            return False, f"Real orders blocked: {self.strategy} {reason}."
        try:
            fin = self.broker.get_financing(self.instruments)
            fees = [implied_fee(*v) for v in fin.values()]
            if fees and np.mean(fees) > self.fcfg.financing_fee + 0.0025:
                return False, (f"Real orders blocked: OANDA's financing fee is about {np.mean(fees):.2%} a year, "
                               f"above the {self.fcfg.financing_fee:.2%} the strategy was tested with.")
        except NotImplementedError:
            pass
        return True, "ok"

    # ------------------------------------------------------------------ main
    def step(self) -> list[dict]:
        now = self.clock()
        ny = now.astimezone(NY)
        account = self.broker.get_account()
        ratio = self._record_nav(now, account.nav)
        month = f"{ny:%Y-%m}"
        if self.state.get("last_rebalance") == month or ny.weekday() >= 5:
            self._save()
            return []

        if not self.dry_run and not self.allow_unapproved:
            ok, reason = self.real_money_check()
            if not ok:
                if self.state.get("last_refusal") != f"{ny:%Y-%m-%d}":
                    log.warning(reason + " Run it in dry-run, or re-test it on the Strategies page.")
                    self.state["last_refusal"] = f"{ny:%Y-%m-%d}"
                    self._save()
                return []

        data, atr = self._data()
        target = latest_target(self.strategy, data, self.fcfg, equity_peak_ratio=ratio)
        prices = data["prices"].iloc[-1]
        current = self.bot_positions()
        orders = []
        for inst in self.instruments:
            want = exposure_to_units(inst, float(target.get(inst, 0.0)), account.nav, float(prices[inst]))
            have = int(current.get(inst, 0))
            diff = want - have
            size = max(abs(want), abs(have))
            tiny = abs(units_to_exposure(inst, diff, account.nav, float(prices[inst]))) < 0.01
            if diff == 0 or tiny or (size and abs(diff) < self.fcfg.rebalance_threshold * size
                                     and np.sign(want) == np.sign(have)):
                continue
            opening = abs(want) > abs(have) and (np.sign(want) == np.sign(diff))
            stop = None
            if opening:
                direction = 1 if diff > 0 else -1
                stop = float(prices[inst]) - direction * 3 * atr[inst]
            order = {"instrument": inst, "units": diff, "target_units": want, "had_units": have,
                     "target_exposure": round(float(target.get(inst, 0.0)), 3), "stop_loss": stop,
                     "dry_run": self.dry_run}
            log.info("%s: %+d units (now %+d, target %+d = %+.0f%% of equity in %s)%s", inst, diff, have, want,
                     100 * order["target_exposure"], foreign_ccy(inst), " [DRY RUN]" if self.dry_run else "")
            if not self.dry_run:
                self.broker.market_order_simple(inst, diff, TAG, stop_loss=stop)
            orders.append(order)
        log.info("Rebalance for %s done: %d order(s). Next check: first trading day of next month.",
                 month, len(orders))
        self.state["last_rebalance"] = month
        self.state["last_target"] = {k: round(float(v), 4) for k, v in target.items()}
        self._save()
        return orders

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        stop_event = stop_event or threading.Event()
        log.info("Portfolio engine started: %s on %s, dry_run=%s", self.strategy, ", ".join(self.instruments),
                 self.dry_run)
        while not stop_event.is_set():
            try:
                self.step()
            except Exception:
                log.exception("Portfolio step failed; retrying next poll")
            stop_event.wait(self.poll_seconds)
        log.info("Portfolio engine stopped")
