"""Download ~2 years of 1-hour bars (Yahoo's limit is 730 days) for every stock that was
large (est. market cap >= $10B) and liquid at any point in that window. Research only."""
import sys
import time
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import yfinance as yf

sys.path.insert(0, ".")
from bt_run import indicators, load  # noqa: E402
from bt_run2 import large_cap_mask, DATA  # noqa: E402

dates, tick, O, H, L, C, V, factor, spy = load()
ind = indicators(O, H, L, C, V, factor)
large, _ = large_cap_mask(C, factor)
start = datetime.now() - timedelta(days=728)
U = (ind["liquid"] & large)[dates >= pd.Timestamp(start.date())]
names = sorted(U.columns[U.any(axis=0)])
print(f"{len(names)} tickers", flush=True)
frames = {}
for i in range(0, len(names) + 1, 100):
    chunk = names[i:i + 100] + (["SPY"] if i == 0 else [])
    if not chunk:
        continue
    for attempt in range(3):
        try:
            df = yf.download(chunk, start=start.strftime("%Y-%m-%d"), interval="1h", group_by="ticker",
                             progress=False, threads=True, auto_adjust=False, prepost=False)
            break
        except Exception as e:  # noqa: BLE001
            print("retry", e, flush=True)
            time.sleep(10)
    for t in chunk:
        try:
            sub = df[t].dropna(subset=["Close"])
            if len(sub) > 500:
                frames[t] = sub
        except KeyError:
            pass
    print(f"{min(i + 100, len(names))}/{len(names)}, {len(frames)} with data", flush=True)
idx = sorted(set().union(*[f.index for f in frames.values()]))
idx = pd.DatetimeIndex(idx)
cols = sorted(frames)
out = {}
for fld in ("Open", "High", "Low", "Close", "Volume"):
    m = np.full((len(idx), len(cols)), np.nan, dtype=np.float32)
    for j, t in enumerate(cols):
        m[:, j] = frames[t][fld].reindex(idx).to_numpy(dtype=np.float32)
    out[fld] = m
np.savez_compressed(DATA / "hourly.npz", times=np.array(idx.tz_convert("America/New_York").strftime("%Y-%m-%d %H:%M"), dtype="U16"),
                    tickers=np.array(cols, dtype=str), **out)
print("saved", len(idx), "bars x", len(cols), "tickers", idx[0], idx[-1], flush=True)
