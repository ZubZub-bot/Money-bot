"""Command line interface: backtest, fetch, run."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .backtest import Backtester
from .config import APP_DIR, load_config
from .data import load_csv, save_csv, synthetic_candles

log = logging.getLogger("forexbot")


def _setup_logging(verbose: bool, logfile: str | None = None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if logfile:
        Path(logfile).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(logfile))
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", handlers=handlers)


def _broker(cfg):
    from .broker.oanda import OandaBroker, OandaError
    try:
        return OandaBroker(cfg.broker.api_token, cfg.broker.account_id, cfg.broker.environment)
    except OandaError as exc:
        raise SystemExit(f"{exc}. Put them in a .env file (see .env.example) or export them.")


def _load_data(args) -> dict:
    data = {}
    if args.synthetic:
        print("WARNING: synthetic random-walk data. Results say nothing about real profitability.\n")
        data = {"EUR_USD": synthetic_candles(days=args.days)}
    for spec in args.data or []:
        inst, _, path = spec.partition("=")
        if not path:
            raise SystemExit(f"--data expects INSTRUMENT=path.csv, got {spec!r}")
        data[inst] = load_csv(path)
    if not data:
        raise SystemExit("Provide --data INSTRUMENT=file.csv (see `fetch`) or --synthetic")
    return data


def cmd_backtest(args) -> int:
    cfg = load_config(args.config)
    data = _load_data(args)
    result = Backtester(cfg).run(data)
    print(json.dumps(result.stats, indent=2))
    if args.trades_out:
        result.trades_frame().to_csv(args.trades_out, index=False)
        print(f"Trades written to {args.trades_out}")
    return 0


def cmd_validate(args) -> int:
    from .validate import walk_forward

    cfg = load_config(args.config)
    if args.folds:
        cfg.validation.folds = args.folds
    data = _load_data(args)
    def progress(msg, frac):
        if msg.startswith("Fold") and "testing" in msg:
            return
        print(f"[{frac:5.0%}] {msg}")

    report = walk_forward(cfg, data, progress)
    print("\nPer-fold (parameters chosen on the past, scored on the next period):")
    for fr in report.folds:
        print(f"  fold {fr.fold}: {fr.test_start:%Y-%m-%d} -> {fr.test_end:%Y-%m-%d}  "
              f"in-sample {fr.train_avg_r:+.3f}R  out-of-sample {fr.test_avg_r:+.3f}R "
              f"over {fr.test_trades} trades  params={fr.params}")
    print("\nOut-of-sample summary:", json.dumps(report.summary, indent=2))
    print("Monte Carlo:", json.dumps(report.monte_carlo, indent=2))
    print("\nVERDICT:", report.verdict)
    return 0


def cmd_fetch(args) -> int:
    cfg = load_config(args.config)
    broker = _broker(cfg)
    start = datetime.now(timezone.utc) - timedelta(days=args.days)
    for inst in args.instrument or cfg.instruments:
        df = broker.fetch_history(inst, args.granularity or cfg.timeframe, start)
        out = Path(args.out_dir) / f"{inst}_{args.granularity or cfg.timeframe}.csv"
        save_csv(df, out)
        print(f"{inst}: {len(df)} candles -> {out}")
    return 0


def cmd_research(args) -> int:
    from dataclasses import replace

    from .evidence import evaluate
    from .sources import research_dataset

    cfg = load_config(args.config)
    if args.fee is not None:
        cfg.portfolio.financing_fee = args.fee / 100
    if args.strategy == "session":
        from .sources import load_hourly_csv
        if not args.hourly:
            raise SystemExit("The session strategy needs hourly EUR/USD data: "
                             "forexbot fetch --instrument EUR_USD --granularity H1 --days 1500, "
                             "then --hourly data/EUR_USD_H1.csv")
        data = {"hourly_close": load_hourly_csv(args.hourly)}
        strategies = ["session"]
    else:
        data = research_dataset(APP_DIR / "fred")
        strategies = ["trend", "carry", "value", "combined"] if args.strategy == "all" else [args.strategy]
    for s in strategies:
        rep = evaluate(s, data, replace(cfg.portfolio, strategy=s), evidence_dir=APP_DIR / "evidence")
        m = rep["metrics"]
        print(f"\n{s.upper()}  {rep['verdict']}   ({m['start']} to {m['end']}, broker fee "
              f"{rep['financing_fee']:.2%} a year)")
        print(f"  Sharpe {m['sharpe']:+.2f} (expect about {rep['expected_live_sharpe']:+.2f} live)   "
              f"CAGR {m['cagr_pct']:+.2f}%   worst drawdown {m['max_drawdown_pct']}%   "
              f"worst year {m['worst_year_pct']}%")
        print(f"  Sharpe by period {rep['sharpe_by_period']}, last 5 years {rep['sharpe_last_5y']:+.2f}, "
              f"by broker fee {rep['sharpe_by_financing_fee']}")
        for check, ok in rep["checks"].items():
            print(f"  [{'x' if ok else ' '}] {check}")
    print(f"\nVerdicts saved to {APP_DIR / 'evidence'}. Only APPROVED strategies can send real orders.")
    return 0


def cmd_run(args) -> int:
    from .engine import TradingEngine

    cfg = load_config(args.config)
    _setup_logging(args.verbose, args.log_file)
    if cfg.broker.environment == "live" and not args.dry_run and not args.i_accept_the_risk:
        raise SystemExit(
            "Refusing to trade a LIVE (real money) account without --i-accept-the-risk.\n"
            "Run on a practice account first, and backtest thoroughly."
        )
    if args.strategy != "intraday":
        from dataclasses import replace

        from .portfolio_engine import PortfolioEngine
        engine = PortfolioEngine(_broker(cfg), args.strategy, replace(cfg.portfolio, strategy=args.strategy),
                                 APP_DIR / "state", APP_DIR / "evidence", APP_DIR / "fred",
                                 dry_run=args.dry_run)
        try:
            engine.run_forever()
        except KeyboardInterrupt:
            log.info("Stopped by user.")
        return 0
    engine = TradingEngine(cfg, _broker(cfg), dry_run=args.dry_run)
    acct = engine.broker.get_account()
    log.info("Connected to OANDA %s account: balance %.2f %s", cfg.broker.environment, acct.balance, acct.currency)
    try:
        engine.run_forever()
    except KeyboardInterrupt:
        log.info("Stopped by user. Open trades keep their broker-side stop loss / take profit.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="forexbot", description="Forex day-trading bot (OANDA)")
    p.add_argument("-c", "--config", default="config.yaml" if Path("config.yaml").exists() else None,
                   help="YAML config (default: config.yaml if present)")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("backtest", help="Backtest the strategy on historical candles")
    b.add_argument("--data", action="append", metavar="INST=CSV", help="e.g. EUR_USD=data/EUR_USD_M5.csv")
    b.add_argument("--synthetic", action="store_true", help="use random synthetic data (smoke test)")
    b.add_argument("--days", type=int, default=60, help="days of synthetic data")
    b.add_argument("--trades-out", help="write individual trades to CSV")
    b.set_defaults(func=cmd_backtest)

    v = sub.add_parser("validate", help="Walk-forward test + Monte Carlo: is there a real edge?")
    v.add_argument("--data", action="append", metavar="INST=CSV")
    v.add_argument("--synthetic", action="store_true")
    v.add_argument("--days", type=int, default=120)
    v.add_argument("--folds", type=int, help="override validation.folds")
    v.set_defaults(func=cmd_validate)

    rs = sub.add_parser("research", help="Test the evidence-based strategies on 25 years of real data")
    rs.add_argument("--strategy", default="all",
                    choices=["all", "trend", "carry", "value", "combined", "session"])
    rs.add_argument("--hourly", help="hourly EUR_USD CSV, for the experimental session strategy")
    rs.add_argument("--fee", type=float, help="your broker's financing fee, %% a year (default from config)")
    rs.set_defaults(func=cmd_research)

    f = sub.add_parser("fetch", help="Download historical candles from OANDA to CSV")
    f.add_argument("--instrument", action="append", help="default: instruments from config")
    f.add_argument("--granularity", help="default: timeframe from config")
    f.add_argument("--days", type=int, default=180)
    f.add_argument("--out-dir", default="data")
    f.set_defaults(func=cmd_fetch)

    r = sub.add_parser("run", help="Run the trading loop against OANDA")
    r.add_argument("--strategy", default="intraday",
                   choices=["intraday", "trend", "carry", "value", "combined"],
                   help="intraday = original EMA/RSI day trader; others = monthly evidence-based portfolio")
    r.add_argument("--dry-run", action="store_true", help="log orders instead of sending them")
    r.add_argument("--i-accept-the-risk", action="store_true", help="required for a live account")
    r.add_argument("--log-file", default="logs/forexbot.log")
    r.add_argument("-v", "--verbose", action="store_true")
    r.set_defaults(func=cmd_run)

    args = p.parse_args(argv)
    if args.cmd != "run":
        _setup_logging(False)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
