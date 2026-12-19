"""
Backtest round 3: 1-hour EMA trend filter + 20-candle breakout, large caps, longs and shorts.
Research only, never trades.

Rules (from Mainak's description)
  * Trend filter on 1-hour candles: EMA20 above EMA100 -> buy trades only; below -> short trades only.
    Variant: EMA20 vs EMA200. Comparison: no trend filter (take every breakout, either way).
  * Trigger: a 1-hour candle CLOSES above the highest high of the previous 20 candles (buy),
    or below the lowest low of the previous 20 candles (short).
  * Entry at the next candle's open (primary) or at the signal candle's close (variant).
  * Exits (Mainak sets his own stops/targets, so these are references):
      EOD = close of the entry day; D1/D2/D3/D5 = close of the 1st/2nd/3rd/5th trading day after entry;
      X = first candle close where the EMAs cross the other way or price closes beyond the
          opposite 20-candle extreme, at most 5 trading days.
    Each with and without a stop at 2 x daily ATR(14) from entry.
  * Universe: est. market cap >= $10B and the scanner's $15 / 500k floors, judged on the previous day.
  * Costs: 0.20% round trip; shorts also pay 1% a year borrow per night held.
  * Data: Yahoo 1-hour candles, about 2 years (Yahoo's limit), 20/12/2024 - 18/12/2026.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bt_run import COST, COST_STRESS, DATA, curve_stats, earnings_matrix, indicators, load, non_overlapping, stats  # noqa: E402
from bt_run2 import BORROW_ANNUAL, large_cap_mask  # noqa: E402

RES = Path(__file__).resolve().parent / "results3"
RES.mkdir(exist_ok=True)
START = pd.Timestamp("2025-02-03")   # first signal date: leaves ~30 trading days for EMA200 warm-up
EXITS = ["EOD", "D1", "D2", "D3", "D5", "X"]
SLOTS, MAX_NEW = 3, 2


def main():
    # ---------- daily data (universe, ATR, earnings, SPY) reused from earlier rounds
    dates, tick, O, H, L, C, V, factor, spy = load()
    ind = indicators(O, H, L, C, V, factor)
    large, _ = large_cap_mask(C, factor)
    univ_d = (ind["liquid"] & large).shift(1, fill_value=False)        # judged on the previous day
    atr_d = ind["atr"].shift(1)
    E, has_e, _ = earnings_matrix(dates, tick)
    cumE = np.vstack([np.zeros((1, E.shape[1]), dtype=np.int32), np.cumsum(E, axis=0)])

    # ---------- hourly data
    h = np.load(DATA / "hourly.npz", allow_pickle=False)
    times = pd.to_datetime(h["times"])
    htick = list(h["tickers"])
    cols = [t for t in htick if t in set(tick) and t != "SPY"]
    hj = [htick.index(t) for t in cols]
    dj = [list(tick).index(t) for t in cols]
    HO, HH, HL, HC, HV = (h[f][:, hj].astype(np.float64) for f in ("Open", "High", "Low", "Close", "Volume"))
    nb, nt = HC.shape
    day = times.normalize()
    sess, sess_days = pd.factorize(day)
    sess_last = pd.Series(np.arange(nb)).groupby(sess).max().to_numpy()
    nsess = len(sess_last)
    di = dates.get_indexer(sess_days)                                    # daily row of each session
    assert (di >= 0).all()
    U = univ_d.to_numpy()[di][:, dj][sess]                               # bars x tickers
    ATRD = atr_d.to_numpy()[di][:, dj][sess]
    has_e_h = has_e[dj]
    cal = sess_days.to_numpy().astype("datetime64[D]").astype(np.int64)

    Cdf = pd.DataFrame(HC)
    ema = {n: Cdf.ewm(span=n, adjust=False, ignore_na=True).mean().to_numpy() for n in (20, 100, 200)}
    hh20 = pd.DataFrame(HH).shift(1).rolling(20, min_periods=20).max().to_numpy()
    ll20 = pd.DataFrame(HL).shift(1).rolling(20, min_periods=20).min().to_numpy()
    rvol = HV / pd.DataFrame(HV).shift(1).rolling(20, min_periods=20).mean().to_numpy()
    with np.errstate(invalid="ignore"):
        brk_up = (HC > hh20) & U
        brk_dn = (HC < ll20) & U
    first_bar = int(np.searchsorted(times, START))
    last_ok = sess_last[nsess - 6]                                       # need 5 sessions after entry

    out = {"meta": {"bars": int(nb), "tickers": int(nt), "first_signal": str(START.date()),
                    "last_bar": str(times[-1]), "sessions": int(nsess),
                    "avg_universe_per_day": float(U[first_bar:].reshape(nb - first_bar, nt)[::7].sum(axis=1).mean()),
                    "cost_round_trip": COST, "borrow_annual": BORROW_ANNUAL},
           "trade_level": {}, "by_quarter": {}, "portfolio": {}}
    quarters = pd.PeriodIndex(sess_days, freq="Q").astype(str).to_numpy()

    curves = {}
    for slow in (100, 200):
        up = ema[20] > ema[slow]
        dn = ema[20] < ema[slow]
        for filt in ("trend", "nofilter"):
            legs = {}
            for side, brk, tr in ((1, brk_up, up), (-1, brk_dn, dn)):
                sig = brk & (tr if filt == "trend" else True)
                sig[:first_bar] = False
                sig[last_ok:] = False
                b, i = np.nonzero(sig)
                legs[side] = (b, i)
                out["meta"][f"signals|EMA20/{slow}|{filt}|{'long' if side == 1 else 'short'}"] = int(len(b))
            if filt == "nofilter" and slow == 200:
                continue  # identical to EMA100 no-filter
            for lag in (1, 0):
                for ex in EXITS:
                    for stop in (False, True):
                        pool = []
                        for side, (b, i) in legs.items():
                            sg = float(side)
                            eb = b + lag if lag == 1 else b           # entry candle (open if lag 1, close if lag 0)
                            entry = HO[b + 1, i] if lag == 1 else HC[b, i]
                            es = sess[np.minimum(b + lag, nb - 1)]
                            if ex == "EOD":
                                X = sess_last[es]
                            elif ex == "X":
                                X = sess_last[np.minimum(es + 5, nsess - 1)]
                            else:
                                X = sess_last[np.minimum(es + int(ex[1]), nsess - 1)]
                            X = np.where(X <= b, sess_last[np.minimum(es + 1, nsess - 1)], X)  # lag 0 on the last candle
                            stop_lvl = entry - sg * 2.0 * ATRD[b, i]
                            active = np.isfinite(entry) & np.isfinite(stop_lvl)
                            exitpx = np.full(len(b), np.nan)
                            xbar = np.full(len(b), -1)
                            K = int((X - b).max()) if len(b) else 0
                            for k in range(1, K + 1):
                                d = b + k
                                inwin = active & (d <= X)
                                if not inwin.any():
                                    break
                                dd = np.minimum(d, nb - 1)
                                o, hi, lo, c = HO[dd, i], HH[dd, i], HL[dd, i], HC[dd, i]
                                with np.errstate(invalid="ignore"):
                                    if stop:
                                        g = inwin & (k > lag) & (sg * (o - stop_lvl) <= 0)
                                        exitpx[g], xbar[g] = o[g], d[g]
                                        inwin &= ~g
                                        active &= ~g
                                        s_ = inwin & (sg * ((lo if side == 1 else hi) - stop_lvl) <= 0)
                                        exitpx[s_], xbar[s_] = stop_lvl[s_], d[s_]
                                        inwin &= ~s_
                                        active &= ~s_
                                    if ex == "X":
                                        if side == 1:
                                            rule = (ema[20][dd, i] < ema[slow][dd, i]) | (c < ll20[dd, i])
                                        else:
                                            rule = (ema[20][dd, i] > ema[slow][dd, i]) | (c > hh20[dd, i])
                                        r_ = inwin & rule & np.isfinite(c)
                                        exitpx[r_], xbar[r_] = c[r_], d[r_]
                                        inwin &= ~r_
                                        active &= ~r_
                                    last = inwin & (d == X)
                                    exitpx[last], xbar[last] = c[last], d[last]
                                    active &= ~last
                            ret = sg * (exitpx / entry - 1)
                            valid = np.isfinite(ret) & (np.abs(ret) < 0.5) & (xbar > b)
                            xs = sess[np.clip(xbar, 0, nb - 1)]
                            nights = cal[xs] - cal[es]
                            net = ret - COST - (BORROW_ANNUAL * nights / 365 if side == -1 else 0)
                            ed = di[es]
                            xd = di[xs]
                            blocked = (cumE[xd + 1, np.array(dj)[i]] - cumE[ed, np.array(dj)[i]]) > 0
                            for ef in ("earn", "noearn"):
                                ok = valid & ((has_e_h[i] & ~blocked) if ef == "earn" else True)
                                pool.append((ef, side, b[ok], i[ok], net[ok], ret[ok], xbar[ok], rvol[b[ok], i[ok]],
                                             (xbar[ok] - b[ok])))
                        for ef in ("earn", "noearn"):
                            for label, sides in (("long", (1,)), ("short", (-1,)), ("both", (1, -1))):
                                parts = [p for p in pool if p[0] == ef and p[1] in sides]
                                cat = lambda n: np.concatenate([p[n] for p in parts])  # noqa: E731
                                bb, ii, net_, gross_, xb_, rv_, bars_ = (cat(n) for n in range(2, 9))
                                sd_ = np.concatenate([np.full(len(p[2]), p[1]) for p in parts])
                                key = (f"EMA20/{slow}|{filt}|{label}|{ex}|{'stop' if stop else 'nostop'}|"
                                       f"{'nextopen' if lag else 'sigclose'}|{ef}")
                                keep = non_overlapping(bb, ii, xb_) if len(bb) else np.zeros(0, bool)
                                st = stats(net_[keep])
                                if keep.any():
                                    st["expectancy_gross"] = float(gross_[keep].mean())
                                    st["expectancy_stress"] = float((net_[keep] - (COST_STRESS - COST)).mean())
                                    st["avg_hours"] = float(bars_[keep].mean())
                                out["trade_level"][key] = st
                                q = quarters[sess[bb[keep]]]
                                out["by_quarter"][key] = {qq: {"trades": int((q == qq).sum()), "expectancy": float(net_[keep][q == qq].mean())}
                                                          for qq in sorted(set(q))}
                                if ef == "earn":
                                    eq = portfolio(bb, ii, sd_, -rv_, net_, xb_, sess, sess_days, nb)
                                    eq = eq[eq.index >= START]
                                    if len(eq) > 2:
                                        cs = curve_stats(eq / eq.iloc[0])
                                        out["portfolio"][key] = cs
                                        if not stop:
                                            curves[key] = eq / eq.iloc[0]
    spy_eq = spy["adj"][spy.index >= START]
    spy_eq = spy_eq / spy_eq.iloc[0]
    out["spy_buy_hold"] = curve_stats(spy_eq)
    curves["SPY buy and hold"] = spy_eq
    (RES / "results3.json").write_text(json.dumps(out, indent=1))
    pd.DataFrame(curves).to_csv(RES / "equity_curves3.csv", float_format="%.5f")
    print(json.dumps(out["meta"], indent=1))


def portfolio(b, i, side, score, net, xbar, sess, sess_days, nb):
    """3 slots, max 2 new per day, each a third of equity; P&L booked at exit (realised equity)."""
    order = np.lexsort((score, b))
    eq = 1.0
    open_pos = []  # (exit_bar, alloc, net, ticker)
    new_today, cur_sess = 0, -1
    daily = {}
    for k in order:
        bar = b[k]
        # close positions that exited at or before this candle
        still = []
        for p in open_pos:
            if p[0] <= bar:
                eq += p[1] * p[2]
                daily[sess[p[0]]] = eq
            else:
                still.append(p)
        open_pos = still
        if sess[bar] != cur_sess:
            cur_sess, new_today = sess[bar], 0
        if len(open_pos) >= SLOTS or new_today >= MAX_NEW or any(p[3] == i[k] for p in open_pos):
            continue
        open_pos.append((xbar[k], eq / SLOTS, net[k], i[k]))
        new_today += 1
    for p in sorted(open_pos):
        eq += p[1] * p[2]
        daily[sess[p[0]]] = eq
    s = pd.Series(daily).sort_index()
    s.index = sess_days[s.index]
    full = pd.Series(np.nan, index=sess_days)
    full.loc[s.index] = s.values
    return full.ffill().fillna(1.0)


if __name__ == "__main__":
    main()
