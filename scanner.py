"""
US stock market scanner (decision-support only).

What it does, in plain terms:
  universe  - downloads the official Nasdaq Trader symbol lists and keeps ordinary shares
  prep      - (each morning) downloads ~3 months of daily prices, keeps liquid stocks,
              stores 20-day averages, highs, lows and the closes needed for RSI
  marketcap - (Saturdays) looks up market cap for every liquid stock on Finnhub and caches it
  scan      - (every 30 min) gets today's intraday prices, applies filters and signals,
              ranks, confirms the top 15 with Finnhub (Twelve Data fallback), and sends the
              results privately to Google Drive (latest.json, latest.md and a dated copy)

It never contacts a broker and never places orders. Results are never written to the
(public) repository or printed in the (public) run log: they only go to Drive.

Run:  python scanner.py prep | marketcap | scan
Secrets (GitHub Secrets, never in files): FINNHUB_API_KEY, TWELVEDATA_API_KEY (optional),
DRIVE_WEBAPP_URL and DRIVE_TOKEN (from the Google Apps Script "drive_bridge").
"""

import io
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

# ---------------------------------------------------------------- settings (tune here)
SETTINGS = {
    "min_price": 15.0,             # USD, checked live every scan
    "min_market_cap_musd": 100.0,  # USD millions, from weekly cache
    "min_avg_volume": 500_000,     # shares, 20-day average
    "rvol_spike": 2.0,             # relative volume for a "volume spike"
    "rvol_breakout": 1.5,          # relative volume needed to confirm a breakout/breakdown
    "gap_pct": 3.0,                # % open vs previous close
    "lookback_days": 20,           # for average volume, highs and lows
    "rsi_high": 70, "rsi_low": 30,
    "top_n": 15,                   # candidates sent to confirmation
    "max_price_diff_pct": 0.5,     # yfinance vs Finnhub disagreement that blocks a proposal
    "earnings_window_days": 2,     # calendar check ahead (trading days approximated as +4 calendar days)
    "batch_size": 200,             # tickers per yfinance request
    "max_failed_batch_share": 0.2, # above this the run is "degraded"
}

NY = ZoneInfo("America/New_York")
DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
FINNHUB_KEY = os.environ.get("FINNHUB_API_KEY", "")
TWELVE_KEY = os.environ.get("TWELVEDATA_API_KEY", "")
DRIVE_URL = os.environ.get("DRIVE_WEBAPP_URL", "")
DRIVE_TOKEN = os.environ.get("DRIVE_TOKEN", "")
# Keys travel in request headers, not in URLs, so an error message can never print them.
FINNHUB_HEADERS = {"X-Finnhub-Token": FINNHUB_KEY}
TWELVE_HEADERS = {"Authorization": f"apikey {TWELVE_KEY}"}
# ---------------------------------------------------------------- private Google Drive link
def drive_call(payload):
    """Talk to the Apps Script web app that lives in Mainak's Google account."""
    if not DRIVE_URL or not DRIVE_TOKEN:
        raise RuntimeError("DRIVE_WEBAPP_URL or DRIVE_TOKEN secret is missing")
    r = requests.post(DRIVE_URL, json={"token": DRIVE_TOKEN, **payload}, timeout=60)
    r.raise_for_status()
    reply = r.json()
    if not reply.get("ok"):
        raise RuntimeError(f"Drive bridge refused the request: {reply.get('error')}")
    return reply


def manual_tickers():
    """Tickers Mainak pasted from PXO, kept privately in Drive as manual_watchlist.txt."""
    reply = retry(lambda: drive_call({"action": "read", "name": "manual_watchlist.txt"}))
    if reply is None:
        log("manual watchlist unavailable; continuing without it")
        return set()
    text = reply.get("content") or ""
    return {l.strip().upper().replace(".", "-") for l in text.splitlines()
            if l.strip() and not l.startswith("#")}


EXCLUDE_WORDS = ("warrant", "unit", " right", "preferred", "depositary share", "notes due", "% notes")


def log(msg):
    print(f"[{datetime.now(NY):%H:%M:%S} ET] {msg}", flush=True)


