"""Position sizing, currency conversion and account-level risk limits."""
from __future__ import annotations

import logging
import math
from datetime import date

log = logging.getLogger(__name__)


def split_pair(instrument: str) -> tuple[str, str]:
    base, quote = instrument.split("_")
    return base, quote


def pip_size(instrument: str) -> float:
    return 0.01 if split_pair(instrument)[1] == "JPY" else 0.0001


def price_precision(instrument: str) -> int:
    """Decimal places OANDA accepts for order prices on this pair."""
    return 3 if split_pair(instrument)[1] == "JPY" else 5


def quote_to_account_rate(
    instrument: str, price: float, account_ccy: str, rates: dict[str, float] | None = None
) -> float:
    """Multiplier converting an amount in the pair's quote currency to account currency."""
    base, quote = split_pair(instrument)
    if quote == account_ccy:
        return 1.0
    if base == account_ccy:
        return 1.0 / price
    rates = rates or {}
    if f"{quote}_{account_ccy}" in rates:
        return rates[f"{quote}_{account_ccy}"]
    if f"{account_ccy}_{quote}" in rates:
        return 1.0 / rates[f"{account_ccy}_{quote}"]
    raise ValueError(
        f"Need a conversion rate for {quote}->{account_ccy} to trade {instrument}; "
        f"add {quote}_{account_ccy} or {account_ccy}_{quote} to backtest.conversion_rates"
    )


def position_units(balance: float, risk_pct: float, stop_distance: float, quote_to_account: float) -> int:
    """Units such that hitting the stop loses ``risk_pct`` % of ``balance``."""
    if stop_distance <= 0 or quote_to_account <= 0 or balance <= 0:
        return 0
    risk_amount = balance * risk_pct / 100.0
    loss_per_unit = stop_distance * quote_to_account
    return int(math.floor(risk_amount / loss_per_unit + 1e-9))  # epsilon guards float error


class RiskManager:
    """Daily loss circuit breaker and open-trade cap."""

    def __init__(self, max_daily_loss_pct: float, max_open_trades: int, max_spread_pips: float,
                 verbose: bool = True):
        self.verbose = verbose  # backtests pass False to avoid flooding the log
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_open_trades = max_open_trades
        self.max_spread_pips = max_spread_pips
        self.day: date | None = None
        self.day_start_equity: float = 0.0
        self.halted = False

    def update(self, today: date, equity: float) -> None:
        if today != self.day:
            self.day = today
            self.day_start_equity = equity
            if self.halted:
                log.log(logging.INFO if self.verbose else logging.DEBUG, "New trading day %s: daily loss halt reset", today)
            self.halted = False
        if not self.halted and self.day_start_equity > 0:
            loss_pct = (self.day_start_equity - equity) / self.day_start_equity * 100
            if loss_pct >= self.max_daily_loss_pct:
                self.halted = True
                log.log(
                    logging.WARNING if self.verbose else logging.DEBUG,
                    "Daily loss limit hit (%.2f%% >= %.2f%%): no new trades today",
                    loss_pct, self.max_daily_loss_pct,
                )

    def can_open(self, open_trades: int, spread_pips: float | None = None) -> tuple[bool, str]:
        if self.halted:
            return False, "daily loss limit reached"
        if open_trades >= self.max_open_trades:
            return False, f"max open trades ({self.max_open_trades}) reached"
        if spread_pips is not None and spread_pips > self.max_spread_pips:
            return False, f"spread {spread_pips:.1f} pips > max {self.max_spread_pips}"
        return True, "ok"
