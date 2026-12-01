#!/usr/bin/env python3
"""Paper-trading engine: no real orders, ever.

One simulator drives both the historical backtest and the live paper run,
so the backtest can't use rules the live run doesn't.

  python3 engine.py backtest   # multi-start-date backtest -> reports/backtest.md
  python3 engine.py paper      # replay from paper_start to latest close -> reports/paper-status.md

Price data: Coinbase Exchange public daily candles (no API key, read-only).
"""
import csv
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
CFG = json.loads((ROOT / "config.json").read_text())
API = "https://api.exchange.coinbase.com/products/{pid}/candles?granularity=86400&start={s}&end={e}"
PRODUCTS = ["BTC-USD", "ETH-USD"]


# ---------------------------------------------------------------- data
def fetch_closes(pid, first=date(2016, 1, 1)):
    """Daily closes {date: float}, cached in data/<pid>.csv (cache is gitignored)."""
    DATA.mkdir(exist_ok=True)
    path = DATA / f"{pid}.csv"
    closes = {}
    if path.exists():
        with path.open() as f:
            for d, c in csv.reader(f):
                closes[date.fromisoformat(d)] = float(c)
    today = datetime.now(timezone.utc).date()
    start = max(closes) - timedelta(days=3) if closes else first
    while start < today:
        end = min(start + timedelta(days=299), today)
        url = API.format(pid=pid, s=start.isoformat(), e=end.isoformat())
        req = urllib.request.Request(url, headers={"User-Agent": "paper-trader/1.0"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    rows = json.load(r)
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
        for t, _lo, _hi, _op, close, _vol in rows:
            d = datetime.fromtimestamp(t, timezone.utc).date()
            if d < today:  # skip today's unfinished candle
                closes[d] = float(close)
        start = end
        time.sleep(0.35)  # stay well under public rate limits
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        for d in sorted(closes):
            w.writerow([d.isoformat(), closes[d]])
    return closes


# ---------------------------------------------------------------- simulator
class Book:
    def __init__(self, name, cash):
        self.name, self.cash, self.qty = name, float(cash), {p: 0.0 for p in PRODUCTS}
        self.trades, self.costs, self.contributed = [], 0.0, float(cash)
        fees = CFG["fees"]
        self.fee, self.slip = fees["taker_rate"], fees["slippage_rate"]

    def buy(self, d, pid, usd, px):
        usd = min(usd, self.cash)
        if usd < 1:
            return
        fill = px * (1 + self.slip)
        q = usd * (1 - self.fee) / fill
        self.cash -= usd
        self.qty[pid] += q
        self.costs += usd - q * px
        self.trades.append((d, "BUY", pid, usd, px, q))

    def sell(self, d, pid, q, px):
        q = min(q, self.qty[pid])
        if q * px < 1:
            return
        usd = q * px * (1 - self.slip) * (1 - self.fee)
        self.qty[pid] -= q
        self.cash += usd
        self.costs += q * px - usd
        self.trades.append((d, "SELL", pid, usd, px, q))

    def value(self, px):
        return self.cash + sum(self.qty[p] * px[p] for p in PRODUCTS if self.qty[p])


def sma(closes, d, n):
    vals, k = [], d
    while len(vals) < n:
        if k not in closes:
            return None
        vals.append(closes[k])
        k -= timedelta(days=1)
    return sum(vals) / n


def simulate(prices, start, end):
    """Run every strategy from `start` through `end` (inclusive). Returns {name: result}."""
    s = CFG["strategies"]
    cash0 = CFG["starting_cash_usd"]
    books = {n: Book(n, cash0) for n in s}
    hold_done = False
    trend_in = False
    curve = {n: [] for n in s}
    d = start
    while d <= end:
        prev = d - timedelta(days=1)
        if not all(prev in prices[p] for p in PRODUCTS):
            d += timedelta(days=1)
            continue
        px = {p: prices[p][prev] for p in PRODUCTS}  # decide & fill on prior close
        if d.weekday() == 0:  # Monday
            # HOLD_BTC
            if not hold_done:
                b = books["HOLD_BTC"]
                b.buy(d, "BTC-USD", b.cash, px["BTC-USD"])
                hold_done = True
            # DCA_REBAL
            cfg, b = s["DCA_REBAL"], books["DCA_REBAL"]
            if b.cash >= 1:
                amt = min(cfg["weekly_usd"], b.cash)
                for p, w in cfg["targets"].items():
                    b.buy(d, p, amt * w, px[p])
            elif d.month in (1, 4, 7, 10) and d.day <= 7:
                tot = b.value(px)
                drift = {p: b.qty[p] * px[p] / tot - w for p, w in cfg["targets"].items()}
                if max(abs(x) for x in drift.values()) > cfg["drift_band"]:
                    for p, x in drift.items():
                        if x > 0:
                            b.sell(d, p, x * tot / px[p], px[p])
                    for p, x in drift.items():
                        if x < 0:
                            b.buy(d, p, min(-x * tot, b.cash), px[p])
            # TREND_200
            b = books["TREND_200"]
            avg = sma(prices["BTC-USD"], prev, s["TREND_200"]["sma_days"])
            if avg is not None:
                above = px["BTC-USD"] > avg
                if above and not trend_in:
                    b.buy(d, "BTC-USD", b.cash, px["BTC-USD"])
                    trend_in = True
                elif not above and trend_in:
                    b.sell(d, "BTC-USD", b.qty["BTC-USD"], px["BTC-USD"])
                    trend_in = False
        for n, b in books.items():
            curve[n].append((prev, b.value(px)))
        d += timedelta(days=1)
    out = {}
    for n, b in books.items():
        vals = [v for _, v in curve[n]]
        peak, mdd = 0.0, 0.0
        for v in vals:
            peak = max(peak, v)
            mdd = min(mdd, v / peak - 1) if peak else mdd
        final = vals[-1] if vals else b.contributed
        out[n] = {
            "final": final,
            "ret": final / b.contributed - 1,
            "mdd": mdd,
            "trades": len(b.trades),
            "costs": b.costs,
            "book": b,
            "asof": curve[n][-1][0] if curve[n] else None,
        }
    return out


# ---------------------------------------------------------------- reports
def pct(x):
    return f"{x * 100:+.1f}%"


def backtest(prices):
    last = min(max(prices[p]) for p in PRODUCTS)
    starts = [date(y, 1, 1) for y in range(2018, last.year + 1)]
    names = list(CFG["strategies"])
    lines = [
        "# Backtest",
        "",
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Data through {last}. "
        f"Starting cash ${CFG['starting_cash_usd']:,}. Costs per trade: "
        f"{CFG['fees']['taker_rate']*100:.1f}% fee + {CFG['fees']['slippage_rate']*100:.1f}% slippage.",
        "",
        "Each row starts the strategies on Jan 1 of that year and holds to the latest data. "
        "Multiple start dates, because a single start date is how backtests lie.",
        "",
    ]
    wins = {n: 0 for n in names}
    for metric, label in (("ret", "Total return"), ("mdd", "Worst drop from peak (max drawdown)")):
        lines += [f"## {label}", "", "| Start | " + " | ".join(names) + " |",
                  "|---|" + "---|" * len(names)]
        for st in starts:
            r = simulate(prices, st, last)
            if metric == "ret":
                best = max(names, key=lambda n: r[n]["ret"])
                wins[best] += 1
            lines.append(f"| {st.year} | " + " | ".join(pct(r[n][metric]) for n in names) + " |")
        lines.append("")
    lines += ["## Trades and costs (start 2018)", "", "| Strategy | Trades | Fees + slippage paid |", "|---|---|---|"]
    r = simulate(prices, starts[0], last)
    for n in names:
        lines.append(f"| {n} | {r[n]['trades']} | ${r[n]['costs']:,.0f} |")
    lines += ["", "## Best total return, by start year", "",
              ", ".join(f"{n}: {wins[n]}" for n in names), ""]
    (REPORTS / "backtest.md").write_text("\n".join(lines))
    return "\n".join(lines)


def paper(prices):
    start = date.fromisoformat(CFG["paper_start"])
    last = min(max(prices[p]) for p in PRODUCTS)
    names = list(CFG["strategies"])
    lines = ["# Paper trading status", "",
             f"Paper start: {start}. Prices through the {last} daily close (UTC). "
             f"Virtual ${CFG['starting_cash_usd']:,} per strategy. **No real orders are placed.**", ""]
    if last < start:
        lines += ["No decision day yet: the first Monday after the start date hasn't closed.", ""]
        (REPORTS / "paper-status.md").write_text("\n".join(lines))
        return "\n".join(lines)
    r = simulate(prices, start, last + timedelta(days=1))
    px = {p: prices[p][last] for p in PRODUCTS}
    lines += ["| Strategy | Value | Return | Max drawdown | Trades | Costs paid | Holding |",
              "|---|---|---|---|---|---|---|"]
    for n in names:
        b = r[n]["book"]
        hold = ", ".join(f"{b.qty[p]:.6f} {p.split('-')[0]}" for p in PRODUCTS if b.qty[p] > 0)
        hold = (hold + ", " if hold else "") + f"${b.cash:,.2f} cash"
        lines.append(f"| {n} | ${r[n]['final']:,.2f} | {pct(r[n]['ret'])} | {pct(r[n]['mdd'])} | "
                     f"{r[n]['trades']} | ${r[n]['costs']:,.2f} | {hold} |")
    avg = sma(prices["BTC-USD"], last, CFG["strategies"]["TREND_200"]["sma_days"])
    lines += ["", f"BTC close ${px['BTC-USD']:,.0f} vs 200-day average ${avg:,.0f}: TREND_200 signal is "
              f"**{'IN (hold BTC)' if px['BTC-USD'] > avg else 'OUT (hold cash)'}**.", "",
              "## Trade log", "", "| Date | Strategy | Side | Asset | USD | Price |", "|---|---|---|---|---|---|"]
    allt = sorted((t[0], n, *t[1:]) for n in names for t in r[n]["book"].trades)
    for d, n, side, p, usd, price, _q in allt:
        lines.append(f"| {d} | {n} | {side} | {p.split('-')[0]} | ${usd:,.2f} | ${price:,.2f} |")
    lines.append("")
    (REPORTS / "paper-status.md").write_text("\n".join(lines))
    return "\n".join(lines)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "paper"
    REPORTS.mkdir(exist_ok=True)
    prices = {p: fetch_closes(p) for p in PRODUCTS}
    print({"backtest": backtest, "paper": paper}[mode](prices))
