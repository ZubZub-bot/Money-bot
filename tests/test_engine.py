from datetime import datetime, timezone

import pandas as pd
import pytest

from forexbot.broker.base import AccountInfo, Broker, OpenTrade, Quote
from forexbot.broker.oanda import OandaBroker, build_market_order, candles_to_frame
from forexbot.config import Config
from forexbot.engine import BOT_TAG, TradingEngine
from forexbot.strategy import LONG, TradeSignal


class FakeBroker(Broker):
    def __init__(self, candles, nav=10_000.0):
        self.candles = candles
        self.nav = nav
        self.trades: list[OpenTrade] = []
        self.orders: list[tuple] = []
        self.closed: list[str] = []
        self.spread = 0.0001

    def get_account(self):
        return AccountInfo(10_000.0, self.nav, "USD")

    def get_candles(self, instrument, granularity, count):
        return self.candles

    def get_quote(self, instrument):
        return Quote(instrument, 1.1000, 1.1000 + self.spread, None)

    def get_open_trades(self):
        return list(self.trades)

    def market_order(self, instrument, units, stop_loss, take_profit, tag):
        self.orders.append((instrument, units, stop_loss, take_profit, tag))
        self.trades.append(OpenTrade(str(len(self.orders)), instrument, units, 1.1, 0.0, tag))
        return {"orderFillTransaction": {"price": "1.1001", "tradeOpened": {"tradeID": "1"}}}

    def set_stop_loss(self, trade_id, instrument, price):
        self.stops = getattr(self, "stops", []) + [(trade_id, price)]
        return {}

    def close_trade(self, trade_id):
        self.closed.append(trade_id)
        self.trades = [t for t in self.trades if t.id != trade_id]
        return {}


NOW = datetime(2025, 1, 6, 10, 0, 30, tzinfo=timezone.utc)


def candles_ending(now=NOW, n=500):
    idx = pd.date_range(end=pd.Timestamp(now).floor("5min") - pd.Timedelta("5min"), periods=n, freq="5min")
    return pd.DataFrame({"open": 1.1, "high": 1.1001, "low": 1.0999, "close": 1.1}, index=idx)


def engine(broker, now=NOW, signal=True, **kw):
    cfg = Config()
    cfg.instruments = ["EUR_USD", "GBP_USD"]
    eng = TradingEngine(cfg, broker, clock=lambda: now, **kw)
    sig = TradeSignal(LONG, now, 0.0010, 0.0020) if signal else None
    eng.strategy.latest_signal = lambda c: sig
    return eng


def test_places_bracketed_order_sized_by_risk():
    b = FakeBroker(candles_ending())
    orders = engine(b).step()
    assert len(orders) == 2 and len(b.orders) == 2
    inst, units, sl, tp, tag = b.orders[0]
    assert units == 50_000            # 0.5% of 10k = $50 / 0.0010
    assert sl == pytest.approx(1.1001 - 0.0010) and tp == pytest.approx(1.1001 + 0.0020)
    assert tag == BOT_TAG


def test_only_acts_once_per_candle_and_once_per_instrument():
    b = FakeBroker(candles_ending())
    eng = engine(b)
    eng.step()
    eng.step()
    assert len(b.orders) == 2


def test_dry_run_sends_nothing():
    b = FakeBroker(candles_ending())
    orders = engine(b, dry_run=True).step()
    assert len(orders) == 2 and b.orders == []


def test_wide_spread_and_max_trades_block_entries():
    b = FakeBroker(candles_ending())
    b.spread = 0.0005
    assert engine(b).step() == []
    b = FakeBroker(candles_ending())
    eng = engine(b)
    eng.cfg.risk.max_open_trades = 1
    eng.risk.max_open_trades = 1
    assert len(eng.step()) == 1


