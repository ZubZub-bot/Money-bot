"""Money-bot desktop app (Tkinter): settings, data, backtest, validation and trading in one window.

Run with:  python -m forexbot.gui      (or double-click MoneyBot.pyw / the packaged app)

Files live in ~/MoneyBot: config.yaml, .env (your OANDA credentials), data/, logs/.
"""
from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from dataclasses import fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import yaml

from .config import (BacktestConfig, Config, EngineConfig, RiskConfig, SessionConfig,
                     StrategyConfig, ValidationConfig, load_config, save_config, save_env)

APP_DIR = Path.home() / "MoneyBot"
CONFIG_PATH = APP_DIR / "config.yaml"
ENV_PATH = APP_DIR / ".env"
DATA_DIR = APP_DIR / "data"
LOG_DIR = APP_DIR / "logs"

log = logging.getLogger("forexbot.gui")

# Friendly labels and one-line help for every setting shown in the form.
HELP = {
    "ema_fast": ("Fast EMA", "candles; short-term trend"),
    "ema_slow": ("Slow EMA", "candles; crossover partner of the fast EMA"),
    "ema_trend": ("Trend EMA", "only trade in this EMA's direction"),
    "rsi_period": ("RSI period", "momentum lookback"),
    "rsi_long_min": ("RSI long min", "longs need RSI >= this"),
    "rsi_long_max": ("RSI long max", "...and <= this (not overbought)"),
    "rsi_short_min": ("RSI short min", "shorts need RSI >= this (not oversold)"),
    "rsi_short_max": ("RSI short max", "...and <= this"),
    "atr_period": ("ATR period", "volatility lookback for stops"),
    "stop_atr_mult": ("Stop (x ATR)", "stop-loss distance"),
    "take_profit_atr_mult": ("Target (x ATR)", "take-profit distance"),
    "adx_period": ("ADX period", "trend-strength lookback"),
    "adx_min": ("Min ADX", "0 = off; 20-25 skips choppy markets"),
    "breakeven_at_r": ("Breakeven at R", "0 = off; 1 = stop to entry at +1R"),
    "risk_per_trade_pct": ("Risk per trade %", "of balance lost if stopped out"),
    "max_daily_loss_pct": ("Max daily loss %", "stop trading for the day past this"),
    "max_open_trades": ("Max open trades", "across all pairs"),
    "max_spread_pips": ("Max spread (pips)", "skip entries when wider"),
    "timezone": ("Timezone", "e.g. UTC, Europe/London, America/New_York"),
    "start": ("Entries from", "HH:MM"),
    "end": ("Entries until", "HH:MM"),
    "flatten_at": ("Close all at", "HH:MM, nothing held overnight"),
    "weekdays": ("Weekdays", "0=Mon ... 4=Fri"),
    "initial_balance": ("Start balance", "backtest only"),
    "account_currency": ("Account currency", "backtest only"),
    "spread_pips": ("Spread (pips)", "backtest cost"),
    "commission_per_100k": ("Commission /100k", "per side, backtest cost"),
    "slippage_pips": ("Slippage (pips)", "per market fill, backtest cost"),
    "conversion_rates": ("Conversion rates", "for crosses, e.g. GBP_USD=1.27"),
    "poll_seconds": ("Poll every (s)", "how often the live bot checks prices"),
    "folds": ("Walk-forward folds", "test periods"),
    "min_trades": ("Min trades", "per training window"),
    "monte_carlo_runs": ("Monte Carlo runs", "simulations"),
}

SECTIONS = [  # (title, Config attribute, dataclass, column)
    ("Strategy", "strategy", StrategyConfig, 0),
    ("Risk limits", "risk", RiskConfig, 1),
    ("Trading hours", "session", SessionConfig, 1),
    ("Backtest costs", "backtest", BacktestConfig, 1),
    ("Live engine", "engine", EngineConfig, 0),
]

COLORS = {"good": "#1b7f3b", "bad": "#b3261e", "warn": "#9a6700", "muted": "#666666",
          "line": "#2563eb", "grid": "#e5e7eb", "base": "#9ca3af"}


# --------------------------------------------------------------------------- helpers
def _fmt(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict):
        return ", ".join(f"{k}={v}" for k, v in value.items())
    return str(value)


def _parse(text: str, like):
    text = text.strip()
    if isinstance(like, bool):
        return text.lower() in ("1", "true", "yes", "on")
    if isinstance(like, int):
        return int(float(text))
    if isinstance(like, float):
        return float(text)
    if isinstance(like, list):
        return [int(x) for x in text.replace(" ", "").split(",") if x]
    if isinstance(like, dict):
        out = {}
        for part in filter(None, (p.strip() for p in text.split(","))):
            k, _, v = part.partition("=")
            out[k.strip()] = float(v)
        return out
    return text


class QueueLogHandler(logging.Handler):
    def __init__(self, q: queue.Queue):
        super().__init__()
        self.q = q
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))

    def emit(self, record):
        self.q.put(("log", self.format(record), record.levelno))


