"""Free public data for research: FRED (St. Louis Fed) daily FX rates, short-term
interest rates and consumer prices, cached on disk.

FX rates are the Fed H.10 noon New York buying rates (daily, published weekly) - fine for
monthly strategies, not tradable quotes. Interest rates are OECD 3-month interbank rates
(monthly averages) and are lagged one month before use to avoid look-ahead.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import pandas as pd
import requests

log = logging.getLogger(__name__)

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"

# OANDA instrument -> FRED series (quoted the same way as OANDA).
FX_SERIES = {
    "EUR_USD": "DEXUSEU", "GBP_USD": "DEXUSUK", "AUD_USD": "DEXUSAL", "NZD_USD": "DEXUSNZ",
    "USD_JPY": "DEXJPUS", "USD_CHF": "DEXSZUS", "USD_CAD": "DEXCAUS",
}
RATE_SERIES = {  # 3-month interbank rate, % per year, monthly
    "USD": "IR3TIB01USM156N", "EUR": "IR3TIB01EZM156N", "GBP": "IR3TIB01GBM156N",
    "JPY": "IR3TIB01JPM156N", "CHF": "IR3TIB01CHM156N", "AUD": "IR3TIB01AUM156N",
    "NZD": "IR3TIB01NZM156N", "CAD": "IR3TIB01CAM156N",
}
CPI_SERIES = {  # consumer price index level, monthly or quarterly
    "USD": "USACPIALLMINMEI", "EUR": "CP0000EZ19M086NEST", "GBP": "GBRCPIALLMINMEI",
    "JPY": "JPNCPIALLMINMEI", "CHF": "CHECPIALLMINMEI", "AUD": "AUSCPIALLQINMEI",
    "NZD": "NZLCPIALLQINMEI", "CAD": "CANCPIALLMINMEI",
}
UNIVERSE = list(FX_SERIES)


def foreign_ccy(instrument: str) -> str:
    base, quote = instrument.split("_")
    return quote if base == "USD" else base


def usd_is_base(instrument: str) -> bool:
    return instrument.startswith("USD_")


class Fred:
    """Downloads FRED series as CSV (no API key needed) with a simple on-disk cache."""

    def __init__(self, cache_dir: str | Path, max_age_hours: float = 24, session=None):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_age = max_age_hours * 3600
        self.http = session or requests.Session()

    def series(self, series_id: str) -> pd.Series:
        path = self.cache_dir / f"{series_id}.csv"
        fresh = path.exists() and time.time() - path.stat().st_mtime < self.max_age
        if not fresh:
            try:
                resp = self.http.get(FRED_CSV.format(series_id), timeout=30)
                resp.raise_for_status()
                if not resp.text.startswith("observation_date"):
                    raise ValueError(f"unexpected response for {series_id}")
                path.write_text(resp.text)
            except Exception as exc:
                if not path.exists():
                    raise RuntimeError(f"Could not download FRED series {series_id}: {exc}") from exc
                log.warning("Using cached %s (download failed: %s)", series_id, exc)
        df = pd.read_csv(path, na_values=["."])
        s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values,
                      index=pd.to_datetime(df.iloc[:, 0]), name=series_id)
        return s.dropna()

    def fx_prices(self, instruments=UNIVERSE) -> pd.DataFrame:
        """Daily prices quoted like OANDA, business days, short gaps forward-filled."""
        df = pd.concat({i: self.series(FX_SERIES[i]) for i in instruments}, axis=1).sort_index()
        df = df[df.index.dayofweek < 5].ffill(limit=5)
        return df

    def rates(self, currencies=None) -> pd.DataFrame:
        """Monthly 3-month rates in decimal (0.05 = 5%), indexed by month start."""
        currencies = currencies or list(RATE_SERIES)
        return pd.concat({c: self.series(RATE_SERIES[c]) / 100 for c in currencies}, axis=1).sort_index()

    def cpi(self, currencies=None) -> pd.DataFrame:
        currencies = currencies or list(CPI_SERIES)
        return pd.concat({c: self.series(CPI_SERIES[c]) for c in currencies}, axis=1).sort_index()


def research_dataset(cache_dir: str | Path, instruments=UNIVERSE) -> dict:
    """Everything the daily factor strategies need, from FRED."""
    fred = Fred(cache_dir)
    ccys = ["USD"] + [foreign_ccy(i) for i in instruments]
    return {"prices": fred.fx_prices(instruments), "rates": fred.rates(ccys), "cpi": fred.cpi(ccys)}


def load_hourly_csv(path: str | Path) -> pd.Series:
    """Hourly close series from a CSV saved by `forexbot fetch --granularity H1`."""
    from .data import load_csv
    return load_csv(path)["close"]

