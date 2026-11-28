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
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from . import theme as T
from .config import (APP_DIR, BacktestConfig, Config, EngineConfig, RiskConfig, SessionConfig,
                     StrategyConfig, load_config, save_config, save_env)

CONFIG_PATH = APP_DIR / "config.yaml"
ENV_PATH = APP_DIR / ".env"
DATA_DIR = APP_DIR / "data"
LOG_DIR = APP_DIR / "logs"
EVIDENCE_DIR = APP_DIR / "evidence"

log = logging.getLogger("forexbot.gui")

# Friendly labels and one-line help for every setting shown in the form.
HELP = {
    "ema_fast": ("Fast EMA", "candles, short-term trend"),
    "ema_slow": ("Slow EMA", "candles, crosses the fast EMA"),
    "ema_trend": ("Trend EMA", "only trade in its direction"),
    "rsi_period": ("RSI period", "momentum lookback"),
    "rsi_long_min": ("RSI long min", "buys need RSI at least this"),
    "rsi_long_max": ("RSI long max", "and at most this"),
    "rsi_short_min": ("RSI short min", "sells need RSI at least this"),
    "rsi_short_max": ("RSI short max", "and at most this"),
    "atr_period": ("ATR period", "volatility lookback for stops"),
    "stop_atr_mult": ("Stop, x ATR", "stop-loss distance"),
    "take_profit_atr_mult": ("Target, x ATR", "take-profit distance"),
    "adx_period": ("ADX period", "trend-strength lookback"),
    "adx_min": ("Minimum ADX", "0 is off; 20–25 skips choppy markets"),
    "breakeven_at_r": ("Breakeven at R", "0 is off; 1 moves the stop to entry at +1R"),
    "risk_per_trade_pct": ("Risk per trade, %", "of balance lost if a stop is hit"),
    "max_daily_loss_pct": ("Max daily loss, %", "stops trading for the day"),
    "max_open_trades": ("Max open trades", "across all pairs"),
    "max_spread_pips": ("Max spread, pips", "skips entries when wider"),
    "timezone": ("Timezone", "e.g. UTC or Europe/London"),
    "start": ("Entries from", "HH:MM"),
    "end": ("Entries until", "HH:MM"),
    "flatten_at": ("Close everything at", "HH:MM, nothing held overnight"),
    "weekdays": ("Weekdays", "0 is Monday, 4 is Friday"),
    "initial_balance": ("Start balance", "for backtests"),
    "account_currency": ("Account currency", "for backtests"),
    "spread_pips": ("Spread, pips", "cost per trade"),
    "commission_per_100k": ("Commission per 100k", "per side"),
    "slippage_pips": ("Slippage, pips", "per market fill"),
    "conversion_rates": ("Conversion rates", "for crosses, e.g. GBP_USD=1.27"),
    "poll_seconds": ("Check prices every, s", "live bot polling interval"),
    "folds": ("Test periods", ""),
    "min_trades": ("Min trades", ""),
    "monte_carlo_runs": ("Simulations", ""),
}

SECTIONS = [  # (title, Config attribute, dataclass, column)
    ("Strategy", "strategy", StrategyConfig, 0),
    ("Risk limits", "risk", RiskConfig, 1),
    ("Trading hours", "session", SessionConfig, 1),
    ("Backtest costs", "backtest", BacktestConfig, 1),
    ("Live bot", "engine", EngineConfig, 0),
]

PAGES = [  # key, nav label, header title, header description
    ("settings", "Settings", "Settings", "Your OANDA account, the pairs to trade, and the strategy's rules."),
    ("data", "Price data", "Price data", "History the backtest and validation run on."),
    ("backtest", "Backtest", "Backtest", "How the current settings would have traded the past."),
    ("validate", "Validate", "Validate", "Whether the strategy holds up on data it was not tuned on."),
    ("strategies", "Strategies", "Strategies",
     "Approaches with published evidence, tested on 25 years of real data."),
    ("trade", "Trade", "Trade", "Run the bot against your OANDA account."),
]

# Market sessions in their own cities' local time (DST handled by zoneinfo).
MARKETS = [("Tokyo", "Asia/Tokyo", 9, 18), ("London", "Europe/London", 8, 17),
           ("New York", "America/New_York", 8, 17)]

STRATEGY_CHOICES = {  # Trade page label -> engine key
    "Trend + carry + value, monthly": "combined",
    "Trend following, monthly": "trend",
    "Carry, monthly": "carry",
    "Value, monthly": "value",
    "Intraday EMA/RSI day trader": "intraday",
}
BOT_TAGS = ("forexbot", "forexbot-factor")

VERDICTS = {  # prefix -> (headline, accent, tint)
    "PROMISING": ("Promising, not guaranteed", T.PROFIT, T.PROFIT_TINT),
    "NO EDGE": ("No edge", T.LOSS, T.LOSS_TINT),
    "WEAK": ("Weak or unproven", T.CAUTION, T.CAUTION_TINT),
    "INCONCLUSIVE": ("Inconclusive", T.CAUTION, T.CAUTION_TINT),
}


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


def _hm(minutes: float) -> str:
    minutes = int(round(minutes))
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


class QueueLogHandler(logging.Handler):
    def __init__(self, q: queue.Queue):
        super().__init__()
        self.q = q
        self.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))

    def emit(self, record):
        self.q.put(("log", self.format(record), record.levelno))


