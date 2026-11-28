"""Trading-hours window: when entries are allowed and when to go flat."""
from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from .config import SessionConfig


def _t(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


class TradingSession:
    def __init__(self, cfg: SessionConfig):
        self.tz = ZoneInfo(cfg.timezone)
        self.start = _t(cfg.start)
        self.end = _t(cfg.end)
        self.flatten_at = _t(cfg.flatten_at)
        self.weekdays = set(cfg.weekdays)
        if not (self.start < self.end <= self.flatten_at):
            raise ValueError("session must satisfy start < end <= flatten_at (same day)")

    def _local(self, dt: datetime) -> datetime:
        if dt.tzinfo is None:
            raise ValueError("datetimes must be timezone-aware")
        return dt.astimezone(self.tz)

    def trading_day(self, dt: datetime) -> date:
        return self._local(dt).date()

    def in_entry_window(self, dt: datetime) -> bool:
        local = self._local(dt)
        return local.weekday() in self.weekdays and self.start <= local.time() < self.end

    def should_flatten(self, dt: datetime) -> bool:
        """True outside the trading day: after flatten_at, before start, or on off days."""
        local = self._local(dt)
        if local.weekday() not in self.weekdays:
            return True
        return local.time() >= self.flatten_at or local.time() < self.start
