"""OANDA v20 REST API client (https://developer.oanda.com/rest-live-v20/introduction/)."""
from __future__ import annotations

import logging
import time
from datetime import datetime

import pandas as pd
import requests

from ..risk import price_precision
from .base import AccountInfo, Broker, OpenTrade, Quote

log = logging.getLogger(__name__)

HOSTS = {
    "practice": "https://api-fxpractice.oanda.com",
    "live": "https://api-fxtrade.oanda.com",
}


class OandaError(RuntimeError):
    pass


class OandaBroker(Broker):
    def __init__(self, api_token: str, account_id: str, environment: str = "practice",
                 session: requests.Session | None = None, timeout: float = 15.0):
        if not api_token or not account_id:
            raise OandaError("OANDA_API_TOKEN and OANDA_ACCOUNT_ID must be set")
        self.base = HOSTS[environment]
        self.account_id = account_id
        self.timeout = timeout
        self.http = session or requests.Session()
        self.http.headers.update({
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
            "Accept-Datetime-Format": "RFC3339",
        })

    # -- HTTP -----------------------------------------------------------------
    def _request(self, method: str, path: str, retries: int = 3, **kwargs) -> dict:
        url = f"{self.base}{path}"
        for attempt in range(1, retries + 1):
            try:
                resp = self.http.request(method, url, timeout=self.timeout, **kwargs)
            except requests.RequestException as exc:
                if attempt == retries:
                    raise OandaError(f"{method} {path} failed: {exc}") from exc
                time.sleep(2 ** attempt)
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries and method == "GET":
                time.sleep(2 ** attempt)
                continue
            if resp.status_code >= 400:
                raise OandaError(f"{method} {path} -> HTTP {resp.status_code}: {resp.text[:500]}")
            return resp.json()
        raise OandaError(f"{method} {path} failed after {retries} attempts")

    # -- Broker API -----------------------------------------------------------
    def get_account(self) -> AccountInfo:
        acct = self._request("GET", f"/v3/accounts/{self.account_id}/summary")["account"]
        return AccountInfo(balance=float(acct["balance"]), nav=float(acct["NAV"]), currency=acct["currency"])

    def get_candles(self, instrument: str, granularity: str, count: int = 500,
                    start: datetime | None = None) -> pd.DataFrame:
        params: dict = {"granularity": granularity, "price": "M", "count": min(count, 5000)}
        if start is not None:
            params["from"] = start.isoformat()
        data = self._request("GET", f"/v3/instruments/{instrument}/candles", params=params)
        return candles_to_frame(data.get("candles", []))

    def get_quote(self, instrument: str) -> Quote:
        data = self._request(
            "GET", f"/v3/accounts/{self.account_id}/pricing",
            params={"instruments": instrument, "includeHomeConversions": "true"},
        )
        p = data["prices"][0]
        factor = None
        qhc = p.get("quoteHomeConversionFactors")
        if qhc:
            factor = float(qhc["positiveUnits"])
        return Quote(instrument, float(p["bids"][0]["price"]), float(p["asks"][0]["price"]), factor)

    def get_open_trades(self) -> list[OpenTrade]:
        data = self._request("GET", f"/v3/accounts/{self.account_id}/openTrades")
        return [
            OpenTrade(
                id=t["id"], instrument=t["instrument"], units=int(float(t["currentUnits"])),
                price=float(t["price"]), unrealized_pl=float(t.get("unrealizedPL", 0)),
                tag=(t.get("clientExtensions") or {}).get("tag"),
                stop_loss=float(t["stopLossOrder"]["price"]) if t.get("stopLossOrder") else None,
            )
            for t in data.get("trades", [])
        ]

    def market_order(self, instrument: str, units: int, stop_loss: float, take_profit: float,
                     tag: str) -> dict:
        body = build_market_order(instrument, units, stop_loss, take_profit, tag)
        resp = self._request("POST", f"/v3/accounts/{self.account_id}/orders", json=body, retries=1)
        if "orderCancelTransaction" in resp:
            reason = resp["orderCancelTransaction"].get("reason")
            raise OandaError(f"Order for {instrument} cancelled: {reason}")
        return resp

    def market_order_simple(self, instrument: str, units: int, tag: str,
                            stop_loss: float | None = None) -> dict:
        order = {"type": "MARKET", "instrument": instrument, "units": str(int(units)),
                 "timeInForce": "FOK", "positionFill": "DEFAULT",
                 "tradeClientExtensions": {"tag": tag, "comment": "forexbot portfolio"}}
        if stop_loss is not None:
            order["stopLossOnFill"] = {"price": f"{stop_loss:.{price_precision(instrument)}f}",
                                       "timeInForce": "GTC"}
        resp = self._request("POST", f"/v3/accounts/{self.account_id}/orders", json={"order": order}, retries=1)
        if "orderCancelTransaction" in resp:
            raise OandaError(f"Order for {instrument} cancelled: {resp['orderCancelTransaction'].get('reason')}")
        return resp

    def get_financing(self, instruments: list[str]) -> dict[str, tuple[float, float]]:
        data = self._request("GET", f"/v3/accounts/{self.account_id}/instruments",
                             params={"instruments": ",".join(instruments)})
        out = {}
        for ins in data.get("instruments", []):
            fin = ins.get("financing") or {}
            if "longRate" in fin and "shortRate" in fin:
                out[ins["name"]] = (float(fin["longRate"]), float(fin["shortRate"]))
        return out

    def close_trade(self, trade_id: str) -> dict:
        return self._request("PUT", f"/v3/accounts/{self.account_id}/trades/{trade_id}/close", retries=1)

    def set_stop_loss(self, trade_id: str, instrument: str, price: float) -> dict:
        body = {"stopLoss": {"price": f"{price:.{price_precision(instrument)}f}", "timeInForce": "GTC"}}
        return self._request("PUT", f"/v3/accounts/{self.account_id}/trades/{trade_id}/orders",
                             json=body, retries=1)

    def fetch_history(self, instrument: str, granularity: str, start: datetime,
                      end: datetime | None = None) -> pd.DataFrame:
        """Page through candles from ``start`` (to ``end``) 5000 at a time."""
        frames, cursor = [], start
        while True:
            df = self.get_candles(instrument, granularity, count=5000, start=cursor)
            if df.empty:
                break
            frames.append(df)
            last = df.index[-1]
            if (end and last >= pd.Timestamp(end)) or len(df) < 2:
                break
            cursor = (last + pd.Timedelta(seconds=1)).to_pydatetime()
            log.info("Fetched %s candles up to %s", sum(len(f) for f in frames), last)
        if not frames:
            return candles_to_frame([])
        out = pd.concat(frames)
        out = out[~out.index.duplicated()]
        return out[out.index <= pd.Timestamp(end)] if end else out


def build_market_order(instrument: str, units: int, stop_loss: float, take_profit: float, tag: str) -> dict:
    prec = price_precision(instrument)
    return {
        "order": {
            "type": "MARKET",
            "instrument": instrument,
            "units": str(int(units)),
            "timeInForce": "FOK",
            "positionFill": "DEFAULT",
            "stopLossOnFill": {"price": f"{stop_loss:.{prec}f}", "timeInForce": "GTC"},
            "takeProfitOnFill": {"price": f"{take_profit:.{prec}f}", "timeInForce": "GTC"},
            "tradeClientExtensions": {"tag": tag, "comment": "forexbot"},
        }
    }


def candles_to_frame(candles: list[dict]) -> pd.DataFrame:
    rows = [
        {
            "time": c["time"],
            "open": float(c["mid"]["o"]),
            "high": float(c["mid"]["h"]),
            "low": float(c["mid"]["l"]),
            "close": float(c["mid"]["c"]),
            "volume": int(c.get("volume", 0)),
        }
        for c in candles
        if c.get("complete", True)
    ]
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df.set_index("time")
