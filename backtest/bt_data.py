"""
Backtest data download (research only, never trades).

Plain terms: builds a local price history for every US ordinary share the scanner would look at,
plus SPY, plus past earnings dates, and saves it to backtest/data/ (kept out of the repository).

  python backtest/bt_data.py prices     # daily prices + stock splits, 2017-06 to today
  python backtest/bt_data.py earnings   # past earnings dates for stocks that were ever liquid

Data source: Yahoo Finance via yfinance (free). Limits are listed in the report.
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scanner import load_universe, log  # noqa: E402  same universe rules as the live scanner
from bt_run import split_factor  # noqa: E402

OUT = Path(__file__).resolve().parent / "data"
OUT.mkdir(exist_ok=True)
START = "2017-06-01"
FIELDS = ["Open", "High", "Low", "Close", "Volume", "Stock Splits"]


def get_prices():
    uni = load_universe()
    tickers = sorted(set(uni["yf"]))
    frames = {}
    size = 200
    for i in range(0, len(tickers), size):
        chunk = tickers[i:i + size]
        for attempt in range(3):
            try:
                df = yf.download(chunk, start=START, group_by="ticker", progress=False, threads=True,
                                 auto_adjust=False, actions=True)
                break
            except Exception as e:  # noqa: BLE001
                log(f"batch {i} attempt {attempt + 1} failed: {e}")
                time.sleep(10 * (attempt + 1))
        else:
            continue
        for t in chunk:
            try:
                sub = df[t] if len(chunk) > 1 else df
                sub = sub.dropna(subset=["Close"])
                if len(sub) >= 60:
                    frames[t] = sub
            except KeyError:
                pass
        log(f"{min(i + size, len(tickers))}/{len(tickers)} tickers requested, {len(frames)} with data")
        time.sleep(1)

    spy = yf.download("SPY", start=START, progress=False, auto_adjust=False, actions=True)
    if isinstance(spy.columns, pd.MultiIndex):
        spy.columns = spy.columns.get_level_values(0)
    dates = spy.index
    names = sorted(frames)
    arrays = {}
    for f in FIELDS:
        m = np.full((len(dates), len(names)), np.nan, dtype=np.float32)
        for j, t in enumerate(names):
            col = frames[t][f] if f in frames[t] else None
            if col is not None:
                m[:, j] = col.reindex(dates).to_numpy(dtype=np.float32)
        arrays[f.replace(" ", "_")] = m
    np.savez_compressed(OUT / "prices.npz", dates=np.array(dates.strftime("%Y-%m-%d"), dtype="U10"), tickers=np.array(names, dtype=str),
                        spy_close=spy["Close"].to_numpy(dtype=np.float64),
                        spy_adj=spy["Adj Close"].to_numpy(dtype=np.float64),
                        spy_open=spy["Open"].to_numpy(dtype=np.float64), **arrays)
    log(f"saved {len(names)} tickers x {len(dates)} days")


def ever_liquid():
    d = np.load(OUT / "prices.npz", allow_pickle=False)
    c, v, s = d["Close"], d["Volume"], d["Stock_Splits"]
    factor = split_factor(s)
    raw_c = c * factor
    raw_adv = pd.DataFrame(v / factor).rolling(20).mean().to_numpy()
    ok = (raw_c >= 15) & (raw_adv >= 500_000)
    return [t for t, f in zip(d["tickers"], ok.any(axis=0)) if f]


def fetch_earnings(t):
    for attempt in range(3):
        try:
            df = yf.Ticker(t).get_earnings_dates(limit=60)
            if df is None or df.empty:
                return t, []
            return t, sorted({ts.strftime("%Y-%m-%d") for ts in df.index})
        except Exception:  # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    return t, None


def get_earnings():
    names = ever_liquid()
    log(f"earnings lookup for {len(names)} ever-liquid tickers")
    out, failed = {}, 0
    deadline = time.time() + 40 * 60
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_earnings, t) for t in names]
        for k, f in enumerate(as_completed(futs)):
            t, dates = f.result()
            if dates is None:
                failed += 1
            else:
                out[t] = dates
            if k % 250 == 0:
                log(f"{k}/{len(names)} done, {failed} failed")
            if time.time() > deadline:
                log("time limit reached; stopping earnings lookup")
                ex.shutdown(cancel_futures=True)
                break
    (OUT / "earnings.json").write_text(json.dumps({"requested": len(names), "data": out}))
    log(f"earnings saved for {len(out)} tickers ({sum(1 for v in out.values() if v)} non-empty), {failed} failed")


def fetch_mcap(t):
    for attempt in range(3):
        try:
            return t, yf.Ticker(t).info.get("marketCap")
        except Exception:  # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    return t, None


def get_market_caps():
    """Today's market cap for every ever-liquid stock. The backtest turns this into an
    approximate past market cap: (today's cap / today's price) x that day's price."""
    names = ever_liquid()
    out = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        for k, (t, cap) in enumerate(ex.map(fetch_mcap, names)):
            if cap:
                out[t] = cap
            if k % 500 == 0:
                log(f"{k}/{len(names)} market caps done")
    (OUT / "marketcap_now.json").write_text(json.dumps(out))
    log(f"market caps saved for {len(out)} of {len(names)} tickers")


if __name__ == "__main__":
    {"prices": get_prices, "earnings": get_earnings, "mcap": get_market_caps}[sys.argv[1]]()
