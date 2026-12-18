"""
Backtest round 2: longs AND mirrored shorts, large companies only, optional SPY regime filter.
Research only, never trades.

Plain terms
  * Universe: stocks passing the scanner's floors ($15, 500k shares/day) AND an estimated market
    cap of at least $10 billion on the signal day. Past market cap is estimated as
    (today's market cap / today's price) x that day's price, i.e. it assumes today's share count.
  * Each long rule has a mirror-image short rule (same thresholds turned upside down).
  * Shorts pay the same 0.20% trading cost plus a borrow fee of 1% a year for every calendar
    day held overnight (large caps are normally "easy to borrow" at well under 1%).
  * Regime filter variant: longs only when SPY closed above its 200-day average the day of the
    signal, shorts only when it closed below.
  * Entry at the next open (lag 1) or at the signal-day close (lag 0); exits as in round 1.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from bt_run import (COST, COST_STRESS, DATA, FIRST_SIGNAL, MAX_NEW, SLOTS, curve_stats, earnings_matrix,
                    indicators, load, non_overlapping, stats)

RES = Path(__file__).resolve().parent / "results2"
RES.mkdir(exist_ok=True)
HOLDS = [1, 2, 3, 5, 7, 10]
BORROW_ANNUAL = 0.01
LARGE_CAP = 10e9


def large_cap_mask(C, factor):
    caps = json.loads((DATA / "marketcap_now.json").read_text())
    raw_c = C * factor
    last_px = raw_c.ffill().iloc[-1]
    shares = pd.Series({t: caps.get(t, np.nan) for t in C.columns}) / last_px
    mcap = raw_c * shares                                  # NaN where no market cap was found
    return mcap >= LARGE_CAP, int(np.isfinite(shares).sum())


def build_signals(C, V, ind, univ):
    def runs_of(cond):
        d = [cond]
        for k in range(1, 5):
            d.append(d[-1] & cond.shift(k, fill_value=False))
        return sum(x.astype(int) for x in d)

    def quiet(runs):
        q = pd.DataFrame(False, index=C.index, columns=C.columns)
        for k in (2, 3, 4):
            q |= (runs == k) & (V.rolling(k).mean() < V.rolling(20).mean().shift(k))
        return q

    below50 = C < ind["sma50"]
    pl = univ & ind["up50"] & quiet(runs_of(C < C.shift(1)))   # quiet 2-4 day dip in an uptrend
    ps = univ & below50 & quiet(runs_of(C > C.shift(1)))        # quiet 2-4 day bounce in a downtrend
    rel_vol = V / ind["vavg20"]
    rsi, rsi2 = ind["rsi"], ind["rsi2"]
    S = []
    # (name, side, signal, score lower=better, exit indicator, exit threshold)
    S += [("pullback_rsi40", 1, pl & (rsi < 40), rsi, "rsi", 60), ("pullback_rsi40", -1, ps & (rsi > 60), -rsi, "rsi", 40)]
    S += [("pullback_rsi45", 1, pl & (rsi < 45), rsi, "rsi", 60), ("pullback_rsi45", -1, ps & (rsi > 55), -rsi, "rsi", 40)]
    S += [("pullback_rsi2", 1, pl & (rsi2 < 10), rsi2, "rsi2", 70), ("pullback_rsi2", -1, ps & (rsi2 > 90), -rsi2, "rsi2", 30)]
    S += [("breakout", 1, univ & ind["up50"] & (C > ind["hh20"]) & (V >= 1.5 * ind["vavg20"]), -rel_vol, None, None),
          ("breakout", -1, univ & below50 & (C < ind["ll20"]) & (V >= 1.5 * ind["vavg20"]), -rel_vol, None, None)]
    return S


def simulate(side, exit_ind, exit_thr, t, i, A, H, stop, target, lag):
    n = len(t)
    sg = float(side)
    entry = A["O"][t + 1, i] if lag == 1 else A["C"][t, i]
    stop_lvl = entry - sg * 2.0 * A["atr"][t, i]
    tgt_lvl = entry * (1 + sg * 0.02)
    level = (A["hh20"] if side == 1 else A["ll20"])[t, i]
    active = np.isfinite(entry) & np.isfinite(stop_lvl)
    valid = active.copy()
    exitpx = np.full(n, np.nan)
    held = np.zeros(n, dtype=np.int32)
    reason = np.zeros(n, dtype=np.int8)
    for k in range(1, H + 1):
        d = t + k
        o, h, l, c = A["O"][d, i], A["H"][d, i], A["L"][d, i], A["C"][d, i]

        def close_out(mask, px, why):
            nonlocal active
            exitpx[mask] = px[mask]
            held[mask] = k
            reason[mask] = why
            active = active & ~mask

        with np.errstate(invalid="ignore"):
            if stop:
                close_out(active & (k > lag) & (sg * (o - stop_lvl) <= 0), o, 1)
                close_out(active & (sg * ((l if side == 1 else h) - stop_lvl) <= 0), stop_lvl, 1)
            if target:
                close_out(active & (k > lag) & (sg * (o - tgt_lvl) >= 0), o, 2)
                close_out(active & (sg * ((h if side == 1 else l) - tgt_lvl) >= 0), tgt_lvl, 2)
            if exit_ind:
                x = A[exit_ind][d, i]
                rule = ((x > exit_thr) | (c < A["sma50"][d, i])) if side == 1 else ((x < exit_thr) | (c > A["sma50"][d, i]))
            else:
                rule = (c < level) if side == 1 else (c > level)  # failed breakout / breakdown
        close_out(active & rule & np.isfinite(c), c, 3)
        if k == H:
            close_out(active, c, 4)
    ret = sg * (exitpx / entry - 1.0)
    valid &= np.isfinite(ret) & (np.abs(ret) < 1.0)
    return ret, held, t + held, reason, valid


def portfolio(dates, sig_t, i, side, score, ret_net, exit_day, A, lag):
    """3 slots, max 2 new per day, each a third of equity, marked to market daily (shorts mirrored)."""
    nd = len(dates)
    by_day = {}
    for k in np.lexsort((score, sig_t)):
        by_day.setdefault(int(sig_t[k]), []).append(k)
    cash, equity, pos = 1.0, np.full(nd, np.nan), []
    trades = 0
    entry_px = A["O"] if lag == 1 else A["C"]

    def enter(d):
        nonlocal cash, trades
        held_i = {p["i"] for p in pos}
        free = SLOTS - len(pos)
        if free <= 0 or (d - lag) not in by_day:
            return
        eq_now = cash + sum(p["value"] for p in pos)
        new = 0
        for k in by_day[d - lag]:
            if new >= min(free, MAX_NEW):
                break
            if int(i[k]) in held_i:
                continue
            alloc = min(eq_now / SLOTS, cash)
            cash -= alloc
            pos.append({"k": k, "i": int(i[k]), "s": side[k], "alloc": alloc, "entry": entry_px[d, i[k]], "value": alloc})
            held_i.add(int(i[k]))
            new += 1
            trades += 1

    def mark_and_exit(d):
        nonlocal cash, pos
        still = []
        for p in pos:
            if exit_day[p["k"]] == d:
                cash += p["alloc"] * (1 + ret_net[p["k"]])
            else:
                px = A["C"][d, p["i"]]
                if np.isfinite(px):
                    p["value"] = p["alloc"] * (1 + p["s"] * (px / p["entry"] - 1))
                still.append(p)
        pos = still

    start = int(sig_t.min()) if len(sig_t) else 0
    for d in range(start, nd):
        if lag == 1:
            enter(d)
            mark_and_exit(d)
        else:
            mark_and_exit(d)
            enter(d)
        equity[d] = cash + sum(p["value"] for p in pos)
    return pd.Series(equity, index=dates).dropna(), trades


def main():
    dates, tick, O, H, L, C, V, factor, spy = load()
    ind = indicators(O, H, L, C, V, factor)
    ind["ll20"] = L.shift(1).rolling(20).min()
    large, n_caps = large_cap_mask(C, factor)
    univ = ind["liquid"] & large
    S = build_signals(C, V, ind, univ)
    E, has_e, _ = earnings_matrix(dates, tick)
    cumE = np.vstack([np.zeros((1, E.shape[1]), dtype=np.int32), np.cumsum(E, axis=0)])
    A = {k: v.to_numpy() for k, v in (("O", O), ("H", H), ("L", L), ("C", C))}
    A.update({k: ind[k].to_numpy() for k in ("atr", "rsi", "rsi2", "sma50", "hh20", "ll20")})
    nd = len(dates)
    first = int(dates.searchsorted(pd.Timestamp(FIRST_SIGNAL)))
    years = dates.year.to_numpy()
    cal = dates.to_numpy().astype("datetime64[D]").astype(np.int64)
    spy_up = (spy["close"] > spy["close"].rolling(200).mean()).to_numpy()
    U = univ.to_numpy()

    out = {"meta": {"dates": [str(dates[first].date()), str(dates[-1].date())], "large_cap_usd": LARGE_CAP,
                    "tickers_with_market_cap": n_caps,
                    "large_cap_stocks_ever_in_universe": int(U[first:].any(axis=0).sum()),
                    "avg_daily_universe": float(U[first:].sum(axis=1).mean()),
                    "cost_round_trip": COST, "borrow_annual": BORROW_ANNUAL, "slots": SLOTS, "max_new": MAX_NEW},
           "baseline": {}, "trade_level": {}, "by_year": {}, "portfolio": {}}

    # Baselines: hold ANY large stock above (long) / below (short) its 50-day average
    up50, dn50 = ind["up50"].to_numpy(), (C < ind["sma50"]).to_numpy()
    for side, m in ((1, up50), (-1, dn50)):
        for Hh in HOLDS:
            for lag in (1, 0):
                for reg in (False, True):
                    tt, ii = np.nonzero((U & m)[first:nd - Hh - 1])
                    tt = tt + first
                    if reg:
                        keep = spy_up[tt] if side == 1 else ~spy_up[tt]
                        tt, ii = tt[keep], ii[keep]
                    e = A["O"][tt + 1, ii] if lag else A["C"][tt, ii]
                    r = side * (A["C"][tt + Hh, ii] / e - 1)
                    if side == -1:
                        r -= BORROW_ANNUAL * (cal[tt + Hh] - cal[tt + lag]) / 365
                    r -= COST
                    ok = np.isfinite(r) & (np.abs(r) < 1)
                    out["baseline"][f"{'long' if side == 1 else 'short'}|H{Hh}|{'nextopen' if lag else 'sigclose'}|{'regime' if reg else 'noregime'}"] = {
                        "trades": int(ok.sum()), "expectancy": float(r[ok].mean()), "win_rate": float((r[ok] > 0).mean())}

    curves = {}
    names = sorted({s[0] for s in S})
    for name in names:
        legs = {}
        for (nm, side, sig, score, x_ind, x_thr) in S:
            if nm != name:
                continue
            tt, ii = np.nonzero(sig.to_numpy()[first:nd - max(HOLDS) - 1])
            tt = tt + first
            legs[side] = (tt, ii, score.to_numpy()[tt, ii], x_ind, x_thr)
            out["meta"][f"{name}_{'long' if side == 1 else 'short'}_raw_signals"] = int(len(tt))
        for Hh in HOLDS:
            for lag in (1, 0):
                for stop in (False, True):
                    for target in (False, True):
                        for reg in (False, True):
                            base = f"H{Hh}|{'stop' if stop else 'nostop'}|{'tgt2' if target else 'notgt'}|{'nextopen' if lag else 'sigclose'}|{'regime' if reg else 'noregime'}"
                            pool = []  # per side: arrays for combined runs
                            for side, (tt, ii, sc, x_ind, x_thr) in legs.items():
                                ret, held, xday, why, valid = simulate(side, x_ind, x_thr, tt, ii, A, Hh, stop, target, lag)
                                blocked = (cumE[tt + Hh + 1, ii] - cumE[tt, ii]) > 0
                                ok = valid & has_e[ii] & ~blocked
                                if reg:
                                    ok &= spy_up[tt] if side == 1 else ~spy_up[tt]
                                net = ret - COST
                                if side == -1:
                                    net = net - BORROW_ANNUAL * np.clip(cal[np.minimum(xday, nd - 1)] - cal[tt + lag], 0, None) / 365
                                pool.append((side, tt[ok], ii[ok], sc[ok], net[ok], held[ok], xday[ok], ret[ok]))
                            for label, parts in (("long", [p for p in pool if p[0] == 1]),
                                                 ("short", [p for p in pool if p[0] == -1]), ("both", pool)):
                                key = f"{name}|{label}|{base}"
                                tt_ = np.concatenate([p[1] for p in parts])
                                ii_ = np.concatenate([p[2] for p in parts])
                                sc_ = np.concatenate([p[3] for p in parts])
                                net_ = np.concatenate([p[4] for p in parts])
                                held_ = np.concatenate([p[5] for p in parts])
                                xd_ = np.concatenate([p[6] for p in parts])
                                gross_ = np.concatenate([p[7] for p in parts])
                                sd_ = np.concatenate([np.full(len(p[1]), p[0]) for p in parts])
                                # trade level: one position per stock at a time
                                keep = np.zeros(len(tt_), dtype=bool)
                                if len(tt_):
                                    keep = non_overlapping(tt_, ii_, xd_)
                                st = stats(net_[keep], held_[keep])
                                st["expectancy_gross"] = float(gross_[keep].mean()) if keep.any() else None
                                st["expectancy_stress"] = float((net_[keep] - (COST_STRESS - COST)).mean()) if keep.any() else None
                                out["trade_level"][key] = st
                                ty = years[tt_[keep]]
                                out["by_year"][key] = {int(y): {"trades": int((ty == y).sum()),
                                                                "expectancy": float(net_[keep][ty == y].mean())}
                                                       for y in range(2018, 2027) if (ty == y).any()}
                                if len(tt_) == 0:
                                    continue
                                eq, ntr = portfolio(dates, tt_, ii_, sd_, sc_, net_, xd_, A, lag)
                                eq = eq[eq.index >= dates[first]]
                                if len(eq) < 2:
                                    continue
                                cs = curve_stats(eq / eq.iloc[0])
                                cs["trades"] = ntr
                                out["portfolio"][key] = cs
                                if not stop and not target:
                                    curves[key] = eq / eq.iloc[0]
    spy_eq = spy["adj"].iloc[first:] / spy["adj"].iloc[first]
    out["spy_buy_hold"] = curve_stats(spy_eq)
    curves["SPY buy and hold"] = spy_eq
    (RES / "results2.json").write_text(json.dumps(out, indent=1))
    pd.DataFrame(curves).to_csv(RES / "equity_curves2.csv", float_format="%.5f")
    print(json.dumps(out["meta"], indent=1))


if __name__ == "__main__":
    main()
