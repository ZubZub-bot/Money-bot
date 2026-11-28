"""Broker interface used by the live engine."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass
class AccountInfo:
    balance: float
    nav: float          # balance + unrealized P/L
    currency: str


@dataclass
class Quote:
    instrument: str
    bid: float
    ask: float
    quote_to_home: float | None = None   # quote-currency -> account-currency factor


@dataclass
class OpenTrade:
    id: str
    instrument: str
    units: int          # signed: + long, - short
    price: float
    unrealized_pl: float
    tag: str | None = None
    stop_loss: float | None = None


class Broker(ABC):
    @abstractmethod
    def get_account(self) -> AccountInfo: ...

    @abstractmethod
    def get_candles(self, instrument: str, granularity: str, count: int) -> pd.DataFrame:
        """Completed mid candles indexed by UTC open time with open/high/low/close/volume."""

    @abstractmethod
    def get_quote(self, instrument: str) -> Quote: ...

    @abstractmethod
    def get_open_trades(self) -> list[OpenTrade]: ...

    @abstractmethod
    def market_order(
        self, instrument: str, units: int, stop_loss: float, take_profit: float, tag: str
    ) -> dict: ...

    @abstractmethod
    def close_trade(self, trade_id: str) -> dict: ...

    @abstractmethod
    def set_stop_loss(self, trade_id: str, instrument: str, price: float) -> dict: ...

    # Used by the portfolio (factor) engine; optional for other brokers.
    def market_order_simple(self, instrument: str, units: int, tag: str,
                            stop_loss: float | None = None) -> dict:
        raise NotImplementedError

    def get_financing(self, instruments: list[str]) -> dict[str, tuple[float, float]]:
        """{instrument: (long_rate, short_rate)} as yearly decimals, fees included."""
        raise NotImplementedError
