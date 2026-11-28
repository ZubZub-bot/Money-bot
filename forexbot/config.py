"""Configuration loading (YAML file + environment variables for secrets)."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import yaml

# Where the app keeps config, credentials, data, evidence and logs.
APP_DIR = Path(os.environ.get("MONEYBOT_HOME", Path.home() / "MoneyBot"))


@dataclass
class StrategyConfig:
    ema_fast: int = 20
    ema_slow: int = 50
    ema_trend: int = 200
    rsi_period: int = 14
    rsi_long_min: float = 50
    rsi_long_max: float = 70
    rsi_short_min: float = 30
    rsi_short_max: float = 50
    atr_period: int = 14
    stop_atr_mult: float = 1.5
    take_profit_atr_mult: float = 3.0
    adx_period: int = 14
    adx_min: float = 0.0          # 0 = off; e.g. 20 skips weak/choppy trends
    breakeven_at_r: float = 0.0   # 0 = off; e.g. 1.0 moves stop to entry at +1R


@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 0.5
    max_daily_loss_pct: float = 2.0
    max_open_trades: int = 3
    max_spread_pips: float = 2.0


@dataclass
class SessionConfig:
    timezone: str = "UTC"
    start: str = "07:00"
    end: str = "16:00"
    flatten_at: str = "16:30"
    weekdays: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4])


@dataclass
class BacktestConfig:
    initial_balance: float = 10_000.0
    account_currency: str = "USD"
    spread_pips: float = 1.0
    commission_per_100k: float = 0.0
    slippage_pips: float = 0.2    # extra cost on market entries and stop exits
    conversion_rates: dict[str, float] = field(default_factory=dict)


@dataclass
class BrokerConfig:
    environment: str = "practice"
    api_token: str = ""
    account_id: str = ""


@dataclass
class EngineConfig:
    poll_seconds: int = 15


@dataclass
class ValidationConfig:
    folds: int = 4
    min_trades: int = 20          # per training window, to accept a parameter set
    monte_carlo_runs: int = 5000
    grid: dict[str, list] = field(default_factory=lambda: {
        "ema_fast": [10, 20],
        "ema_slow": [50],
        "stop_atr_mult": [1.0, 1.5, 2.0],
        "take_profit_atr_mult": [2.0, 3.0],
        "adx_min": [0, 20],
        "breakeven_at_r": [0, 1.0],
    })


@dataclass
class FactorConfig:
    strategy: str = "combined"
    target_vol: float = 0.10          # annual portfolio volatility target
    max_gross_leverage: float = 3.0   # sum of |exposures|
    max_pair_exposure: float = 1.0    # per currency, x equity
    vol_halflife_days: int = 40       # EWMA volatility / covariance
    trend_lookbacks_months: list[int] = field(default_factory=lambda: [12])
    carry_n: int = 2                  # longs and shorts in carry / value
    carry_vol_spike: float = 1.5      # halve carry when 1m vol > this x 1y median
    value_years: int = 5
    financing_fee: float = 0.025      # broker admin fee per year on each side (OANDA example)
    spread_pips: dict[str, float] = field(default_factory=lambda: {
        "EUR_USD": 1.0, "GBP_USD": 1.5, "USD_JPY": 1.2, "USD_CHF": 1.8,
        "AUD_USD": 1.4, "NZD_USD": 2.0, "USD_CAD": 1.8})
    slippage_pips: float = 0.3
    rebalance_threshold: float = 0.15  # skip trades smaller than 15% of the position
    drawdown_alpha: float = 0.8        # Grossman-Zhou: exposure shrinks as equity nears 80% of peak
    drawdown_window_days: int = 252    # peak = trailing 1-year high, so the brake can't stick forever
    cost_multiplier: float = 1.0       # for stress tests


@dataclass
class Config:
    broker: BrokerConfig = field(default_factory=BrokerConfig)
    instruments: list[str] = field(default_factory=lambda: ["EUR_USD"])
    timeframe: str = "M5"
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    session: SessionConfig = field(default_factory=SessionConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
    engine: EngineConfig = field(default_factory=EngineConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    portfolio: FactorConfig = field(default_factory=FactorConfig)


def _build(cls, data: dict | None):
    data = data or {}
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Unknown {cls.__name__} keys: {sorted(unknown)}")
    return cls(**data)


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader so we don't need an extra dependency."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path: str | Path | None = None, env_path: str | Path = ".env") -> Config:
    _load_dotenv(Path(env_path))
    raw: dict = {}
    if path:
        with open(path) as fh:
            raw = yaml.safe_load(fh) or {}

    cfg = Config(
        broker=_build(BrokerConfig, raw.get("broker")),
        instruments=list(raw.get("instruments", ["EUR_USD"])),
        timeframe=raw.get("timeframe", "M5"),
        strategy=_build(StrategyConfig, raw.get("strategy")),
        risk=_build(RiskConfig, raw.get("risk")),
        session=_build(SessionConfig, raw.get("session")),
        backtest=_build(BacktestConfig, raw.get("backtest")),
        engine=_build(EngineConfig, raw.get("engine")),
        validation=_build(ValidationConfig, raw.get("validation")),
        portfolio=_build(FactorConfig, raw.get("portfolio")),
    )
    cfg.broker.api_token = os.environ.get("OANDA_API_TOKEN", cfg.broker.api_token)
    cfg.broker.account_id = os.environ.get("OANDA_ACCOUNT_ID", cfg.broker.account_id)
    if cfg.broker.environment not in ("practice", "live"):
        raise ValueError("broker.environment must be 'practice' or 'live'")
    return cfg


def config_to_dict(cfg: Config) -> dict:
    """Plain dict for YAML. Secrets are deliberately left out."""
    d = asdict(cfg)
    d["broker"] = {"environment": cfg.broker.environment}
    return d


def save_config(cfg: Config, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        yaml.safe_dump(config_to_dict(cfg), fh, sort_keys=False)


def save_env(path: str | Path, api_token: str, account_id: str) -> None:
    """Write/update OANDA credentials in a .env file, keeping other lines, readable only by you."""
    path = Path(path)
    lines = path.read_text().splitlines() if path.exists() else []
    values = {"OANDA_API_TOKEN": api_token, "OANDA_ACCOUNT_ID": account_id}
    out = [ln for ln in lines if ln.split("=", 1)[0].strip() not in values]
    out += [f"{k}={v}" for k, v in values.items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    os.environ.update(values)
