"""Live/paper trading loop.

Each ``step``:
  1. Refresh account equity and the daily-loss circuit breaker.
  2. Outside session hours: close every trade this bot opened (day trading = flat overnight).
  3. For each instrument with a newly completed candle, ask the strategy for a signal,
     check spread and risk limits, size the position and send a market order with
     stop-loss and take-profit attached on fill (so the broker protects it even if the bot dies).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Callable

import pandas as pd

from .broker.base import Broker
from .config import Config
from .risk import RiskManager, pip_size, position_units, quote_to_account_rate
from .session import TradingSession
from .strategy import EmaRsiStrategy

log = logging.getLogger(__name__)

BOT_TAG = "forexbot"
GRANULARITY_SECONDS = {"S5": 5, "S10": 10, "S15": 15, "S30": 30, "M1": 60, "M2": 120, "M4": 240,
                       "M5": 300, "M10": 600, "M15": 900, "M30": 1800, "H1": 3600, "H2": 7200,
                       "H3": 10800, "H4": 14400, "H6": 21600, "H8": 28800, "H12": 43200, "D": 86400}


class TradingEngine:
    def __init__(self, cfg: Config, broker: Broker, dry_run: bool = False,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.cfg = cfg
        self.broker = broker
        self.dry_run = dry_run
        self.clock = clock
        self.strategy = EmaRsiStrategy(cfg.strategy)
        self.session = TradingSession(cfg.session)
        self.risk = RiskManager(cfg.risk.max_daily_loss_pct, cfg.risk.max_open_trades,
                                cfg.risk.max_spread_pips)
        self.last_candle: dict[str, pd.Timestamp] = {}
        self.bar_seconds = GRANULARITY_SECONDS.get(cfg.timeframe, 300)

    def bot_trades(self):
        return [t for t in self.broker.get_open_trades() if t.tag == BOT_TAG]

    def flatten(self, reason: str) -> None:
        for t in self.bot_trades():
            log.info("Closing trade %s %s (%s units): %s", t.id, t.instrument, t.units, reason)
            if not self.dry_run:
                self.broker.close_trade(t.id)

    def step(self) -> list[dict]:
        """Run one iteration. Returns the orders placed (or that would be, in dry-run)."""
        now = self.clock()
        account = self.broker.get_account()
        self.risk.update(self.session.trading_day(now), account.nav)

        if self.session.should_flatten(now):
            self.flatten("outside trading session")
            return []
        if self.risk.halted:
            # Optional: be extra defensive and close everything once the daily limit is hit.
            self.flatten("daily loss limit")
            return []

        open_trades = self.bot_trades()
        if self.cfg.strategy.breakeven_at_r > 0:
            self._manage_breakeven(open_trades)
        busy = {t.instrument for t in open_trades}
        orders: list[dict] = []
        for inst in self.cfg.instruments:
            try:
                order = self._process_instrument(inst, now, account, busy, len(open_trades) + len(orders))
            except Exception:  # keep trading other pairs if one fails
                log.exception("Error processing %s", inst)
                continue
            if order:
                orders.append(order)
        return orders

    def _manage_breakeven(self, trades) -> None:
        """Move a trade's stop to its entry price once it is +breakeven_at_r R in profit."""
        r = self.cfg.strategy.breakeven_at_r
        for t in trades:
            if t.stop_loss is None or t.units == 0:
                continue
            side = 1 if t.units > 0 else -1
            risk_dist = (t.price - t.stop_loss) * side
            if risk_dist <= 0:
                continue  # stop already at (or beyond) entry
            q = self.broker.get_quote(t.instrument)
            exit_price = q.bid if side > 0 else q.ask
            if (exit_price - t.price) * side >= r * risk_dist:
                log.info("%s trade %s at +%.1fR: moving stop to breakeven %.5f",
                         t.instrument, t.id, r, t.price)
                if not self.dry_run:
                    self.broker.set_stop_loss(t.id, t.instrument, t.price)

    def _process_instrument(self, inst, now, account, busy: set[str], open_count: int) -> dict | None:
        candles = self.broker.get_candles(inst, self.cfg.timeframe, count=self.strategy.min_bars + 50)
        if candles.empty:
            return None
        last = candles.index[-1]
        if self.last_candle.get(inst) == last:
            return None  # no new completed candle
        self.last_candle[inst] = last

        age = (now - (last + pd.Timedelta(seconds=self.bar_seconds))).total_seconds()
        if age > 3 * self.bar_seconds:
            log.debug("%s: last candle is stale (%.0fs old), market likely closed", inst, age)
            return None
        if not self.session.in_entry_window(now):
            return None
        if inst in busy:
            return None

        signal = self.strategy.latest_signal(candles)
        if signal is None:
            return None

        quote = self.broker.get_quote(inst)
        spread_pips = (quote.ask - quote.bid) / pip_size(inst)
        ok, reason = self.risk.can_open(open_count, spread_pips)
        side = "LONG" if signal.direction > 0 else "SHORT"
        if not ok:
            log.info("%s %s signal skipped: %s", inst, side, reason)
            return None

        entry = quote.ask if signal.direction > 0 else quote.bid
        conv = quote.quote_to_home or quote_to_account_rate(inst, entry, account.currency)
        units = position_units(account.balance, self.cfg.risk.risk_per_trade_pct, signal.stop_distance, conv)
        if units <= 0:
            log.info("%s %s signal skipped: position size is 0", inst, side)
            return None

        stop = entry - signal.direction * signal.stop_distance
        tp = entry + signal.direction * signal.tp_distance
        order = {"instrument": inst, "units": units * signal.direction, "stop_loss": stop,
                 "take_profit": tp, "entry_ref": entry, "dry_run": self.dry_run}
        log.info("%s %s %d units @~%.5f SL %.5f TP %.5f spread %.1fp%s", inst, side, units, entry,
                 stop, tp, spread_pips, " [DRY RUN]" if self.dry_run else "")
        if not self.dry_run:
            resp = self.broker.market_order(inst, units * signal.direction, stop, tp, BOT_TAG)
            fill = resp.get("orderFillTransaction", {})
            log.info("%s filled: price=%s tradeOpened=%s", inst, fill.get("price"),
                     (fill.get("tradeOpened") or {}).get("tradeID"))
        return order

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        """Poll until ``stop_event`` is set (or Ctrl+C)."""
        stop_event = stop_event or threading.Event()
        log.info("Engine started: %s on %s, dry_run=%s", self.cfg.instruments, self.cfg.timeframe, self.dry_run)
        while not stop_event.is_set():
            try:
                self.step()
            except Exception:
                log.exception("Step failed; retrying next poll")
            stop_event.wait(self.cfg.engine.poll_seconds)
        log.info("Engine stopped")