class ScrollFrame(ttk.Frame):
    """A vertically scrollable container."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=T.PAPER)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self.canvas.bind_all("<Button-4>", lambda e: self._scroll(-2), add="+")
        self.canvas.bind_all("<Button-5>", lambda e: self._scroll(2), add="+")

    def _scroll(self, n):
        if self.winfo_ismapped():
            self.canvas.yview_scroll(n, "units")

    def _wheel(self, event):
        self._scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1))


class SessionBand(tk.Canvas):
    """24-hour strip: Tokyo/London/New York sessions, the bot's entry window, and now."""

    LEFT = 64

    def __init__(self, parent, fonts: T.Fonts, get_session):
        super().__init__(parent, width=470, height=112, background=T.PAPER, highlightthickness=0)
        self.fonts = fonts
        self.get_session = get_session   # () -> SessionConfig
        self.bind("<Configure>", lambda e: self.redraw())

    def _x(self, minutes: float) -> float:
        w = self.winfo_width() - 8
        return self.LEFT + (w - self.LEFT) * minutes / 1440

    def _segment(self, y0, y1, start_min, end_min, **kw):
        """Draw [start, end) in minutes, wrapping past midnight."""
        if end_min <= start_min:
            self.create_rectangle(self._x(start_min), y0, self._x(1440), y1, **kw)
            self.create_rectangle(self._x(0), y0, self._x(end_min), y1, **kw)
        else:
            self.create_rectangle(self._x(start_min), y0, self._x(end_min), y1, **kw)

    def redraw(self):
        self.delete("all")
        if self.winfo_width() < 200:
            return
        sc = self.get_session()
        try:
            tz = ZoneInfo(sc.timezone)
        except Exception:
            tz = timezone.utc
        now = datetime.now(tz)
        mins = lambda s: int(s.split(":")[0]) * 60 + int(s.split(":")[1])
        try:
            start, end, flat = mins(sc.start), mins(sc.end), mins(sc.flatten_at)
        except Exception:
            return
        now_m = now.hour * 60 + now.minute
        trading_day = now.weekday() in set(sc.weekdays)
        small, body = self.fonts.small, self.fonts.body_strong

        # Caption: what the bot can do right now.
        if not trading_day:
            caption, color = f"No trading on {now:%A}s in these settings", T.MUTED
        elif start <= now_m < end:
            caption, color = f"Entries open, {_hm(end - now_m)} left", T.PROFIT
        elif end <= now_m < flat:
            caption, color = f"Entries closed, closing everything in {_hm(flat - now_m)}", T.CAUTION
        else:
            until = (start - now_m) % 1440
            caption, color = f"Entries open in {_hm(until)}", T.MUTED
        self.create_text(self.LEFT, 8, text=caption, anchor="w", font=body, fill=color)
        self.create_text(self._x(1440), 8, text=f"{now:%H:%M} {sc.timezone}", anchor="e",
                         font=small, fill=T.MUTED)

        # Market sessions, converted into the bot's timezone for today.
        y = 26
        for name, zone, h0, h1 in MARKETS:
            local = datetime.now(ZoneInfo(zone)).replace(hour=h0, minute=0, second=0, microsecond=0)
            s = local.astimezone(tz)
            e = (local + timedelta(hours=h1 - h0)).astimezone(tz)
            self.create_text(self.LEFT - 8, y + 2, text=name, anchor="e", font=small, fill=T.MUTED)
            self.create_rectangle(self._x(0), y + 1, self._x(1440), y + 3, fill=T.WASH, width=0)
            self._segment(y, y + 4, s.hour * 60 + s.minute, e.hour * 60 + e.minute,
                          fill=T.PETROL_MUTED, width=0)
            y += 16

        # The bot's own day: entry window (brass) and wind-down to close-all.
        y += 2
        self.create_text(self.LEFT - 8, y + 6, text="This bot", anchor="e", font=small, fill=T.INK)
        self.create_rectangle(self._x(0), y, self._x(1440), y + 12, fill=T.WASH, width=0)
        fill = T.BRASS if trading_day else T.blend(T.BRASS, T.PAPER, 0.6)
        self._segment(y, y + 12, start, end, fill=fill, width=0)
        self._segment(y, y + 12, end, flat, fill=T.BRASS_TINT, width=0)

        # Hour ticks.
        for h in range(0, 25, 6):
            x = self._x(h * 60)
            self.create_line(x, y + 14, x, y + 17, fill=T.HAIRLINE)
            self.create_text(x, y + 25, text=f"{h:02d}", font=small, fill=T.MUTED)

        # Now marker.
        x = self._x(now_m)
        self.create_line(x, 18, x, y + 15, fill=T.PETROL, width=2)
        self.create_polygon(x - 4, 17, x + 4, 17, x, 22, fill=T.PETROL, outline="")