def retry(fn, attempts=3, waits=(5, 15, 45)):
    """Call fn(); on error wait and try again. Returns None if every attempt fails."""
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - any failure is retried, then reported
            log(f"attempt {i + 1} failed: {e}")
            if i < attempts - 1:
                time.sleep(waits[i])
    return None


# ---------------------------------------------------------------- universe
def load_universe():
    base = "https://www.nasdaqtrader.com/dynamic/SymDir/"
    frames = []
    for name, sym_col in (("nasdaqlisted.txt", "Symbol"), ("otherlisted.txt", "ACT Symbol")):
        text = retry(lambda: requests.get(base + name, timeout=30).text)
        if text is None:
            raise RuntimeError(f"could not download {name}")
        # dtype=str + keep_default_na=False: tickers such as "NA" or "NAN" must stay text, not "missing"
        df = pd.read_csv(io.StringIO(text), sep="|", dtype=str, keep_default_na=False)
        df = df[~df[sym_col].astype(str).str.startswith("File Creation Time")]
        df = df[df["Test Issue"] == "N"]
        df = df[df["ETF"] == "N"]
        if "Financial Status" in df.columns:
            df = df[df["Financial Status"].isin(["N", ""])]
        names = df["Security Name"].astype(str).str.lower()
        df = df[~names.apply(lambda n: any(w in n for w in EXCLUDE_WORDS))]
        frames.append(pd.DataFrame({"symbol": df[sym_col].astype(str), "name": df["Security Name"]}))
    uni = pd.concat(frames).drop_duplicates("symbol")
    uni = uni[(uni["symbol"].str.len() > 0) & ~uni["symbol"].str.contains(r"\$", regex=True)]
    uni["yf"] = uni["symbol"].str.replace(".", "-", regex=False)  # BRK.B -> BRK-B for Yahoo
    log(f"universe: {len(uni)} ordinary shares")
    return uni


# ---------------------------------------------------------------- downloads
def download_batches(tickers, **kwargs):
    """Download prices in batches. Returns (dict ticker -> DataFrame, share of failed batches)."""
    out, failed, batches = {}, 0, 0
    size = SETTINGS["batch_size"]
    for i in range(0, len(tickers), size):
        chunk = tickers[i:i + size]
        batches += 1
        df = retry(lambda: yf.download(chunk, group_by="ticker", progress=False,
                                       threads=True, auto_adjust=False, **kwargs))
        if df is None or df.empty:
            failed += 1
            continue
        for t in chunk:
            try:
                sub = df[t].dropna(how="all") if len(chunk) > 1 else df.dropna(how="all")
                if not sub.empty:
                    out[t] = sub
            except KeyError:
                pass
        time.sleep(1)  # be polite to Yahoo
    return out, (failed / batches if batches else 1.0)


def rsi(closes, period=14):
    delta = closes.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, 1e-9)
    return 100 - 100 / (1 + rs)


# ---------------------------------------------------------------- jobs
def job_prep():
    uni = load_universe()
    tickers = sorted(set(uni["yf"]) | manual_tickers())  # PXO tickers always included
    bars, fail_share = download_batches(tickers, period="3mo", interval="1d")
    if fail_share > SETTINGS["max_failed_batch_share"]:
        raise RuntimeError(f"prep degraded: {fail_share:.0%} of batches failed")
    n = SETTINGS["lookback_days"]
    rows = {}
    today = datetime.now(NY).date()
    for t, df in bars.items():
        df = df.dropna(subset=["Close", "Volume"])
        # Keep completed past sessions only, so "previous close", 20-day highs/lows and average
        # volume never include today's bar, even if prep is run by hand after the market opens.
        df = df[[d.date() < today for d in df.index]]
        if len(df) < n + 15:
            continue
        last = df.iloc[-n:]
        adv = float(last["Volume"].mean())
        if adv < SETTINGS["min_avg_volume"] or float(df["Close"].iloc[-1]) < SETTINGS["min_price"] * 0.8:
            continue
        rows[t] = {
            "adv20": adv,
            "high20": float(last["High"].max()),
            "low20": float(last["Low"].min()),
            "prev_close": float(df["Close"].iloc[-1]),
            "closes": [round(float(c), 4) for c in df["Close"].iloc[-60:]],
        }
    payload = {"date": datetime.now(NY).strftime("%Y-%m-%d"), "stocks": rows}
    (DATA / "daily_cache.json").write_text(json.dumps(payload))
    log(f"prep: {len(rows)} liquid stocks cached")