def test_flattens_bot_trades_after_session_but_not_manual_ones():
    late = datetime(2025, 1, 6, 16, 45, tzinfo=timezone.utc)
    b = FakeBroker(candles_ending(late))
    b.trades = [OpenTrade("1", "EUR_USD", 1000, 1.1, 0, BOT_TAG), OpenTrade("2", "EUR_USD", 1000, 1.1, 0, None)]
    engine(b, now=late).step()
    assert b.closed == ["1"]


def test_daily_loss_halts_trading():
    b = FakeBroker(candles_ending())
    eng = engine(b)
    eng.risk.update(NOW.date(), 10_000)
    b.nav = 9_700
    assert eng.step() == [] and b.orders == []


def test_stale_candles_ignored():
    b = FakeBroker(candles_ending(datetime(2025, 1, 6, 8, 0, tzinfo=timezone.utc)))
    assert engine(b).step() == []


# --- OANDA client --------------------------------------------------------------

def test_build_market_order_formats_prices():
    o = build_market_order("USD_JPY", -1234, 151.23456, 149.1, "forexbot")["order"]
    assert o["units"] == "-1234"
    assert o["stopLossOnFill"]["price"] == "151.235"
    assert o["takeProfitOnFill"]["price"] == "149.100"
    assert o["tradeClientExtensions"]["tag"] == "forexbot"


def test_candles_to_frame_drops_incomplete():
    raw = [
        {"time": "2025-01-06T10:00:00.000000000Z", "complete": True, "volume": 5,
         "mid": {"o": "1.1", "h": "1.2", "l": "1.0", "c": "1.15"}},
        {"time": "2025-01-06T10:05:00.000000000Z", "complete": False, "volume": 1,
         "mid": {"o": "1.15", "h": "1.15", "l": "1.15", "c": "1.15"}},
    ]
    df = candles_to_frame(raw)
    assert len(df) == 1 and df["close"].iloc[0] == 1.15
    assert str(df.index.tz) == "UTC"


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload, self.text = status, payload, str(payload)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.headers, self.responses, self.calls = {}, list(responses), []

    def request(self, method, url, timeout=None, **kw):
        self.calls.append((method, url, kw))
        return self.responses.pop(0)


def test_oanda_account_and_order_flow():
    s = FakeSession([
        FakeResponse(200, {"account": {"balance": "1000.5", "NAV": "1001", "currency": "USD"}}),
        FakeResponse(201, {"orderFillTransaction": {"price": "1.1"}}),
        FakeResponse(201, {"orderCancelTransaction": {"reason": "MARKET_HALTED"}}),
    ])
    b = OandaBroker("tok", "acct", "practice", session=s)
    assert s.headers["Authorization"] == "Bearer tok"
    acct = b.get_account()
    assert acct.balance == 1000.5 and acct.nav == 1001
    b.market_order("EUR_USD", 100, 1.09, 1.12, "forexbot")
    method, url, kw = s.calls[1]
    assert method == "POST" and url.endswith("/v3/accounts/acct/orders")
    assert kw["json"]["order"]["units"] == "100"
    with pytest.raises(Exception, match="MARKET_HALTED"):
        b.market_order("EUR_USD", 100, 1.09, 1.12, "forexbot")


def test_breakeven_moves_stop_once_in_profit():
    b = FakeBroker(candles_ending())
    eng = engine(b, signal=False)
    eng.cfg.strategy.breakeven_at_r = 1.0
    # long from 1.0990 with stop 1.0980 (10 pips risk); bid is 1.1000 = +1R
    b.trades = [OpenTrade("7", "EUR_USD", 1000, 1.0990, 0, BOT_TAG, stop_loss=1.0980),
                OpenTrade("8", "EUR_USD", 1000, 1.0995, 0, BOT_TAG, stop_loss=1.0980),   # only +0.33R
                OpenTrade("9", "EUR_USD", 1000, 1.0990, 0, BOT_TAG, stop_loss=1.0990)]   # already moved
    eng.step()
    assert b.stops == [("7", 1.0990)]