class ScrollFrame(ttk.Frame):
    """A vertically scrollable container."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-2, "units"), add="+")
        self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(2, "units"), add="+")

    def _wheel(self, event):
        if self.winfo_ismapped():
            self.canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")


class EquityChart(tk.Canvas):
    """Minimal line chart for an equity curve (no matplotlib needed)."""

    def __init__(self, parent, **kw):
        super().__init__(parent, background="white", highlightthickness=1,
                         highlightbackground="#d1d5db", **kw)
        self.series = None
        self.baseline = None
        self.bind("<Configure>", lambda e: self.redraw())

    def plot(self, series, baseline=None):
        self.series, self.baseline = series, baseline
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if self.series is None or len(self.series) < 2 or w < 50 or h < 50:
            self.create_text(w / 2, h / 2, text="Run a backtest to see the equity curve",
                             fill=COLORS["muted"])
            return
        values = self.series.to_numpy(dtype=float)
        lo, hi = float(values.min()), float(values.max())
        if self.baseline is not None:
            lo, hi = min(lo, self.baseline), max(hi, self.baseline)
        pad = (hi - lo) * 0.08 or 1.0
        lo, hi = lo - pad, hi + pad
        left, right, top, bottom = 70, 15, 15, 30
        pw, ph = w - left - right, h - top - bottom
        y = lambda v: top + ph * (1 - (v - lo) / (hi - lo))
        for i in range(5):
            v = lo + (hi - lo) * i / 4
            self.create_line(left, y(v), w - right, y(v), fill=COLORS["grid"])
            self.create_text(left - 6, y(v), text=f"{v:,.0f}", anchor="e", fill=COLORS["muted"],
                             font=("TkDefaultFont", 8))
        if self.baseline is not None:
            self.create_line(left, y(self.baseline), w - right, y(self.baseline),
                             fill=COLORS["base"], dash=(4, 3))
        step = max(1, len(values) // max(pw, 1))
        pts = []
        idx = range(0, len(values), step)
        n = len(values) - 1
        for i in idx:
            pts += [left + pw * i / n, y(values[i])]
        pts += [left + pw, y(values[-1])]
        color = COLORS["good"] if values[-1] >= (self.baseline or values[0]) else COLORS["bad"]
        self.create_line(*pts, fill=color, width=2)
        t0, t1 = self.series.index[0], self.series.index[-1]
        self.create_text(left, h - 12, text=f"{t0:%Y-%m-%d}", anchor="w", fill=COLORS["muted"],
                         font=("TkDefaultFont", 8))
        self.create_text(w - right, h - 12, text=f"{t1:%Y-%m-%d}", anchor="e", fill=COLORS["muted"],
                         font=("TkDefaultFont", 8))


def _table(parent, columns, widths=None, height=8):
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    for i, c in enumerate(columns):
        tree.heading(c, text=c)
        tree.column(c, width=(widths or {}).get(c, 100), anchor="w" if i == 0 else "e", stretch=True)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tree


# --------------------------------------------------------------------------- app
class MoneyBotApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Money-bot · Forex day trader")
        self.geometry("1100x760")
        self.minsize(900, 600)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(exist_ok=True)

        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.engine_thread: threading.Thread | None = None
        self.engine_stop = threading.Event()
        self.engine = None
        self.data_files: dict[str, str] = {}

        self._style()
        self._setup_logging()
        self.cfg = self._load_initial_config()

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        self.nb = nb
        self._build_settings(nb)
        self._build_data(nb)
        self._build_backtest(nb)
        self._build_validate(nb)
        self._build_trade(nb)

        self.status = tk.StringVar(value=f"Files in {APP_DIR}")
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=4)
        ttk.Label(bar, textvariable=self.status, foreground=COLORS["muted"]).pack(side="left")
        self.progress = ttk.Progressbar(bar, length=220, mode="determinate", maximum=1.0)
        self.progress.pack(side="right")

        self._scan_data_dir()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._pump)

    # ----------------------------------------------------------------- plumbing
    def _style(self):
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TNotebook.Tab", padding=(14, 6))
        style.configure("Accent.TButton", font=("TkDefaultFont", 10, "bold"))
        style.configure("Danger.TButton", foreground=COLORS["bad"])
        style.configure("Help.TLabel", foreground=COLORS["muted"], font=("TkDefaultFont", 8))
        style.configure("H.TLabel", font=("TkDefaultFont", 12, "bold"))
        style.configure("Big.TLabel", font=("TkDefaultFont", 16, "bold"))

    def _setup_logging(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        root.addHandler(QueueLogHandler(self.events))
        fh = logging.FileHandler(LOG_DIR / "forexbot.log")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
        root.addHandler(fh)

    def _load_initial_config(self) -> Config:
        try:
            return load_config(CONFIG_PATH if CONFIG_PATH.exists() else None, env_path=ENV_PATH)
        except Exception as exc:
            messagebox.showerror("Config error", f"Could not load {CONFIG_PATH}:\n{exc}\nUsing defaults.")
            return Config()

    def run_task(self, label: str, fn, on_done):
        """Run ``fn(progress)`` on a worker thread; ``on_done(result)`` back on the UI thread."""
        if self.busy:
            messagebox.showinfo("Busy", "Another task is still running.")
            return
        try:
            self.apply_form()
        except ValueError as exc:
            messagebox.showerror("Invalid setting", str(exc))
            return
        self.busy = True
        self.status.set(label + "…")
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)

        def progress(msg, frac=None):
            self.events.put(("progress", msg, frac))

        def worker():
            try:
                self.events.put(("done", on_done, fn(progress), None))
            except Exception as exc:  # report to UI
                log.exception("%s failed", label)
                self.events.put(("done", on_done, None, exc))

        threading.Thread(target=worker, daemon=True).start()

    def _pump(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "log":
                    self._append_log(ev[1], ev[2])
                elif kind == "progress":
                    _, msg, frac = ev
                    self.status.set(msg)
                    if frac is not None:
                        self.progress.stop()
                        self.progress.configure(mode="determinate", value=frac)
                elif kind == "done":
                    _, cb, result, exc = ev
                    self.busy = False
                    self.progress.stop()
                    self.progress.configure(mode="determinate", value=0)
                    if exc is not None:
                        self.status.set(f"Error: {exc}")
                        messagebox.showerror("Error", str(exc))
                    else:
                        self.status.set("Done")
                        cb(result)
                elif kind == "account":
                    self._show_account(*ev[1:])
                elif kind == "engine_stopped":
                    self._engine_stopped()
        except queue.Empty:
            pass
        self.after(150, self._pump)

    # ----------------------------------------------------------------- settings tab
    def _build_settings(self, nb):
        tab = ttk.Frame(nb)
        nb.add(tab, text="⚙  Settings")
        top = ttk.Frame(tab)
        top.pack(fill="x", padx=10, pady=8)
        ttk.Button(top, text="Save settings", style="Accent.TButton", command=self.save_settings).pack(side="left")
        ttk.Button(top, text="Load from file…", command=self.load_settings_file).pack(side="left", padx=6)
        ttk.Button(top, text="Export to file…", command=self.export_settings_file).pack(side="left")
        ttk.Button(top, text="Reset to defaults", command=self.reset_settings).pack(side="left", padx=6)
        ttk.Label(top, text=f"Saved to {CONFIG_PATH}", style="Help.TLabel").pack(side="right")

        sf = ScrollFrame(tab)
        sf.pack(fill="both", expand=True, padx=6)
        body = sf.inner
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        cols = [ttk.Frame(body), ttk.Frame(body)]
        cols[0].grid(row=0, column=0, sticky="nsew", padx=4)
        cols[1].grid(row=0, column=1, sticky="nsew", padx=4)

        # Connection + market
        conn = ttk.LabelFrame(cols[0], text="OANDA connection", padding=8)
        conn.pack(fill="x", pady=4)
        self.env_var = tk.StringVar(value=self.cfg.broker.environment)
        self.token_var = tk.StringVar(value=self.cfg.broker.api_token)
        self.account_var = tk.StringVar(value=self.cfg.broker.account_id)
        self.instruments_var = tk.StringVar(value=", ".join(self.cfg.instruments))
        self.timeframe_var = tk.StringVar(value=self.cfg.timeframe)
        r = 0
        ttk.Label(conn, text="Account type").grid(row=r, column=0, sticky="w")
        ttk.Combobox(conn, textvariable=self.env_var, values=["practice", "live"], state="readonly",
                     width=12).grid(row=r, column=1, sticky="w", pady=2)
        ttk.Label(conn, text="practice = demo money", style="Help.TLabel").grid(row=r, column=2, sticky="w")
        r += 1
        ttk.Label(conn, text="API token").grid(row=r, column=0, sticky="w")
        self.token_entry = ttk.Entry(conn, textvariable=self.token_var, show="•", width=34)
        self.token_entry.grid(row=r, column=1, columnspan=2, sticky="we", pady=2)
        r += 1
        ttk.Label(conn, text="Account ID").grid(row=r, column=0, sticky="w")
        ttk.Entry(conn, textvariable=self.account_var, width=34).grid(row=r, column=1, columnspan=2,
                                                                     sticky="we", pady=2)
        r += 1
        btns = ttk.Frame(conn)
        btns.grid(row=r, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.show_token = tk.BooleanVar(value=False)
        ttk.Checkbutton(btns, text="Show token", variable=self.show_token,
                        command=lambda: self.token_entry.configure(show="" if self.show_token.get() else "•")
                        ).pack(side="left")
        ttk.Button(btns, text="Test connection", command=self.test_connection).pack(side="left", padx=8)
        r += 1
        ttk.Label(conn, text="Credentials are saved only to ~/MoneyBot/.env on this computer.",
                  style="Help.TLabel").grid(row=r, column=0, columnspan=3, sticky="w")
        conn.columnconfigure(2, weight=1)

        mkt = ttk.LabelFrame(cols[0], text="Market", padding=8)
        mkt.pack(fill="x", pady=4)
        ttk.Label(mkt, text="Pairs").grid(row=0, column=0, sticky="w")
        ttk.Entry(mkt, textvariable=self.instruments_var, width=34).grid(row=0, column=1, sticky="we", pady=2)
        ttk.Label(mkt, text="comma-separated, e.g. EUR_USD, GBP_USD", style="Help.TLabel").grid(
            row=1, column=1, sticky="w")
        ttk.Label(mkt, text="Timeframe").grid(row=2, column=0, sticky="w")
        ttk.Combobox(mkt, textvariable=self.timeframe_var, values=["M1", "M5", "M15", "M30", "H1"],
                     state="readonly", width=8).grid(row=2, column=1, sticky="w", pady=2)
        mkt.columnconfigure(1, weight=1)

        # Generated sections
        self.form: dict[tuple[str, str], tuple[tk.StringVar, object]] = {}
        for title, attr, cls, col in SECTIONS:
            box = ttk.LabelFrame(cols[col], text=title, padding=8)
            box.pack(fill="x", pady=4)
            section = getattr(self.cfg, attr)
            for i, f in enumerate(fields(cls)):
                value = getattr(section, f.name)
                label, hint = HELP.get(f.name, (f.name, ""))
                var = tk.StringVar(value=_fmt(value))
                ttk.Label(box, text=label).grid(row=i, column=0, sticky="w")
                ttk.Entry(box, textvariable=var, width=12).grid(row=i, column=1, sticky="w", padx=6, pady=1)
                ttk.Label(box, text=hint, style="Help.TLabel").grid(row=i, column=2, sticky="w")
                self.form[(attr, f.name)] = (var, value)
            box.columnconfigure(2, weight=1)

    def _refresh_form(self):
        self.env_var.set(self.cfg.broker.environment)
        self.token_var.set(self.cfg.broker.api_token)
        self.account_var.set(self.cfg.broker.account_id)
        self.instruments_var.set(", ".join(self.cfg.instruments))
        self.timeframe_var.set(self.cfg.timeframe)
        for (attr, name), (var, _) in self.form.items():
            value = getattr(getattr(self.cfg, attr), name)
            var.set(_fmt(value))
            self.form[(attr, name)] = (var, value)
        self._refresh_validation_form()

    def apply_form(self) -> Config:
        """Copy form values into self.cfg (raises ValueError with a readable message)."""
        cfg = self.cfg
        cfg.broker.environment = self.env_var.get()
        cfg.broker.api_token = self.token_var.get().strip()
        cfg.broker.account_id = self.account_var.get().strip()
        pairs = [p.strip().upper().replace("/", "_") for p in self.instruments_var.get().split(",") if p.strip()]
        if not pairs or any(len(p.split("_")) != 2 for p in pairs):
            raise ValueError("Pairs must look like EUR_USD, GBP_USD")
        cfg.instruments = pairs
        cfg.timeframe = self.timeframe_var.get()
        for (attr, name), (var, like) in self.form.items():
            try:
                setattr(getattr(cfg, attr), name, _parse(var.get(), like))
            except Exception:
                label = HELP.get(name, (name,))[0]
                raise ValueError(f"'{label}' has an invalid value: {var.get()!r}") from None
        self._apply_validation_form()
        # Let the real classes validate the combination.
        from .session import TradingSession
        from .strategy import EmaRsiStrategy
        EmaRsiStrategy(cfg.strategy)
        TradingSession(cfg.session)
        return cfg

    def save_settings(self, quiet=False):
        try:
            self.apply_form()
        except ValueError as exc:
            messagebox.showerror("Invalid setting", str(exc))
            return False
        save_config(self.cfg, CONFIG_PATH)
        if self.cfg.broker.api_token or self.cfg.broker.account_id:
            save_env(ENV_PATH, self.cfg.broker.api_token, self.cfg.broker.account_id)
        self.status.set(f"Settings saved to {CONFIG_PATH}")
        if not quiet:
            messagebox.showinfo("Saved", "Settings saved.")
        return True

    def load_settings_file(self):
        path = filedialog.askopenfilename(filetypes=[("YAML", "*.yaml *.yml"), ("All", "*")])
        if not path:
            return
        try:
            token, acct = self.cfg.broker.api_token, self.cfg.broker.account_id
            self.cfg = load_config(path, env_path=ENV_PATH)
            self.cfg.broker.api_token = self.cfg.broker.api_token or token
            self.cfg.broker.account_id = self.cfg.broker.account_id or acct
            self._refresh_form()
            self.status.set(f"Loaded {path} (not saved yet)")
        except Exception as exc:
            messagebox.showerror("Could not load", str(exc))

    def export_settings_file(self):
        try:
            self.apply_form()
        except ValueError as exc:
            messagebox.showerror("Invalid setting", str(exc))
            return
        path = filedialog.asksaveasfilename(defaultextension=".yaml", filetypes=[("YAML", "*.yaml")])
        if path:
            save_config(self.cfg, path)
            self.status.set(f"Exported to {path} (credentials not included)")

    def reset_settings(self):
        if not messagebox.askyesno("Reset", "Reset all strategy/risk settings to defaults?"):
            return
        token, acct = self.token_var.get(), self.account_var.get()
        self.cfg = Config()
        self.cfg.broker.api_token, self.cfg.broker.account_id = token, acct
        self._refresh_form()

    def _make_broker(self):
        from .broker.oanda import OandaBroker
        return OandaBroker(self.cfg.broker.api_token, self.cfg.broker.account_id, self.cfg.broker.environment)

    def test_connection(self):
        def task(progress):
            return self._make_broker().get_account()

        def done(acct):
            messagebox.showinfo("Connected", f"OANDA {self.cfg.broker.environment} account OK\n\n"
                                f"Balance: {acct.balance:,.2f} {acct.currency}\nNAV: {acct.nav:,.2f}")

        self.run_task("Connecting to OANDA", task, done)

    # ----------------------------------------------------------------- data tab
    def _build_data(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="📁  Data")
        ttk.Label(tab, text="Historical price data", style="H.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Backtests and validation use these CSV files (time,open,high,low,close). "
                            "Download from OANDA or add your own.", style="Help.TLabel").pack(anchor="w")

        dl = ttk.LabelFrame(tab, text="Download from OANDA", padding=8)
        dl.pack(fill="x", pady=8)
        self.dl_days = tk.StringVar(value="365")
        ttk.Label(dl, text="Days of history").pack(side="left")
        ttk.Entry(dl, textvariable=self.dl_days, width=6).pack(side="left", padx=6)
        ttk.Label(dl, text="for the pairs and timeframe in Settings").pack(side="left")
        ttk.Button(dl, text="Download", style="Accent.TButton", command=self.download_data).pack(side="left", padx=10)

        files = ttk.LabelFrame(tab, text="Data files to use", padding=8)
        files.pack(fill="both", expand=True)
        frame, self.data_tree = _table(files, ("Pair", "File", "Candles", "From", "To"),
                                       {"Pair": 90, "File": 380, "Candles": 80, "From": 110, "To": 110},
                                       height=10)
        frame.pack(fill="both", expand=True)
        row = ttk.Frame(files)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Add CSV…", command=self.add_csv).pack(side="left")
        ttk.Button(row, text="Remove selected", command=self.remove_csv).pack(side="left", padx=6)
        ttk.Button(row, text="Rescan data folder", command=self._scan_data_dir).pack(side="left")
        self.synthetic_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Use synthetic demo data instead (for trying the app; results are meaningless)",
                        variable=self.synthetic_var).pack(side="right")

    def _add_data_file(self, inst: str, path: str):
        from .data import load_csv
        try:
            df = load_csv(path)
        except Exception as exc:
            messagebox.showerror("Bad CSV", f"{path}:\n{exc}")
            return
        self.data_files[inst] = path
        if self.data_tree.exists(inst):
            self.data_tree.delete(inst)
        span = (f"{df.index[0]:%Y-%m-%d}", f"{df.index[-1]:%Y-%m-%d}") if len(df) else ("", "")
        self.data_tree.insert("", "end", iid=inst, values=(inst, path, f"{len(df):,}", *span))

    def _scan_data_dir(self):
        for p in sorted(DATA_DIR.glob("*_*_*.csv")):
            inst = "_".join(p.stem.split("_")[:2])
            if inst not in self.data_files:
                self._add_data_file(inst, str(p))

    def add_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("All", "*")])
        if not path:
            return
        guess = "_".join(Path(path).stem.upper().split("_")[:2])
        inst = _ask_string(self, "Pair", "Which pair is this file? (e.g. EUR_USD)", guess)
        if inst:
            self._add_data_file(inst.strip().upper().replace("/", "_"), path)

    def remove_csv(self):
        for iid in self.data_tree.selection():
            self.data_tree.delete(iid)
            self.data_files.pop(iid, None)

    def download_data(self):
        try:
            days = int(self.dl_days.get())
        except ValueError:
            messagebox.showerror("Invalid", "Days must be a number")
            return

        def task(progress):
            from .data import save_csv
            broker = self._make_broker()
            start = datetime.now(timezone.utc) - timedelta(days=days)
            out = {}
            for i, inst in enumerate(self.cfg.instruments):
                progress(f"Downloading {inst}…", i / len(self.cfg.instruments))
                df = broker.fetch_history(inst, self.cfg.timeframe, start)
                path = DATA_DIR / f"{inst}_{self.cfg.timeframe}.csv"
                save_csv(df, path)
                out[inst] = str(path)
            return out

        def done(out):
            for inst, path in out.items():
                self._add_data_file(inst, path)
            messagebox.showinfo("Downloaded", f"Saved {len(out)} file(s) to {DATA_DIR}")

        self.run_task("Downloading history", task, done)

    def _data_loader(self):
        """Capture the data choice on the UI thread; returns a loader safe to call from a worker."""
        synthetic, files = self.synthetic_var.get(), dict(self.data_files)

        def load() -> dict:
            from .data import load_csv, synthetic_candles
            if synthetic:
                return {"EUR_USD": synthetic_candles(days=120)}
            if not files:
                raise ValueError("No data yet. Go to the Data tab: download history from OANDA, add a CSV, "
                                 "or tick 'Use synthetic demo data'.")
            return {inst: load_csv(path) for inst, path in files.items()}

        return load

    # ----------------------------------------------------------------- backtest tab
    def _build_backtest(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="📈  Backtest")
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Button(top, text="▶  Run backtest", style="Accent.TButton", command=self.run_backtest).pack(side="left")
        ttk.Button(top, text="Export trades…", command=self.export_trades).pack(side="left", padx=6)
        ttk.Label(top, text="Uses the current Settings and Data. A good backtest is necessary, never sufficient — "
                            "also run Validate.", style="Help.TLabel").pack(side="left", padx=10)

        cards = ttk.Frame(tab)
        cards.pack(fill="x", pady=8)
        self.bt_cards = {}
        for key, label in [("net_pnl", "Net P/L"), ("return_pct", "Return"), ("trades", "Trades"),
                           ("win_rate_pct", "Win rate"), ("profit_factor", "Profit factor"),
                           ("max_drawdown_pct", "Max drawdown")]:
            box = ttk.Frame(cards, padding=(10, 4), relief="groove")
            box.pack(side="left", padx=4, fill="x", expand=True)
            ttk.Label(box, text=label, style="Help.TLabel").pack(anchor="w")
            var = tk.StringVar(value="—")
            lbl = ttk.Label(box, textvariable=var, style="Big.TLabel")
            lbl.pack(anchor="w")
            self.bt_cards[key] = (var, lbl)

        pane = ttk.PanedWindow(tab, orient="vertical")
        pane.pack(fill="both", expand=True)
        self.chart = EquityChart(pane, height=260)
        pane.add(self.chart, weight=3)
        frame, self.trades_tree = _table(
            pane, ("Pair", "Side", "Units", "Entry time", "Entry", "Exit", "Reason", "P/L", "R"),
            {"Pair": 80, "Side": 50, "Units": 80, "Entry time": 140, "Entry": 80, "Exit": 80,
             "Reason": 100, "P/L": 80, "R": 60}, height=8)
        pane.add(frame, weight=2)
        self.last_result = None

    def run_backtest(self):
        load = self._data_loader()

        def task(progress):
            from .backtest import Backtester
            return Backtester(self.cfg).run(load())

        self.run_task("Backtesting", task, self._show_backtest)

    def _show_backtest(self, res):
        self.last_result = res
        s = res.stats
        fmt = {
            "net_pnl": (f"{s.get('net_pnl', 0):+,.2f}", s.get("net_pnl", 0) >= 0),
            "return_pct": (f"{s.get('return_pct', 0):+.2f}%", s.get("return_pct", 0) >= 0),
            "trades": (str(s.get("trades", 0)), None),
            "win_rate_pct": (f"{s.get('win_rate_pct', 0):.1f}%", None),
            "profit_factor": (f"{s.get('profit_factor', 0):.2f}", s.get("profit_factor", 0) >= 1),
            "max_drawdown_pct": (f"{s.get('max_drawdown_pct', 0):.2f}%", None),
        }
        for key, (text, good) in fmt.items():
            var, lbl = self.bt_cards[key]
            var.set(text)
            lbl.configure(foreground="" if good is None else COLORS["good" if good else "bad"])
        self.chart.plot(res.equity, res.initial_balance)
        self.trades_tree.delete(*self.trades_tree.get_children())
        for t in res.trades:
            self.trades_tree.insert("", "end", values=(
                t.instrument, "BUY" if t.direction > 0 else "SELL", f"{t.units:,}",
                f"{t.entry_time:%Y-%m-%d %H:%M}", f"{t.entry_price:.5f}", f"{t.exit_price:.5f}",
                t.reason, f"{t.pnl:+.2f}", f"{t.r_multiple:+.2f}"))
        self.status.set(f"Backtest: {s.get('trades', 0)} trades, {s.get('return_pct', 0):+.2f}%")

    def export_trades(self):
        if not self.last_result:
            messagebox.showinfo("Nothing to export", "Run a backtest first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            self.last_result.trades_frame().to_csv(path, index=False)

    # ----------------------------------------------------------------- validate tab
    def _build_validate(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="🔬  Validate")
        ttk.Label(tab, text="Is there a real edge?", style="H.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Walk-forward test: picks the best parameters on past data, then measures them on the "
                            "next period they have never seen — like live trading. Then Monte Carlo shows the range "
                            "of outcomes. Use 6–12+ months of data.", style="Help.TLabel", wraplength=1000
                  ).pack(anchor="w")

        opts = ttk.Frame(tab)
        opts.pack(fill="x", pady=8)
        self.val_vars = {}
        for name in ("folds", "min_trades", "monte_carlo_runs"):
            ttk.Label(opts, text=HELP[name][0]).pack(side="left")
            var = tk.StringVar()
            ttk.Entry(opts, textvariable=var, width=7).pack(side="left", padx=(4, 14))
            self.val_vars[name] = var
        ttk.Button(opts, text="▶  Run validation", style="Accent.TButton", command=self.run_validation
                   ).pack(side="left", padx=10)

        grid_box = ttk.LabelFrame(tab, text="Parameter values to try (YAML: setting: [values])", padding=6)
        grid_box.pack(fill="x")
        self.grid_text = tk.Text(grid_box, height=6, font=("TkFixedFont", 9))
        self.grid_text.pack(fill="x")
        self._refresh_validation_form()

        self.verdict_var = tk.StringVar(value="Run validation to get a verdict.")
        self.verdict_lbl = ttk.Label(tab, textvariable=self.verdict_var, wraplength=1000,
                                     font=("TkDefaultFont", 11, "bold"))
        self.verdict_lbl.pack(anchor="w", pady=8)

        lower = ttk.Frame(tab)
        lower.pack(fill="both", expand=True)
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=1, minsize=290)
        lower.rowconfigure(0, weight=1)
        frame, self.fold_tree = _table(
            lower, ("Fold", "Test period", "In-sample R", "Out-of-sample R", "Trades", "Chosen parameters"),
            {"Fold": 40, "Test period": 150, "In-sample R": 85, "Out-of-sample R": 105, "Trades": 55,
             "Chosen parameters": 230}, height=6)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        frame2, self.val_tree = _table(lower, ("Metric", "Value"), {"Metric": 190, "Value": 80}, height=6)
        frame2.grid(row=0, column=1, sticky="nsew")

    def _refresh_validation_form(self):
        if not hasattr(self, "val_vars"):
            return
        for name, var in self.val_vars.items():
            var.set(str(getattr(self.cfg.validation, name)))
        self.grid_text.delete("1.0", "end")
        self.grid_text.insert("1.0", yaml.safe_dump(self.cfg.validation.grid, default_flow_style=None,
                                                    sort_keys=False))

    def _apply_validation_form(self):
        if not hasattr(self, "val_vars"):
            return
        for name, var in self.val_vars.items():
            try:
                setattr(self.cfg.validation, name, int(var.get()))
            except ValueError:
                raise ValueError(f"'{HELP[name][0]}' must be a whole number") from None
        try:
            grid = yaml.safe_load(self.grid_text.get("1.0", "end")) or {}
            assert isinstance(grid, dict) and all(isinstance(v, list) and v for v in grid.values())
        except Exception:
            raise ValueError("Parameter grid must be YAML like:  stop_atr_mult: [1.0, 1.5]") from None
        valid = {f.name for f in fields(StrategyConfig)}
        bad = set(grid) - valid
        if bad:
            raise ValueError(f"Unknown strategy settings in grid: {sorted(bad)}")
        self.cfg.validation.grid = grid

    def run_validation(self):
        load = self._data_loader()

        def task(progress):
            from .validate import walk_forward
            return walk_forward(self.cfg, load(), progress)

        self.run_task("Validating", task, self._show_validation)

    def _show_validation(self, rep):
        v = rep.verdict
        color = COLORS["good"] if v.startswith("PROMISING") else COLORS["bad"] if v.startswith("NO EDGE") \
            else COLORS["warn"]
        self.verdict_var.set(v)
        self.verdict_lbl.configure(foreground=color)
        self.fold_tree.delete(*self.fold_tree.get_children())
        for f in rep.folds:
            params = ", ".join(f"{k}={val}" for k, val in f.params.items())
            self.fold_tree.insert("", "end", values=(
                f.fold, f"{f.test_start:%Y-%m-%d} → {f.test_end:%Y-%m-%d}", f"{f.train_avg_r:+.3f}",
                f"{f.test_avg_r:+.3f}", f.test_trades, params))
        self.val_tree.delete(*self.val_tree.get_children())
        names = {
            "trades": "Out-of-sample trades", "avg_r": "Avg R per trade (unseen data)",
            "in_sample_avg_r": "Avg R per trade (tuning data)", "total_r": "Total R",
            "win_rate_pct": "Win rate %", "profit_factor": "Profit factor", "p_value": "p-value (luck chance)",
            "t_stat": "t-statistic",
            "return_pct_p5": "MC return % (bad 5%)", "return_pct_median": "MC return % (median)",
            "return_pct_p95": "MC return % (good 5%)", "prob_loss_pct": "MC chance of losing %",
            "max_drawdown_pct_median": "MC max drawdown % (typical)",
            "max_drawdown_pct_p95": "MC max drawdown % (bad 5%)",
        }
        for src in (rep.summary, rep.monte_carlo):
            for k, val in src.items():
                if k in names:
                    self.val_tree.insert("", "end", values=(names[k], val))

    # ----------------------------------------------------------------- trade tab
    def _build_trade(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="🤖  Trade")
        top = ttk.Frame(tab)
        top.pack(fill="x")
        self.mode_var = tk.StringVar(value="dry")
        modes = ttk.LabelFrame(top, text="Mode", padding=6)
        modes.pack(side="left")
        for val, text in [("dry", "Dry run (no orders sent)"), ("real", "Send orders to OANDA")]:
            ttk.Radiobutton(modes, text=text, value=val, variable=self.mode_var).pack(anchor="w")
        ctrl = ttk.Frame(top)
        ctrl.pack(side="left", padx=14)
        self.start_btn = ttk.Button(ctrl, text="▶  Start bot", style="Accent.TButton", command=self.start_engine)
        self.start_btn.pack(fill="x")
        self.stop_btn = ttk.Button(ctrl, text="■  Stop bot", command=self.stop_engine, state="disabled")
        self.stop_btn.pack(fill="x", pady=4)
        ttk.Button(ctrl, text="Close all bot trades now", style="Danger.TButton",
                   command=self.flatten_now).pack(fill="x")

        acct = ttk.LabelFrame(top, text="Account", padding=8)
        acct.pack(side="left", fill="both", expand=True)
        self.acct_vars = {k: tk.StringVar(value="—") for k in ("state", "env", "balance", "nav", "trades")}
        for i, (k, label) in enumerate([("state", "Bot"), ("env", "Account"), ("balance", "Balance"),
                                        ("nav", "Equity (NAV)"), ("trades", "Bot trades open")]):
            ttk.Label(acct, text=label, style="Help.TLabel").grid(row=0, column=i, sticky="w", padx=8)
            ttk.Label(acct, textvariable=self.acct_vars[k], font=("TkDefaultFont", 11, "bold")
                      ).grid(row=1, column=i, sticky="w", padx=8)
        self.acct_vars["state"].set("Stopped")

        frame, self.open_tree = _table(tab, ("ID", "Pair", "Units", "Entry", "Stop", "Unrealized P/L"),
                                       {"ID": 70, "Pair": 90, "Units": 90, "Entry": 90, "Stop": 90,
                                        "Unrealized P/L": 110}, height=4)
        frame.pack(fill="x", pady=8)

        logbox = ttk.LabelFrame(tab, text="Activity log", padding=4)
        logbox.pack(fill="both", expand=True)
        self.log_text = tk.Text(logbox, height=12, font=("TkFixedFont", 9), state="disabled", wrap="none",
                                background="#0f172a", foreground="#e2e8f0", insertbackground="white")
        sb = ttk.Scrollbar(logbox, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.log_text.tag_configure("WARNING", foreground="#fbbf24")
        self.log_text.tag_configure("ERROR", foreground="#f87171")

    def _append_log(self, line: str, level: int):
        self.log_text.configure(state="normal")
        tag = "ERROR" if level >= logging.ERROR else "WARNING" if level >= logging.WARNING else ""
        self.log_text.insert("end", line + "\n", tag)
        if int(self.log_text.index("end-1c").split(".")[0]) > 2000:
            self.log_text.delete("1.0", "500.0")
        self.log_text.configure(state="disabled")
        self.log_text.see("end")

    def start_engine(self):
        if self.engine_thread and self.engine_thread.is_alive():
            return
        if not self.save_settings(quiet=True):
            return
        dry = self.mode_var.get() == "dry"
        if self.cfg.broker.environment == "live" and not dry:
            ok = messagebox.askyesno(
                "REAL MONEY",
                "You are about to let the bot trade a LIVE account with real money.\n\n"
                "• Losses are possible and can exceed what you expect (gaps, slippage).\n"
                "• Did this strategy pass Validate and weeks of practice trading?\n\n"
                "Start live trading?", icon="warning")
            if not ok:
                return
        try:
            from .engine import TradingEngine
            self.engine = TradingEngine(self.cfg, self._make_broker(), dry_run=dry)
        except Exception as exc:
            messagebox.showerror("Cannot start", str(exc))
            return
        self.engine_stop.clear()
        self.engine_thread = threading.Thread(target=self._engine_main, daemon=True)
        self.engine_thread.start()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.acct_vars["state"].set("Running (dry run)" if dry else "Running")
        self.acct_vars["env"].set(self.cfg.broker.environment.upper())
        threading.Thread(target=self._account_poller, daemon=True).start()

    def _engine_main(self):
        try:
            self.engine.run_forever(self.engine_stop)
        except Exception:
            log.exception("Engine crashed")
        finally:
            self.events.put(("engine_stopped",))

    def _account_poller(self):
        broker = None
        while not self.engine_stop.is_set():
            try:
                broker = broker or self._make_broker()
                acct = broker.get_account()
                trades = [t for t in broker.get_open_trades() if t.tag == "forexbot"]
                self.events.put(("account", acct, trades))
            except Exception as exc:
                log.warning("Account refresh failed: %s", exc)
            self.engine_stop.wait(10)

    def _show_account(self, acct, trades):
        self.acct_vars["balance"].set(f"{acct.balance:,.2f} {acct.currency}")
        self.acct_vars["nav"].set(f"{acct.nav:,.2f}")
        self.acct_vars["trades"].set(str(len(trades)))
        self.open_tree.delete(*self.open_tree.get_children())
        for t in trades:
            self.open_tree.insert("", "end", values=(
                t.id, t.instrument, f"{t.units:,}", f"{t.price:.5f}",
                f"{t.stop_loss:.5f}" if t.stop_loss else "—", f"{t.unrealized_pl:+.2f}"))

    def stop_engine(self):
        self.engine_stop.set()
        self.acct_vars["state"].set("Stopping…")
        self.stop_btn.configure(state="disabled")

    def _engine_stopped(self):
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.acct_vars["state"].set("Stopped")
        log.info("Bot stopped. Open trades keep their stop-loss/take-profit at OANDA.")

    def flatten_now(self):
        if not messagebox.askyesno("Close trades", "Close every open trade this bot opened, at market, now?"):
            return

        def task(progress):
            from .engine import TradingEngine
            TradingEngine(self.cfg, self._make_broker()).flatten("closed from the app")

        self.run_task("Closing bot trades", task, lambda _: messagebox.showinfo("Done", "Bot trades closed."))

    def _on_close(self):
        if self.engine_thread and self.engine_thread.is_alive():
            if not messagebox.askyesno("Quit", "The bot is running. Stop it and quit?\n"
                                               "(Open trades keep their broker-side stops.)"):
                return
            self.engine_stop.set()
        self.destroy()


def _ask_string(parent, title, prompt, initial=""):
    from tkinter import simpledialog
    return simpledialog.askstring(title, prompt, initialvalue=initial, parent=parent)


def main():
    app = MoneyBotApp()
    app.mainloop()


if __name__ == "__main__":
    main()