def job_marketcap():
    cache = json.loads((DATA / "daily_cache.json").read_text())["stocks"]
    caps = {}
    for i, t in enumerate(cache):
        sym = t.replace("-", ".")
        r = retry(lambda: requests.get("https://finnhub.io/api/v1/stock/profile2", headers=FINNHUB_HEADERS,
                                       params={"symbol": sym}, timeout=15))
        if r is not None and r.status_code == 200:
            cap = r.json().get("marketCapitalization")
            if cap:
                caps[t] = float(cap)  # USD millions
        time.sleep(1.1)  # stays under 60 calls per minute
        if i % 200 == 0:
            log(f"marketcap: {i}/{len(cache)}")
    (DATA / "marketcap.json").write_text(json.dumps(
        {"date": datetime.now(NY).strftime("%Y-%m-%d"), "caps_musd": caps}))
    log(f"marketcap: {len(caps)} values cached")


def finnhub_quote(sym):
    r = requests.get("https://finnhub.io/api/v1/quote", headers=FINNHUB_HEADERS, params={"symbol": sym}, timeout=10)
    r.raise_for_status()
    q = r.json()
    if not q.get("c"):
        raise ValueError("empty quote")
    return float(q["c"]), datetime.fromtimestamp(q["t"], NY).strftime("%H:%M:%S"), "finnhub"


def twelve_quote(sym):
    r = requests.get("https://api.twelvedata.com/price", headers=TWELVE_HEADERS, params={"symbol": sym}, timeout=10)
    r.raise_for_status()
    return float(r.json()["price"]), datetime.now(NY).strftime("%H:%M:%S"), "twelvedata"


def earnings_set():
    today = datetime.now(NY).date()
    r = retry(lambda: requests.get("https://finnhub.io/api/v1/calendar/earnings", timeout=15,
                                   headers=FINNHUB_HEADERS, params={
        "from": today.isoformat(), "to": (today + timedelta(days=4)).isoformat()}))
    if r is None or r.status_code != 200:
        return None
    return {e["symbol"]: e["date"] for e in r.json().get("earningsCalendar", [])}


def write_output(result):
    """Send results privately to Google Drive. Nothing is written to the public repository."""
    now = datetime.now(NY)
    text = json.dumps(result, indent=2)
    lines = [f"# Scan {result['run_time']} ET, status: {result['status']}", "",
             "| # | Ticker | Price | RVOL | Gap % | Signals | Hint | Earnings | Confirmed |",
             "|---|---|---|---|---|---|---|---|---|"]
    for i, c in enumerate(result["candidates"], 1):
        lines.append(f"| {i} | {c['ticker']} | {c['price']} | {c['rvol']} | {c['gap_pct']} | "
                     f"{', '.join(c['signals'])} | {c['direction_hint']} | {c['earnings_date'] or '-'} | "
                     f"{'no' if c['price_mismatch'] or not c['confirmed'] else 'yes'} |")
    files = [{"name": "latest.json", "content": text},
             {"name": "latest.md", "content": "\n".join(lines) + "\n"},
             {"name": f"{now:%Y-%m-%d_%H%M}.json", "content": text, "subfolder": "history"}]
    if retry(lambda: drive_call({"action": "save", "files": files})) is None:
        raise SystemExit("could not save results to Google Drive")  # failed run = GitHub email alert
    log(f"results saved to Drive, status {result['status']}")