class EquityChart(tk.Canvas):
    """Equity curve with a tinted area, start-balance reference and end label."""

    def __init__(self, parent, fonts: T.Fonts, empty=("No backtest yet",
                 "Run one to see how the balance would have moved."), **kw):
        super().__init__(parent, background=T.PAPER, highlightthickness=0, **kw)
        self.fonts = fonts
        self.empty = empty
        self.series = None
        self.baseline = None
        self.bind("<Configure>", lambda e: self.redraw())

    def plot(self, series, baseline=None):
        self.series, self.baseline = series, baseline
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 80 or h < 60:
            return
        if self.series is None or len(self.series) < 2:
            self.create_text(w / 2, h / 2 - 8, text=self.empty[0], font=self.fonts.section, fill=T.INK)
            self.create_text(w / 2, h / 2 + 14, text=self.empty[1], font=self.fonts.body, fill=T.MUTED)
            return
        values = self.series.to_numpy(dtype=float)
        base = self.baseline if self.baseline is not None else values[0]
        lo, hi = min(values.min(), base), max(values.max(), base)
        pad = (hi - lo) * 0.12 or 1.0
        lo, hi = lo - pad, hi + pad
        left, right, top, bottom = 10, 78, 10, 26
        pw, ph = w - left - right, h - top - bottom
        y = lambda v: top + ph * (1 - (v - lo) / (hi - lo))

        for i in range(4):
            v = lo + (hi - lo) * (i + 0.5) / 4
            self.create_line(left, y(v), left + pw, y(v), fill=T.WASH)
            self.create_text(w - 4, y(v), text=f"{v:,.0f}", anchor="e", fill=T.MUTED, font=self.fonts.small)

        up = values[-1] >= base
        line_color = T.PROFIT if up else T.LOSS
        n = len(values) - 1
        step = max(1, n // max(pw, 1))
        xs = [left + pw * i / n for i in range(0, n + 1, step)] + [left + pw]
        ys = [y(values[i]) for i in range(0, n + 1, step)] + [y(values[-1])]
        pts = [c for pair in zip(xs, ys) for c in pair]
        area = [xs[0], y(base)] + pts + [xs[-1], y(base)]
        self.create_polygon(*area, fill=T.blend(line_color, T.PAPER, 0.88), outline="")
        self.create_line(left, y(base), left + pw, y(base), fill=T.MUTED, dash=(2, 3))
        self.create_text(left + pw - 4, y(base) + 9, text=f"Start {base:,.0f}", anchor="e", fill=T.MUTED,
                         font=self.fonts.small)
        self.create_line(*pts, fill=line_color, width=2)
        self.create_oval(xs[-1] - 3, ys[-1] - 3, xs[-1] + 3, ys[-1] + 3, fill=line_color, outline="")
        self.create_text(xs[-1] + 8, ys[-1], text=f"{values[-1]:,.0f}", anchor="w", fill=line_color,
                         font=self.fonts.body_strong)
        t0, t1 = self.series.index[0], self.series.index[-1]
        self.create_text(left, h - 9, text=f"{t0:%d %b %Y}", anchor="w", fill=T.MUTED, font=self.fonts.small)
        self.create_text(left + pw, h - 9, text=f"{t1:%d %b %Y}", anchor="e", fill=T.MUTED,
                         font=self.fonts.small)


def _table(parent, columns, widths=None, height=8, text_cols=1):
    """Treeview with scrollbar. The first ``text_cols`` columns are left-aligned, numbers right."""
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    for i, c in enumerate(columns):
        anchor = "w" if i < text_cols else "e"
        tree.heading(c, text=c, anchor=anchor)
        tree.column(c, width=(widths or {}).get(c, 100), anchor=anchor, stretch=True)
    tree.tag_configure("odd", background=T.WASH)
    tree.tag_configure("profit", foreground=T.PROFIT)
    tree.tag_configure("loss", foreground=T.LOSS)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tree


def _rows(tree, rows, iids=None):
    """Replace a table's rows, zebra-striped; each row is (values, extra_tags)."""
    tree.delete(*tree.get_children())
    for i, (values, tags) in enumerate(rows):
        tree.insert("", "end", iid=iids[i] if iids else None, values=values,
                    tags=(("odd",) if i % 2 else ()) + tuple(tags))


def _rule(parent, **pack):
    ttk.Frame(parent, style="Rule.TFrame", height=1).pack(fill="x", **pack)


# --------------------------------------------------------------------------- app
class MoneyBotApp(tk.Tk):
    def __init__(self):
        T.register_bundled_fonts()
        super().__init__()
        self.title("Money-bot")
        self.geometry("1200x800")
        self.minsize(1000, 660)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(exist_ok=True)
        self.fonts = T.apply(self)

        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.engine_thread: threading.Thread | None = None
        self.engine_stop = threading.Event()
        self.engine = None
        self.data_files: dict[str, str] = {}
        self._data_rows: dict[str, tuple] = {}

        self._setup_logging()
        self.cfg = self._load_initial_config()

        self._build_sidebar()
        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        self._build_header(main)
        self._build_statusbar(main)
        self.content = ttk.Frame(main)
        self.content.pack(fill="both", expand=True, padx=28, pady=(14, 0))

        self.pages: dict[str, ttk.Frame] = {}
        builders = {"settings": self._build_settings, "data": self._build_data,
                    "backtest": self._build_backtest, "validate": self._build_validate,
                    "strategies": self._build_strategies, "trade": self._build_trade}
        for key, *_ in PAGES:
            page = ttk.Frame(self.content)
            builders[key](page)
            self.pages[key] = page
        self.show_page("settings")

        for i, (key, *_) in enumerate(PAGES, start=1):
            self.bind_all(f"<Control-Key-{i}>", lambda e, k=key: self.show_page(k))

        self._scan_data_dir()
        self._set_bot_state("Stopped", T.PETROL_MUTED)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._pump)
        self.after(1000, self._tick)

    # ----------------------------------------------------------------- chrome
    def _build_sidebar(self):
        side = ttk.Frame(self, style="Side.TFrame", width=208)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ttk.Label(side, text="Money-bot", style="Brand.TLabel").pack(anchor="w", padx=18, pady=(22, 0))
        ttk.Label(side, text="Forex trading bot", style="SideMuted.TLabel").pack(anchor="w", padx=18,
                                                                                 pady=(0, 22))
        self.nav = {}
        for key, label, *_ in PAGES:
            row = tk.Frame(side, background=T.PETROL)
            row.pack(fill="x")
            bar = tk.Frame(row, width=3, background=T.PETROL)
            bar.pack(side="left", fill="y")
            lbl = ttk.Label(row, text=label, style="Nav.TLabel", cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True)
            for w in (row, lbl):
                w.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            self.nav[key] = (row, bar, lbl)

        foot = tk.Frame(side, background=T.PETROL)
        foot.pack(side="bottom", fill="x", padx=18, pady=18)
        self.env_lbl = ttk.Label(foot, style="SideMuted.TLabel")
        self.env_lbl.pack(anchor="w")
        status = tk.Frame(foot, background=T.PETROL)
        status.pack(anchor="w", pady=(4, 0))
        self.bot_dot = tk.Canvas(status, width=10, height=10, background=T.PETROL, highlightthickness=0)
        self.bot_dot.pack(side="left", padx=(0, 7))
        self.bot_state_lbl = ttk.Label(status, style="Side.TLabel")
        self.bot_state_lbl.pack(side="left")

    def _build_header(self, parent):
        head = ttk.Frame(parent)
        head.pack(fill="x", padx=28, pady=(18, 0))
        text = ttk.Frame(head)
        text.pack(side="left", fill="y", anchor="n")
        self.page_title = ttk.Label(text, style="Title.TLabel")
        self.page_title.pack(anchor="w")
        self.page_desc = ttk.Label(text, style="Muted.TLabel")
        self.page_desc.pack(anchor="w", pady=(2, 0))
        self.band = SessionBand(head, self.fonts, lambda: self.cfg.session)
        self.band.pack(side="right")
        _rule(parent, padx=28, pady=(10, 0))

    def _build_statusbar(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(side="bottom", fill="x", padx=28, pady=(6, 10))
        self.progress = ttk.Progressbar(bar, length=200, mode="determinate", maximum=1.0)
        try:
            shown = "~/" + str(APP_DIR.relative_to(Path.home()))
        except ValueError:
            shown = str(APP_DIR)
        self.status = tk.StringVar(value=f"Your files are in {shown}")
        ttk.Label(bar, textvariable=self.status, style="Muted.TLabel").pack(side="left")

    def show_page(self, key: str):
        for k, page in self.pages.items():
            page.pack_forget()
            row, bar, lbl = self.nav[k]
            active = k == key
            bg = T.PETROL_2 if active else T.PETROL
            row.configure(background=bg)
            bar.configure(background=T.BRASS if active else bg)
            lbl.configure(style="NavActive.TLabel" if active else "Nav.TLabel")
        self.pages[key].pack(fill="both", expand=True)
        _, _, title, desc = next(p for p in PAGES if p[0] == key)
        self.page_title.configure(text=title)
        self.page_desc.configure(text=desc)
        self.current_page = key

    def _set_bot_state(self, text: str, color: str):
        self.bot_state_lbl.configure(text=f"Bot {text.lower()}")
        self.bot_dot.delete("all")
        self.bot_dot.create_oval(1, 1, 9, 9, fill=color, outline="")
        live = self.cfg.broker.environment == "live"
        self.env_lbl.configure(text="Live account, real money" if live else "Practice account",
                               foreground=T.blend(T.LOSS, T.PAPER, 0.35) if live else T.PETROL_MUTED)

    def _tick(self):
        self.band.redraw()
        self.after(30_000, self._tick)

    def _section(self, parent, title: str, hint: str | None = None, pady=(18, 8)):
        """Section heading with a hairline under it; returns the body frame."""
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=pady)
        ttk.Label(box, text=title, style="Section.TLabel").pack(anchor="w")
        if hint:
            ttk.Label(box, text=hint, style="Muted.TLabel", wraplength=420, justify="left").pack(anchor="w")
        _rule(box, pady=(6, 10))
        body = ttk.Frame(box)
        body.pack(fill="x")
        return body

    def _figures(self, parent, items):
        """A row of large numbers with small labels, separated by hairlines (not boxes)."""
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(4, 4))
        out = {}
        for i, (key, label) in enumerate(items):
            if i:
                ttk.Frame(row, style="Rule.TFrame", width=1).pack(side="left", fill="y", padx=18, pady=4)
            cell = ttk.Frame(row)
            cell.pack(side="left")
            value = ttk.Label(cell, text="—", style="Figure.TLabel")
            value.pack(anchor="w")
            ttk.Label(cell, text=label, style="Muted.TLabel").pack(anchor="w")
            out[key] = value
        return out

    # ----------------------------------------------------------------- plumbing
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
            messagebox.showerror("Settings not loaded",
                                 f"{CONFIG_PATH} could not be read, so defaults are in use.\n\n{exc}")
            return Config()

    def run_task(self, label: str, fn, on_done):
        """Run ``fn(progress)`` on a worker thread; ``on_done(result)`` back on the UI thread."""
        if self.busy:
            messagebox.showinfo("Still working", "Wait for the current task to finish, then try again.")
            return
        try:
            self.apply_form()
        except ValueError as exc:
            messagebox.showerror("Check your settings", str(exc))
            return
        self.busy = True
        self.status.set(label + "…")
        self.progress.pack(side="right")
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
                    self.progress.pack_forget()
                    if exc is not None:
                        self.status.set(f"Stopped: {exc}")
                        messagebox.showerror("That didn't work", str(exc))
                    else:
                        self.status.set("Ready")
                        cb(result)
                elif kind == "account":
                    self._show_account(*ev[1:])
                elif kind == "engine_stopped":
                    self._engine_stopped()
        except queue.Empty:
            pass
        self.after(150, self._pump)

    # ----------------------------------------------------------------- settings page
    def _build_settings(self, page):
        actions = ttk.Frame(page)
        actions.pack(fill="x")
        ttk.Button(actions, text="Save settings", style="Primary.TButton", command=self.save_settings
                   ).pack(side="left")
        ttk.Button(actions, text="Load from file…", command=self.load_settings_file).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Export to file…", command=self.export_settings_file).pack(side="left", padx=8)
        ttk.Button(actions, text="Reset to defaults", style="Link.TButton", command=self.reset_settings
                   ).pack(side="left", padx=4)

        sf = ScrollFrame(page)
        sf.pack(fill="both", expand=True, pady=(4, 0))
        body = sf.inner
        cols = [ttk.Frame(body), ttk.Frame(body)]
        body.columnconfigure(0, weight=1, uniform="c")
        body.columnconfigure(1, weight=1, uniform="c")
        cols[0].grid(row=0, column=0, sticky="nsew", padx=(0, 28))
        cols[1].grid(row=0, column=1, sticky="nsew", padx=(0, 12))

        self.env_var = tk.StringVar(value=self.cfg.broker.environment)
        self.token_var = tk.StringVar(value=self.cfg.broker.api_token)
        self.account_var = tk.StringVar(value=self.cfg.broker.account_id)
        self.instruments_var = tk.StringVar(value=", ".join(self.cfg.instruments))
        self.timeframe_var = tk.StringVar(value=self.cfg.timeframe)

        conn = self._section(cols[0], "OANDA account",
                             "Practice accounts use demo money. Your login is saved only in "
                             "~/MoneyBot/.env on this computer.")
        self._field_row(conn, 0, "Account type", ttk.Combobox(
            conn, textvariable=self.env_var, values=["practice", "live"], state="readonly", width=12))
        self.token_entry = ttk.Entry(conn, textvariable=self.token_var, show="•", width=26)
        self._field_row(conn, 1, "API token", self.token_entry)
        self._field_row(conn, 2, "Account ID", ttk.Entry(conn, textvariable=self.account_var, width=26))
        btns = ttk.Frame(conn)
        btns.grid(row=3, column=1, columnspan=2, sticky="w", pady=(8, 0))
        self.show_token = tk.BooleanVar(value=False)
        ttk.Checkbutton(btns, text="Show token", variable=self.show_token,
                        command=lambda: self.token_entry.configure(show="" if self.show_token.get() else "•")
                        ).pack(side="left")
        ttk.Button(btns, text="Test connection", command=self.test_connection).pack(side="left", padx=12)
        self.env_var.trace_add("write", lambda *_: self._env_changed())

        mkt = self._section(cols[0], "Market")
        self._field_row(mkt, 0, "Pairs", ttk.Entry(mkt, textvariable=self.instruments_var, width=26),
                        "comma-separated")
        self._field_row(mkt, 1, "Timeframe", ttk.Combobox(
            mkt, textvariable=self.timeframe_var, values=["M1", "M5", "M15", "M30", "H1"], state="readonly",
            width=8), "candle size")

        self.form: dict[tuple[str, str], tuple[tk.StringVar, object]] = {}
        for title, attr, cls, col in SECTIONS:
            box = self._section(cols[col], title)
            section = getattr(self.cfg, attr)
            for i, f in enumerate(fields(cls)):
                value = getattr(section, f.name)
                label, hint = HELP.get(f.name, (f.name, ""))
                var = tk.StringVar(value=_fmt(value))
                self._field_row(box, i, label, ttk.Entry(box, textvariable=var, width=12), hint)
                self.form[(attr, f.name)] = (var, value)

    def _field_row(self, parent, row, label, widget, hint=""):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=3, padx=(0, 14))
        widget.grid(row=row, column=1, sticky="w", pady=3)
        if hint:
            ttk.Label(parent, text=hint, style="Muted.TLabel").grid(row=row, column=2, sticky="w", padx=(10, 0))
        parent.columnconfigure(2, weight=1)

    def _env_changed(self):
        self.cfg.broker.environment = self.env_var.get()
        running = self.engine_thread and self.engine_thread.is_alive()
        self._set_bot_state("Running" if running else "Stopped", T.PROFIT if running else T.PETROL_MUTED)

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
        if hasattr(self, "fee_var"):
            self.fee_var.set(f"{self.cfg.portfolio.financing_fee * 100:g}")
        self.band.redraw()

    def apply_form(self) -> Config:
        """Copy form values into self.cfg (raises ValueError with a readable message)."""
        cfg = self.cfg
        cfg.broker.environment = self.env_var.get()
        cfg.broker.api_token = self.token_var.get().strip()
        cfg.broker.account_id = self.account_var.get().strip()
        pairs = [p.strip().upper().replace("/", "_") for p in self.instruments_var.get().split(",") if p.strip()]
        if not pairs or any(len(p.split("_")) != 2 for p in pairs):
            raise ValueError("Pairs must be written like EUR_USD, GBP_USD.")
        cfg.instruments = pairs
        cfg.timeframe = self.timeframe_var.get()
        for (attr, name), (var, like) in self.form.items():
            try:
                setattr(getattr(cfg, attr), name, _parse(var.get(), like))
            except Exception:
                label = HELP.get(name, (name,))[0]
                raise ValueError(f"“{label}” needs a valid value; it is set to {var.get()!r}.") from None
        self._apply_validation_form()
        if hasattr(self, "fee_var"):
            try:
                cfg.portfolio.financing_fee = float(self.fee_var.get()) / 100
            except ValueError:
                raise ValueError("The financing fee must be a number, such as 2.5.") from None
        # Let the real classes validate the combination.
        from .session import TradingSession
        from .strategy import EmaRsiStrategy
        EmaRsiStrategy(cfg.strategy)
        TradingSession(cfg.session)
        self.band.redraw()
        return cfg

    def save_settings(self, quiet=False):
        try:
            self.apply_form()
        except ValueError as exc:
            messagebox.showerror("Check your settings", str(exc))
            return False
        save_config(self.cfg, CONFIG_PATH)
        if self.cfg.broker.api_token or self.cfg.broker.account_id:
            save_env(ENV_PATH, self.cfg.broker.api_token, self.cfg.broker.account_id)
        self.status.set("Settings saved")
        if not quiet:
            messagebox.showinfo("Settings saved", f"Saved to {CONFIG_PATH}")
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
            self.status.set(f"Loaded {Path(path).name}. Save settings to keep it.")
        except Exception as exc:
            messagebox.showerror("File not loaded", str(exc))

    def export_settings_file(self):
        try:
            self.apply_form()
        except ValueError as exc:
            messagebox.showerror("Check your settings", str(exc))
            return
        path = filedialog.asksaveasfilename(defaultextension=".yaml", filetypes=[("YAML", "*.yaml")])
        if path:
            save_config(self.cfg, path)
            self.status.set(f"Exported to {path}, without your credentials")

    def reset_settings(self):
        if not messagebox.askyesno("Reset to defaults", "Put every strategy and risk setting back to its "
                                                        "default? Your OANDA login is kept."):
            return
        token, acct = self.token_var.get(), self.account_var.get()
        self.cfg = Config()
        self.cfg.broker.api_token, self.cfg.broker.account_id = token, acct
        self._refresh_form()
        self.status.set("Defaults restored. Save settings to keep them.")

    def _make_broker(self):
        from .broker.oanda import OandaBroker
        return OandaBroker(self.cfg.broker.api_token, self.cfg.broker.account_id, self.cfg.broker.environment)

    def test_connection(self):
        def task(progress):
            return self._make_broker().get_account()

        def done(acct):
            messagebox.showinfo("Connected", f"Your {self.cfg.broker.environment} account is reachable.\n\n"
                                f"Balance {acct.balance:,.2f} {acct.currency}\nEquity {acct.nav:,.2f}")

        self.run_task("Connecting to OANDA", task, done)

    # ----------------------------------------------------------------- data page
    def _build_data(self, page):
        self.dl_days = tk.StringVar(value="365")
        dl = self._section(page, "Download from OANDA",
                           "Fetches candles for the pairs and timeframe in Settings. "
                           "A year or more gives validation enough trades to judge.", pady=(0, 8))
        ttk.Label(dl, text="Days of history").pack(side="left")
        ttk.Entry(dl, textvariable=self.dl_days, width=7).pack(side="left", padx=(10, 12))
        ttk.Button(dl, text="Download", style="Primary.TButton", command=self.download_data).pack(side="left")

        files = self._section(page, "Files in use",
                              "CSV with columns time, open, high, low, close. One file per pair.")
        actions = ttk.Frame(files)
        actions.pack(fill="x", pady=(0, 8))
        ttk.Button(actions, text="Add CSV…", command=self.add_csv).pack(side="left")
        ttk.Button(actions, text="Remove selected", command=self.remove_csv).pack(side="left", padx=8)
        ttk.Button(actions, text="Rescan data folder", style="Link.TButton", command=self._scan_data_dir
                   ).pack(side="left")
        frame, self.data_tree = _table(files, ("Pair", "File", "Candles", "From", "To"),
                                       {"Pair": 90, "File": 420, "Candles": 90, "From": 110, "To": 110},
                                       height=5, text_cols=2)
        frame.pack(fill="x")
        self.data_empty = ttk.Label(files, style="Muted.TLabel",
                                    text="No price data yet. Download it above or add a CSV.")
        self.data_empty.pack(anchor="w", pady=(8, 0))

        self.synthetic_var = tk.BooleanVar(value=False)
        demo = self._section(page, "Demo data")
        ttk.Checkbutton(demo, text="Use generated random prices instead of the files above",
                        variable=self.synthetic_var).pack(anchor="w")
        ttk.Label(demo, text="Good for trying the app. Results on it say nothing about real profit.",
                  style="Muted.TLabel").pack(anchor="w", padx=(22, 0))

    def _update_data_empty(self):
        if self.data_files:
            self.data_empty.pack_forget()
        else:
            self.data_empty.pack(anchor="w", pady=(8, 0))

    def _add_data_file(self, inst: str, path: str):
        from .data import load_csv
        try:
            df = load_csv(path)
        except Exception as exc:
            messagebox.showerror("CSV not added", f"{path}\n\n{exc}")
            return
        self.data_files[inst] = path
        span = (f"{df.index[0]:%d %b %Y}", f"{df.index[-1]:%d %b %Y}") if len(df) else ("", "")
        self._data_rows[inst] = ((inst, path, f"{len(df):,}", *span), ())
        self._render_data_rows()

    def _render_data_rows(self):
        _rows(self.data_tree, list(self._data_rows.values()), iids=list(self._data_rows))
        self._update_data_empty()

    def _scan_data_dir(self):
        for p in sorted(DATA_DIR.glob("*_*_*.csv")):
            inst = "_".join(p.stem.split("_")[:2])
            if inst not in self.data_files:
                self._add_data_file(inst, str(p))
        self._update_data_empty()

    def add_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("All", "*")])
        if not path:
            return
        from tkinter import simpledialog
        guess = "_".join(Path(path).stem.upper().split("_")[:2])
        inst = simpledialog.askstring("Which pair?", "Which pair is in this file? For example EUR_USD.",
                                      initialvalue=guess, parent=self)
        if inst:
            self._add_data_file(inst.strip().upper().replace("/", "_"), path)

    def remove_csv(self):
        for inst in self.data_tree.selection():
            self.data_files.pop(inst, None)
            self._data_rows.pop(inst, None)
        self._render_data_rows()

    def download_data(self):
        try:
            days = int(self.dl_days.get())
        except ValueError:
            messagebox.showerror("Check the number of days", "Days of history must be a whole number.")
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
            self.status.set(f"Downloaded {len(out)} file(s) to {DATA_DIR}")

        self.run_task("Downloading history", task, done)

    def _data_loader(self):
        """Capture the data choice on the UI thread; returns a loader safe to call from a worker."""
        synthetic, files = self.synthetic_var.get(), dict(self.data_files)

        def load() -> dict:
            from .data import load_csv, synthetic_candles
            if synthetic:
                return {"EUR_USD": synthetic_candles(days=120)}
            if not files:
                raise ValueError("There is no price data yet. On the Price data page, download history, "
                                 "add a CSV, or turn on demo data.")
            return {inst: load_csv(path) for inst, path in files.items()}

        return load

    # ----------------------------------------------------------------- backtest page
    def _build_backtest(self, page):
        actions = ttk.Frame(page)
        actions.pack(fill="x")
        ttk.Button(actions, text="Run backtest", style="Primary.TButton", command=self.run_backtest
                   ).pack(side="left")
        ttk.Button(actions, text="Export trades…", command=self.export_trades).pack(side="left", padx=8)
        ttk.Label(actions, text="A good backtest is a first check. Validate before trusting it.",
                  style="Muted.TLabel").pack(side="left", padx=8)

        self.bt_figs = self._figures(page, [
            ("net_pnl", "Net profit"), ("return_pct", "Return"), ("trades", "Trades"),
            ("win_rate_pct", "Won"), ("profit_factor", "Profit factor"), ("max_drawdown_pct", "Worst drawdown")])
        _rule(page, pady=(10, 0))

        pane = ttk.PanedWindow(page, orient="vertical")
        pane.pack(fill="both", expand=True, pady=(6, 0))
        self.chart = EquityChart(pane, self.fonts, height=250)
        pane.add(self.chart, weight=3)
        holder = ttk.Frame(pane)
        frame, self.trades_tree = _table(
            holder, ("Pair", "Side", "Opened", "Reason", "Units", "Entry", "Exit", "Profit", "R"),
            {"Pair": 80, "Side": 60, "Opened": 140, "Reason": 110, "Units": 90, "Entry": 90, "Exit": 90,
             "Profit": 90, "R": 60}, height=7, text_cols=4)
        frame.pack(fill="both", expand=True)
        pane.add(holder, weight=2)
        self.last_result = None

    def run_backtest(self):
        load = self._data_loader()

        def task(progress):
            from .backtest import Backtester
            return Backtester(self.cfg).run(load())

        self.run_task("Backtesting", task, self._show_backtest)

    def _set_fig(self, figs, key, text, sign=None):
        style = "Figure.TLabel" if sign is None else ("Profit.Figure.TLabel" if sign else "Loss.Figure.TLabel")
        figs[key].configure(text=text, style=style)

    def _show_backtest(self, res):
        self.last_result = res
        s = res.stats
        pnl, ret, pf = s.get("net_pnl", 0), s.get("return_pct", 0), s.get("profit_factor", 0)
        self._set_fig(self.bt_figs, "net_pnl", f"{pnl:+,.0f}", pnl >= 0)
        self._set_fig(self.bt_figs, "return_pct", f"{ret:+.1f}%", ret >= 0)
        self._set_fig(self.bt_figs, "trades", f"{s.get('trades', 0)}")
        self._set_fig(self.bt_figs, "win_rate_pct", f"{s.get('win_rate_pct', 0):.0f}%")
        self._set_fig(self.bt_figs, "profit_factor", "—" if not s.get("trades") else f"{pf:.2f}", pf >= 1)
        self._set_fig(self.bt_figs, "max_drawdown_pct", f"{s.get('max_drawdown_pct', 0):.1f}%")
        self.chart.plot(res.equity, res.initial_balance)
        _rows(self.trades_tree, [(
            (t.instrument, "Buy" if t.direction > 0 else "Sell", f"{t.entry_time:%d %b %H:%M}",
             t.reason.replace("_", " "), f"{t.units:,}", f"{t.entry_price:.5f}", f"{t.exit_price:.5f}",
             f"{t.pnl:+,.2f}", f"{t.r_multiple:+.2f}"), ()) for t in res.trades])
        self.status.set(f"Backtest finished: {s.get('trades', 0)} trades, {ret:+.2f}%")

    def export_trades(self):
        if not self.last_result:
            messagebox.showinfo("Nothing to export yet", "Run a backtest first, then export its trades.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            self.last_result.trades_frame().to_csv(path, index=False)
            self.status.set(f"Trades exported to {path}")

    # ----------------------------------------------------------------- validate page
    def _build_validate(self, page):
        ttk.Label(page, wraplength=760, justify="left", text=(
            "Each test period is traded with the settings that did best on the data before it, "
            "the way live trading works. The bot then reshuffles those unseen trades thousands of times "
            "to show the range of outcomes. Use 6–12 months of data or more.")).pack(anchor="w")

        opts = ttk.Frame(page)
        opts.pack(fill="x", pady=(14, 0))
        self.val_vars = {}
        for name in ("folds", "min_trades", "monte_carlo_runs"):
            ttk.Label(opts, text=HELP[name][0]).pack(side="left")
            var = tk.StringVar()
            ttk.Entry(opts, textvariable=var, width=7).pack(side="left", padx=(8, 20))
            self.val_vars[name] = var
        ttk.Button(opts, text="Run validation", style="Primary.TButton", command=self.run_validation
                   ).pack(side="right")

        ttk.Label(page, text="Settings to try, one per line", style="Strong.TLabel").pack(anchor="w", pady=(14, 4))
        self.grid_text = tk.Text(page, height=3, font=self.fonts.mono, background=T.WASH, foreground=T.INK,
                                 relief="flat", borderwidth=0, padx=10, pady=8, highlightthickness=1,
                                 highlightbackground=T.HAIRLINE, highlightcolor=T.BRASS, insertbackground=T.INK)
        self.grid_text.pack(fill="x")
        self._refresh_validation_form()

        # Verdict: tinted panel with a coloured edge; empty state until run.
        self.verdict_box = tk.Frame(page, background=T.WASH)
        self.verdict_box.pack(fill="x", pady=(16, 12))
        self.verdict_edge = tk.Frame(self.verdict_box, width=4, background=T.HAIRLINE)
        self.verdict_edge.pack(side="left", fill="y")
        inner = tk.Frame(self.verdict_box, background=T.WASH)
        inner.pack(side="left", fill="x", expand=True, padx=16, pady=12)
        self.verdict_head = tk.Label(inner, text="No verdict yet", font=self.fonts.section, background=T.WASH,
                                     foreground=T.INK, anchor="w")
        self.verdict_head.pack(fill="x")
        self.verdict_body = tk.Label(inner, text="Run validation to find out whether the strategy has an edge.",
                                     font=self.fonts.body, background=T.WASH, foreground=T.MUTED, anchor="w",
                                     justify="left", wraplength=760)
        self.verdict_body.pack(fill="x", pady=(2, 0))

        lower = ttk.Frame(page)
        lower.pack(fill="both", expand=True)
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=1, minsize=300)
        lower.rowconfigure(0, weight=1)
        frame, self.fold_tree = _table(
            lower, ("Test period", "Settings chosen", "Tuning R", "Unseen R", "Trades"),
            {"Test period": 160, "Settings chosen": 230, "Tuning R": 70, "Unseen R": 75, "Trades": 55},
            height=6, text_cols=2)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        frame2, self.val_tree = _table(lower, ("Measure", "Value"), {"Measure": 210, "Value": 80}, height=6)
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
                raise ValueError(f"“{HELP[name][0]}” must be a whole number.") from None
        try:
            grid = yaml.safe_load(self.grid_text.get("1.0", "end")) or {}
            assert isinstance(grid, dict) and all(isinstance(v, list) and v for v in grid.values())
        except Exception:
            raise ValueError("Write each setting to try as  name: [value, value],  for example "
                             "stop_atr_mult: [1.0, 1.5].") from None
        valid = {f.name for f in fields(StrategyConfig)}
        bad = set(grid) - valid
        if bad:
            raise ValueError(f"These aren't strategy settings: {', '.join(sorted(bad))}.")
        self.cfg.validation.grid = grid

    def run_validation(self):
        load = self._data_loader()

        def task(progress):
            from .validate import walk_forward
            return walk_forward(self.cfg, load(), progress)

        self.run_task("Validating", task, self._show_validation)

    def _show_validation(self, rep):
        v = rep.verdict
        key = next((k for k in VERDICTS if v.startswith(k)), "INCONCLUSIVE")
        head, accent, tint = VERDICTS[key]
        body = v.split(":", 1)[1].strip() if ":" in v else v
        self.verdict_edge.configure(background=accent)
        for w in (self.verdict_box, self.verdict_head.master, self.verdict_head, self.verdict_body):
            w.configure(background=tint)
        self.verdict_head.configure(text=head, foreground=accent)
        self.verdict_body.configure(text=body[0].upper() + body[1:], foreground=T.INK)

        _rows(self.fold_tree, [(
            (f"{f.test_start:%d %b} – {f.test_end:%d %b %Y}",
             ", ".join(f"{k}={val}" for k, val in f.params.items()),
             f"{f.train_avg_r:+.3f}", f"{f.test_avg_r:+.3f}", f.test_trades), ()) for f in rep.folds])
        names = [
            ("trades", "Unseen trades"), ("avg_r", "Average R, unseen"), ("in_sample_avg_r", "Average R, tuning"),
            ("win_rate_pct", "Won, %"), ("profit_factor", "Profit factor"), ("p_value", "Chance it's luck"),
            ("return_pct_median", "Simulated return, typical %"), ("return_pct_p5", "Simulated return, bad case %"),
            ("prob_loss_pct", "Chance of a loss, %"), ("max_drawdown_pct_p95", "Drawdown, bad case %"),
        ]
        merged = {**rep.summary, **rep.monte_carlo}
        _rows(self.val_tree, [((label, merged[k]), ()) for k, label in names if k in merged])

    # ----------------------------------------------------------------- strategies page
    def _build_strategies(self, page):
        ttk.Label(page, wraplength=780, justify="left", text=(
            "These come from published research on what has made money in currency markets after costs. "
            "They rebalance once a month: the research found no intraday approach that survives a retail "
            "spread. Each is tested on Federal Reserve data from 2001 on, and only a strategy that passes "
            "every check may trade real money.")).pack(anchor="w")

        row = ttk.Frame(page)
        row.pack(fill="x", pady=(14, 0))
        ttk.Label(row, text="Your broker's financing fee, % a year").pack(side="left")
        self.fee_var = tk.StringVar(value=f"{self.cfg.portfolio.financing_fee * 100:g}")
        ttk.Entry(row, textvariable=self.fee_var, width=6).pack(side="left", padx=(10, 12))
        ttk.Label(row, style="Muted.TLabel", wraplength=430, justify="left", text=(
            "Charged on every open position, every day. OANDA's published example is 2.5%. "
            "It decides whether these strategies are worth trading, so check yours.")).pack(side="left")
        ttk.Button(row, text="Test on real data", style="Primary.TButton", command=self.run_research
                   ).pack(side="right")

        frame, self.strat_tree = _table(
            page, ("Strategy", "Verdict", "Sharpe", "Expect live", "Per year", "Worst drawdown", "Last 5 years"),
            {"Strategy": 200, "Verdict": 110, "Sharpe": 70, "Expect live": 90, "Per year": 80,
             "Worst drawdown": 110, "Last 5 years": 100}, height=4, text_cols=2)
        frame.pack(fill="x", pady=(14, 0))
        self.strat_tree.bind("<<TreeviewSelect>>", lambda e: self._show_strategy_detail())

        lower = ttk.Frame(page)
        lower.pack(fill="both", expand=True, pady=(14, 0))
        self.strat_chart = EquityChart(lower, self.fonts, height=220, empty=(
            "Not tested yet", "Test on real data to see how 10,000 would have grown."))
        self.strat_chart.pack(side="left", fill="both", expand=True)
        self.strat_detail = ttk.Frame(lower, width=330)
        self.strat_detail.pack(side="right", fill="y", padx=(20, 0))
        self.strat_detail.pack_propagate(False)
        self.research: dict[str, dict] = {}
        self._load_saved_research()

    def _load_saved_research(self):
        from .evidence import load_verdict
        for key in ("combined", "trend", "carry", "value"):
            rep = load_verdict(EVIDENCE_DIR, key)
            if rep:
                self.research[key] = rep
        self._render_research()

    def _render_research(self):
        from .evidence import STRATEGY_INFO
        rows, iids = [], []
        for key in ("combined", "trend", "carry", "value"):
            name = STRATEGY_INFO[key][0]
            rep = self.research.get(key)
            if rep:
                m = rep["metrics"]
                verdict = "Passed" if rep["approved"] else "Paper only"
                rows.append(((name, verdict, f"{m['sharpe']:+.2f}", f"{rep['expected_live_sharpe']:+.2f}",
                              f"{m['cagr_pct']:+.1f}%", f"{m['max_drawdown_pct']:.0f}%",
                              f"{rep['sharpe_last_5y']:+.2f}"), ()))
            else:
                rows.append(((name, "Not tested", "—", "—", "—", "—", "—"), ()))
            iids.append(key)
        _rows(self.strat_tree, rows, iids=iids)
        if self.research and not self.strat_tree.selection():
            self.strat_tree.selection_set(next(k for k in iids if k in self.research))
        self._show_strategy_detail()
        if hasattr(self, "strategy_var"):
            self._strategy_hint()

    def _show_strategy_detail(self):
        from .evidence import STRATEGY_INFO
        for w in self.strat_detail.winfo_children():
            w.destroy()
        sel = self.strat_tree.selection()
        key = sel[0] if sel else "combined"
        rep = self.research.get(key)
        name, about = STRATEGY_INFO[key]
        ttk.Label(self.strat_detail, text=name, style="Section.TLabel").pack(anchor="w")
        ttk.Label(self.strat_detail, text=about, style="Muted.TLabel", wraplength=320, justify="left"
                  ).pack(anchor="w", pady=(2, 10))
        if not rep:
            self.strat_chart.plot(None)
            ttk.Label(self.strat_detail, text="Not tested yet. Select Test on real data.", wraplength=320
                      ).pack(anchor="w")
            return
        eq = pd.Series(rep["equity_monthly"])
        eq.index = pd.to_datetime(eq.index)
        self.strat_chart.plot(eq * 10_000, 10_000)
        color = T.PROFIT if rep["approved"] else T.CAUTION
        verdict = "Passed: may trade real money" if rep["approved"] else "Paper only: dry runs only"
        tk.Label(self.strat_detail, text=verdict, font=self.fonts.body_strong, foreground=color,
                 background=T.PAPER, anchor="w").pack(anchor="w")
        for check, ok in rep["checks"].items():
            line = tk.Frame(self.strat_detail, background=T.PAPER)
            line.pack(anchor="w", fill="x", pady=1)
            tk.Label(line, text="Pass" if ok else "Fail", width=4, anchor="w", font=self.fonts.small,
                     foreground=T.PROFIT if ok else T.LOSS, background=T.PAPER).pack(side="left")
            tk.Label(line, text=check, font=self.fonts.small, foreground=T.INK, background=T.PAPER,
                     anchor="w", justify="left", wraplength=280).pack(side="left")
        fees = ", ".join(f"{float(k):.1%}: {v:+.2f}" for k, v in rep["sharpe_by_financing_fee"].items())
        ttk.Label(self.strat_detail, style="Muted.TLabel", wraplength=320, justify="left", text=(
            f"Tested {rep['tested_at'][:10]} with a {rep['financing_fee']:.1%} fee. "
            f"Sharpe at other fees: {fees}. Growth of 10,000 shown; expect live results about half "
            f"as good.")).pack(anchor="w", pady=(10, 0))

    def run_research(self):
        def task(progress):
            from dataclasses import replace

            from .evidence import evaluate
            from .sources import research_dataset
            progress("Downloading 25 years of data from the Federal Reserve…", 0.02)
            data = research_dataset(APP_DIR / "fred")
            out = {}
            for i, key in enumerate(("combined", "trend", "carry", "value")):
                progress(f"Testing {key} ({i + 1} of 4)…", 0.1 + 0.22 * i)
                out[key] = evaluate(key, data, replace(self.cfg.portfolio, strategy=key),
                                    evidence_dir=EVIDENCE_DIR)
            return out

        def done(out):
            self.research.update(out)
            self.save_settings(quiet=True)   # the live engine checks these exact settings
            self._render_research()
            passed = [k for k, r in out.items() if r["approved"]]
            self.status.set(f"Tested 4 strategies: {len(passed)} passed" + (f" ({', '.join(passed)})"
                                                                              if passed else ""))

        self.run_task("Testing strategies on real data", task, done)

    # ----------------------------------------------------------------- trade page
    def _build_trade(self, page):
        pick = ttk.Frame(page)
        pick.pack(fill="x", pady=(0, 12))
        ttk.Label(pick, text="Strategy").pack(side="left")
        self.strategy_var = tk.StringVar(value=next(iter(STRATEGY_CHOICES)))
        ttk.Combobox(pick, textvariable=self.strategy_var, values=list(STRATEGY_CHOICES), state="readonly",
                     width=30).pack(side="left", padx=(10, 12))
        self.strategy_hint = ttk.Label(pick, style="Muted.TLabel")
        self.strategy_hint.pack(side="left")
        self.strategy_var.trace_add("write", lambda *_: self._strategy_hint())
        self._strategy_hint()

        top = ttk.Frame(page)
        top.pack(fill="x")
        self.mode_var = tk.StringVar(value="dry")
        seg = ttk.Frame(top, style="Wash.TFrame", padding=3)
        seg.pack(side="left")
        for val, text in [("dry", "Dry run"), ("real", "Send real orders")]:
            ttk.Radiobutton(seg, text=text, value=val, variable=self.mode_var, style="Segment.TRadiobutton"
                            ).pack(side="left")
        self.mode_hint = ttk.Label(top, style="Muted.TLabel")
        self.mode_hint.pack(side="left", padx=14)
        self.mode_var.trace_add("write", lambda *_: self._mode_hint())
        self._mode_hint()

        ttk.Button(top, text="Close all bot trades", style="Danger.TButton", command=self.flatten_now
                   ).pack(side="right")
        self.stop_btn = ttk.Button(top, text="Stop bot", command=self.stop_engine, state="disabled")
        self.stop_btn.pack(side="right", padx=8)
        self.start_btn = ttk.Button(top, text="Start bot", style="Primary.TButton", command=self.start_engine)
        self.start_btn.pack(side="right")

        self.acct_figs = self._figures(page, [("balance", "Balance"), ("nav", "Equity"),
                                              ("today", "Today"), ("trades", "Bot trades open")])
        _rule(page, pady=(10, 12))

        ttk.Label(page, text="Open trades", style="Strong.TLabel").pack(anchor="w", pady=(0, 4))
        frame, self.open_tree = _table(page, ("Pair", "Trade", "Units", "Entry", "Stop", "Unrealized"),
                                       {"Pair": 90, "Trade": 80, "Units": 90, "Entry": 90, "Stop": 90,
                                        "Unrealized": 110}, height=4, text_cols=2)
        frame.pack(fill="x")

        ttk.Label(page, text="Activity", style="Strong.TLabel").pack(anchor="w", pady=(16, 4))
        logbox = tk.Frame(page, background=T.PETROL)
        logbox.pack(fill="both", expand=True)
        self.log_text = tk.Text(logbox, height=10, font=self.fonts.mono, state="disabled", wrap="none",
                                background=T.PETROL, foreground=T.PETROL_TEXT, relief="flat", borderwidth=0,
                                padx=12, pady=10, insertbackground=T.PAPER, highlightthickness=0,
                                selectbackground=T.PETROL_2)
        sb = ttk.Scrollbar(logbox, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.log_text.tag_configure("time", foreground=T.PETROL_MUTED)
        self.log_text.tag_configure("WARNING", foreground="#E9C46A")
        self.log_text.tag_configure("ERROR", foreground="#F2A39C")
        self._append_log("Nothing yet. Start the bot to see what it does.", logging.INFO, placeholder=True)

    def _strategy_key(self) -> str:
        return STRATEGY_CHOICES[self.strategy_var.get()]

    def _strategy_hint(self):
        key = self._strategy_key()
        if key == "intraday":
            text = "Checks every few seconds during trading hours. The research found no evidence it beats costs."
        else:
            rep = self.research.get(key)
            text = ("Rebalances on the first trading day of each month. " +
                    ("Passed testing." if rep and rep["approved"] else
                     "Paper only: it hasn't passed testing." if rep else "Not tested yet: see Strategies."))
        self.strategy_hint.configure(text=text)

    def _mode_hint(self):
        self.mode_hint.configure(text="Logs what it would trade. No orders are sent."
                                 if self.mode_var.get() == "dry" else
                                 f"Places orders on your {self.cfg.broker.environment} account.")

    def _append_log(self, line: str, level: int, placeholder: bool = False):
        self.log_text.configure(state="normal")
        if getattr(self, "_log_placeholder", False):
            self.log_text.delete("1.0", "end")
            self._log_placeholder = False
        tag = "ERROR" if level >= logging.ERROR else "WARNING" if level >= logging.WARNING else ""
        if placeholder:
            self.log_text.insert("end", line + "\n", "time")
            self._log_placeholder = True
        else:
            stamp, _, msg = line.partition("  ")
            self.log_text.insert("end", stamp + "  ", "time")
            self.log_text.insert("end", msg + "\n", tag)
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
                "Trade with real money?",
                "The bot will place real orders on your live account.\n\n"
                "Losses can be larger than expected because of gaps and slippage. Only continue if this "
                "strategy passed validation and several weeks on a practice account.\n\n"
                "Start live trading?", icon="warning")
            if not ok:
                return
        key = self._strategy_key()
        try:
            if key == "intraday":
                from .engine import TradingEngine
                self.engine = TradingEngine(self.cfg, self._make_broker(), dry_run=dry)
            else:
                from dataclasses import replace

                from .evidence import may_trade_real_money
                from .portfolio_engine import PortfolioEngine
                fcfg = replace(self.cfg.portfolio, strategy=key)
                if not dry:
                    ok, reason = may_trade_real_money(EVIDENCE_DIR, key, fcfg)
                    if not ok:
                        messagebox.showwarning(
                            "Real orders not allowed",
                            f"This strategy can't send real orders because {reason}.\n\n"
                            "Run it as a dry run, or test it on the Strategies page.")
                        return
                self.engine = PortfolioEngine(self._make_broker(), key, fcfg, APP_DIR / "state", EVIDENCE_DIR,
                                              APP_DIR / "fred", dry_run=dry,
                                              poll_seconds=max(60, self.cfg.engine.poll_seconds))
        except Exception as exc:
            messagebox.showerror("Bot not started", str(exc))
            return
        self.engine_stop.clear()
        self.engine_thread = threading.Thread(target=self._engine_main, daemon=True)
        self.engine_thread.start()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._set_bot_state("Running, dry run" if dry else "Running", T.BRASS if dry else T.PROFIT)
        threading.Thread(target=self._account_poller, daemon=True).start()

    def _engine_main(self):
        try:
            self.engine.run_forever(self.engine_stop)
        except Exception:
            log.exception("The bot stopped because of an error")
        finally:
            self.events.put(("engine_stopped",))

    def _account_poller(self):
        broker = None
        while not self.engine_stop.is_set():
            try:
                broker = broker or self._make_broker()
                acct = broker.get_account()
                trades = [t for t in broker.get_open_trades() if t.tag in BOT_TAGS]
                self.events.put(("account", acct, trades))
            except Exception as exc:
                log.warning("Couldn't refresh the account: %s", exc)
            self.engine_stop.wait(10)

    def _show_account(self, acct, trades):
        self._set_fig(self.acct_figs, "balance", f"{acct.balance:,.2f}")
        self._set_fig(self.acct_figs, "nav", f"{acct.nav:,.2f}")
        risk = getattr(self.engine, "risk", None)
        start = risk.day_start_equity if risk else 0
        if start:
            self._set_fig(self.acct_figs, "today", f"{acct.nav - start:+,.2f}", acct.nav >= start)
        self._set_fig(self.acct_figs, "trades", str(len(trades)))
        _rows(self.open_tree, [(
            (t.instrument, t.id, f"{t.units:+,}", f"{t.price:.5f}",
             f"{t.stop_loss:.5f}" if t.stop_loss else "—", f"{t.unrealized_pl:+,.2f}"), ())
            for t in trades])

    def stop_engine(self):
        self.engine_stop.set()
        self._set_bot_state("Stopping", T.PETROL_MUTED)
        self.stop_btn.configure(state="disabled")

    def _engine_stopped(self):
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._set_bot_state("Stopped", T.PETROL_MUTED)
        log.info("Bot stopped. Open trades keep their stop loss and take profit at OANDA.")

    def flatten_now(self):
        if not messagebox.askyesno("Close all bot trades",
                                   "Close every trade this bot opened, at market price, now? "
                                   "Trades you opened yourself are not touched."):
            return

        def task(progress):
            broker = self._make_broker()
            for t in broker.get_open_trades():
                if t.tag in BOT_TAGS:
                    log.info("Closing %s trade %s (%+d units): closed from the app", t.instrument, t.id, t.units)
                    broker.close_trade(t.id)

        self.run_task("Closing bot trades", task, lambda _: self.status.set("Bot trades closed"))

    def _on_close(self):
        if self.engine_thread and self.engine_thread.is_alive():
            if not messagebox.askyesno("Quit Money-bot", "The bot is running. Stop it and quit?\n\n"
                                                         "Open trades keep their stops at OANDA."):
                return
            self.engine_stop.set()
        self.destroy()


def main():
    app = MoneyBotApp()
    app.mainloop()


if __name__ == "__main__":
    main()