def job_scan():
    now = datetime.now(NY)
    result = {"run_time": now.strftime("%Y-%m-%d %H:%M"), "status": "ok", "settings": SETTINGS, "candidates": []}
    try:
        cache = json.loads((DATA / "daily_cache.json").read_text())
        caps = json.loads((DATA / "marketcap.json").read_text())["caps_musd"]
    except FileNotFoundError as e:
        result["status"] = f"missing_cache: {e.filename}"
        write_output(result)
        return
    if cache["date"] != now.strftime("%Y-%m-%d"):
        result["status"] = "stale_daily_cache"
        write_output(result)
        return

    stocks = {t: s for t, s in cache["stocks"].items() if caps.get(t, 0) >= SETTINGS["min_market_cap_musd"]}
    bars, fail_share = download_batches(list(stocks), period="1d", interval="5m")
    if fail_share > SETTINGS["max_failed_batch_share"]:
        result["status"] = "degraded"
        write_output(result)
        return
    today = now.date()
    bars = {t: b for t, b in bars.items() if b.index[-1].tz_convert(NY).date() == today}
    if not bars:
        result["status"] = "market_closed"
        write_output(result)
        return

    open_time = now.replace(hour=9, minute=30, second=0, microsecond=0)
    day_fraction = min(max((now - open_time).total_seconds() / 23400, 0.05), 1.0)  # 23,400 s = 6.5 h
    manual = manual_tickers()
    rows = []
    for t, b in bars.items():
        s = stocks[t]
        price = float(b["Close"].dropna().iloc[-1])
        if price < SETTINGS["min_price"]:
            continue
        rvol = float(b["Volume"].sum()) / (s["adv20"] * day_fraction)
        gap = (float(b["Open"].iloc[0]) / s["prev_close"] - 1) * 100
        r = float(rsi(pd.Series(s["closes"] + [price])).iloc[-1])
        sig, hint = [], set()
        if rvol >= SETTINGS["rvol_spike"]:
            sig.append("volume_spike")
        if gap >= SETTINGS["gap_pct"]:
            sig.append("gap_up"); hint.add("long")
        if gap <= -SETTINGS["gap_pct"]:
            sig.append("gap_down"); hint.add("short")
        if price > s["high20"] and rvol >= SETTINGS["rvol_breakout"]:
            sig.append("breakout"); hint.add("long")
        if price < s["low20"] and rvol >= SETTINGS["rvol_breakout"]:
            sig.append("breakdown"); hint.add("short")
        if r >= SETTINGS["rsi_high"]:
            sig.append("rsi_high")
        if r <= SETTINGS["rsi_low"]:
            sig.append("rsi_low")
        if not sig or sig in (["rsi_high"], ["rsi_low"]):  # RSI alone never qualifies
            continue
        rows.append({
            "ticker": t.replace("-", "."), "price": round(price, 2),
            "price_time": b.index[-1].tz_convert(NY).strftime("%H:%M"),
            "market_cap_musd": round(caps[t]), "adv20": int(s["adv20"]),
            "rvol": round(rvol, 2), "gap_pct": round(gap, 2), "rsi14": round(r, 1),
            "signals": sig, "score": len(sig), "source": "PXO" if t in manual else "scanner",
            "direction_hint": "mixed" if len(hint) > 1 else (hint.pop() if hint else "none"),
        })

    rows.sort(key=lambda x: (x["score"], x["rvol"]), reverse=True)
    top = rows[:SETTINGS["top_n"]]
    earnings = earnings_set()
    for c in top:
        q = retry(lambda: finnhub_quote(c["ticker"]), attempts=2, waits=(2,))
        if q is None and TWELVE_KEY:
            q = retry(lambda: twelve_quote(c["ticker"]), attempts=2, waits=(8,))
        c["confirmed"] = q is not None
        c["confirm_price"], c["confirm_time"], c["confirm_source"] = q if q else (None, None, None)
        c["price_mismatch"] = bool(q) and abs(q[0] / c["price"] - 1) * 100 > SETTINGS["max_price_diff_pct"]
        c["earnings_date"] = earnings.get(c["ticker"]) if earnings is not None else "unknown"
        c["earnings_in_window"] = c["earnings_date"] is not None
        time.sleep(1.1)
    result["candidates"] = top
    result["universe_checked"] = len(bars)
    write_output(result)
    log(f"scan: {len(rows)} hits, {len(top)} written")


if __name__ == "__main__":
    job = sys.argv[1] if len(sys.argv) > 1 else "scan"
    {"prep": job_prep, "marketcap": job_marketcap, "scan": job_scan}[job]()
