"""
Backtest: pullback-in-uptrend vs momentum breakout (research only, never trades).

Plain terms
  * Every signal is spotted using only data up to that day's close.
  * The trade is entered at the NEXT day's opening price (no peeking at the future).
  * It is closed at a day's close when an exit rule fires, or when the maximum hold is reached;
    optional reference stop (2 x ATR below entry) and optional +2% profit target are checked
    against each day's low/high. If both could have hit on the same day, the stop is assumed first.
  * Costs: 0.20% per round trip (spread + slippage + commission), with a 0.40% stress test.

Output: backtest/results/results.json, summary tables (markdown) and an equity chart.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RES = HERE / "results"
RES.mkdir(exist_ok=True)
DATA.mkdir(exist_ok=True)

COST = 0.002          # round trip, base case
COST_STRESS = 0.004   # round trip, stress case
HOLDS = [1, 2, 5, 10]  # 1 = in at open, out at close the same day
PRIMARY_HOLDS = [1, 2]
SLOTS, MAX_NEW = 3, 2  # portfolio: at most 3 open positions, at most 2 new per day, equal thirds
FIRST_SIGNAL = "2018-01-02"


def wilder(df, n):
    return df.ewm(alpha=1 / n, adjust=False).mean()


def split_factor(splits):
    """Yahoo prices are split-adjusted. factor[d] = product of split ratios after day d,
    so adjusted price x factor = the price that actually traded that day."""
    r = np.where((splits > 0) & np.isfinite(splits), splits, 1.0).astype(np.float64)
    rev = np.cumprod(r[::-1], axis=0)[::-1]          # product of ratios on day d and later
    return (rev / r).astype(np.float32)              # exclude day d itself


def load():
    d = np.load(DATA / "prices.npz", allow_pickle=False)
    dates = pd.to_datetime(d["dates"])
    tick = d["tickers"]
    O, H, L, C, V = (pd.DataFrame(d[k].astype(np.float64), index=dates, columns=tick)
                     for k in ("Open", "High", "Low", "Close", "Volume"))
    factor = pd.DataFrame(split_factor(d["Stock_Splits"]).astype(np.float64), index=dates, columns=tick)
    spy = pd.DataFrame({"close": d["spy_close"], "adj": d["spy_adj"], "open": d["spy_open"]}, index=dates)
    return dates, tick, O, H, L, C, V, factor, spy


def indicators(O, H, L, C, V, factor):
    ind = {}
    ind["sma50"] = C.rolling(50).mean()
    delta = C.diff()
    gain = wilder(delta.clip(lower=0), 14)
    loss = wilder((-delta).clip(lower=0), 14)
    ind["rsi"] = 100 - 100 / (1 + gain / loss.replace(0, 1e-9))
    g2, l2 = wilder(delta.clip(lower=0), 2), wilder((-delta).clip(lower=0), 2)
    ind["rsi2"] = 100 - 100 / (1 + g2 / l2.replace(0, 1e-9))   # 2-day RSI, a common short-term variant
    pc = C.shift()
    tr = np.fmax(H - L, np.fmax((H - pc).abs(), (L - pc).abs()))
    ind["atr"] = wilder(tr, 14)
    raw_c = C * factor
    raw_adv = (V / factor).rolling(20).mean()
    ind["liquid"] = (raw_c >= 15) & (raw_adv >= 500_000)       # scanner's price and volume floors
    ind["up50"] = C > ind["sma50"]
    ind["hh20"] = H.shift(1).rolling(20).max()                  # prior 20-day high (excludes today)
    ind["vavg20"] = V.shift(1).rolling(20).mean()
    return ind


def signals(C, V, ind):
    down = C < C.shift(1)
    d = [down]
    for k in range(1, 5):
        d.append(d[-1] & down.shift(k, fill_value=False))
    runs = sum(x.astype(int) for x in d)  # consecutive down closes, capped at 5
    light = pd.DataFrame(False, index=C.index, columns=C.columns)
    for k in (2, 3, 4):
        vol_pull = V.rolling(k).mean()
        vol_before = V.rolling(20).mean().shift(k)
        light |= (runs == k) & (vol_pull < vol_before)
    pull = ind["liquid"] & ind["up50"] & light
    brk = ind["liquid"] & ind["up50"] & (C > ind["hh20"]) & (V >= 1.5 * ind["vavg20"])
    # name: (signal, ranking score where lower = better, exit indicator, exit threshold)
    return {"pullback_rsi40": (pull & (ind["rsi"] < 40), ind["rsi"], "rsi", 60),   # as specified
            "pullback_rsi45": (pull & (ind["rsi"] < 45), ind["rsi"], "rsi", 60),   # slightly looser
            "pullback_rsi2": (pull & (ind["rsi2"] < 10), ind["rsi2"], "rsi2", 70),  # 2-day RSI version
            "breakout": (brk, -(V / ind["vavg20"]), None, None)}                  # higher rel. volume first


def earnings_matrix(dates, tick):
    p = DATA / "earnings.json"
    E = np.zeros((len(dates), len(tick)), dtype=np.int32)
    has = np.zeros(len(tick), dtype=bool)
    if not p.exists():
        return E, has, 0
    data = json.loads(p.read_text())["data"]
    col = {t: j for j, t in enumerate(tick)}
    di = pd.DatetimeIndex(dates)
    for t, ds in data.items():
        if t not in col or not ds:
            continue
        has[col[t]] = True
        idx = di.searchsorted(pd.to_datetime(ds))
        idx = idx[(idx >= 0) & (idx < len(dates))]
        E[idx, col[t]] = 1
    return E, has, len(data)


def simulate(exit_ind, exit_thr, t, i, A, H, stop, target, lag=1):
    """Vectorised trade simulation. Returns gross return, holding days, exit day index, reason."""
    n = len(t)
    entry = A["O"][t + 1, i] if lag == 1 else A["C"][t, i]
    stop_lvl = entry - 2.0 * A["atr"][t, i]
    tgt_lvl = entry * 1.02
    level = A["hh20"][t, i]
    active = np.isfinite(entry) & np.isfinite(stop_lvl)
    valid = active.copy()
    exitpx = np.full(n, np.nan)
    held = np.zeros(n, dtype=np.int32)
    reason = np.zeros(n, dtype=np.int8)  # 1 stop, 2 target, 3 rule, 4 max hold
    for k in range(1, H + 1):
        d = t + k
        o, h, l, c = A["O"][d, i], A["H"][d, i], A["L"][d, i], A["C"][d, i]

        def close_out(mask, px, why):
            nonlocal active
            exitpx[mask] = px[mask] if np.ndim(px) else px
            held[mask] = k
            reason[mask] = why
            active = active & ~mask

        if stop:
            g = active & (k > lag) & (o <= stop_lvl)
            close_out(g, o, 1)
            s = active & (l <= stop_lvl)
            close_out(s, stop_lvl, 1)
        if target:
            g = active & (k > lag) & (o >= tgt_lvl)
            close_out(g, o, 2)
            s = active & (h >= tgt_lvl)
            close_out(s, tgt_lvl, 2)
        with np.errstate(invalid="ignore"):
            if exit_ind:
                rule = (A[exit_ind][d, i] > exit_thr) | (c < A["sma50"][d, i])
            else:
                rule = c < level  # failed breakout: closed back below the old 20-day high
        close_out(active & rule & np.isfinite(c), c, 3)
        if k == H:
            close_out(active, c, 4)
    ret = exitpx / entry - 1.0
    valid &= np.isfinite(ret)
    return ret, held, t + held, reason, valid


def non_overlapping(t, i, exit_day):
    """Trade-level stats: one position per stock at a time (a new signal only after the last exit)."""
    keep = np.zeros(len(t), dtype=bool)
    order = np.lexsort((t, i))
    last_i, last_exit = -1, -1
    for k in order:
        if i[k] != last_i:
            last_i, last_exit = i[k], -1
        if t[k] > last_exit:
            keep[k] = True
            last_exit = exit_day[k]
    return keep


def stats(r, held=None):
    r = np.asarray(r)
    if len(r) == 0:
        return {"trades": 0}
    w, lo = r[r > 0], r[r <= 0]
    out = {"trades": int(len(r)), "win_rate": float(len(w) / len(r)),
           "avg_win": float(w.mean()) if len(w) else 0.0, "avg_loss": float(lo.mean()) if len(lo) else 0.0,
           "expectancy": float(r.mean()), "median": float(np.median(r)),
           "profit_factor": float(w.sum() / -lo.sum()) if lo.sum() < 0 else None,
           "worst": float(r.min()), "best": float(r.max()),
           "t_stat": float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))) if len(r) > 2 else None}
    if held is not None:
        out["avg_days"] = float(np.mean(held))
    return out


def portfolio(dates, sig_t, i, score, ret_net, held, exit_day, A, lag):
    """3 slots, max 2 new per day, each slot = 1/3 of equity at entry, marked to market daily.
    lag=1: enter at the next day's open; lag=0: enter at the signal day's close."""
    nd = len(dates)
    by_day = {}
    for k in np.lexsort((score, sig_t)):
        by_day.setdefault(int(sig_t[k]), []).append(k)
    cash, equity = 1.0, np.full(nd, np.nan)
    pos = []
    trades, invested_days = 0, 0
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
            pos.append({"k": k, "i": int(i[k]), "alloc": alloc, "entry": entry_px[d, i[k]], "value": alloc})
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
                    p["value"] = p["alloc"] * px / p["entry"]
                still.append(p)
        pos = still

    start = int(sig_t.min()) if len(sig_t) else 0
    for d in range(start, nd):
        before = trades
        had = bool(pos)
        if lag == 1:
            enter(d)
            had = had or trades > before
            mark_and_exit(d)
        else:
            mark_and_exit(d)
            enter(d)
        if had or pos:
            invested_days += 1
        equity[d] = cash + sum(p["value"] for p in pos)
    eq = pd.Series(equity, index=dates).dropna()
    return eq, trades, invested_days / max(len(eq), 1)


def curve_stats(eq):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    dd = eq / eq.cummax() - 1
    dr = eq.pct_change().dropna()
    # first year from the first value; later years from the previous year's last value
    lasts = eq.groupby(eq.index.year).last()
    prev = lasts.shift(1)
    prev.iloc[0] = eq.iloc[0]
    yearly = lasts / prev - 1
    return {"total_return": float(eq.iloc[-1] / eq.iloc[0] - 1),
            "cagr": float((eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1),
            "max_drawdown": float(dd.min()),
            "ann_vol": float(dr.std() * np.sqrt(252)),
            "sharpe_rf0": float(dr.mean() / dr.std() * np.sqrt(252)) if dr.std() > 0 else None,
            "by_year": {int(y): float(v) for y, v in yearly.items()}}


def main():
    dates, tick, O, H, L, C, V, factor, spy = load()
    ind = indicators(O, H, L, C, V, factor)
    sigs = signals(C, V, ind)
    E, has_e, e_cov = earnings_matrix(dates, tick)
    cumE = np.vstack([np.zeros((1, E.shape[1]), dtype=np.int32), np.cumsum(E, axis=0)])
    A = {"O": O.to_numpy(), "H": H.to_numpy(), "L": L.to_numpy(), "C": C.to_numpy(),
         "atr": ind["atr"].to_numpy(), "rsi": ind["rsi"].to_numpy(), "rsi2": ind["rsi2"].to_numpy(), "sma50": ind["sma50"].to_numpy(),
         "hh20": ind["hh20"].to_numpy()}
    nd = len(dates)
    first = int(dates.searchsorted(pd.Timestamp(FIRST_SIGNAL)))
    years = dates.year.to_numpy()
    spy_regime = (spy["close"] > spy["close"].rolling(200).mean()).to_numpy()
    liquid_up = (ind["liquid"] & ind["up50"]).to_numpy()

    out = {"meta": {"dates": [str(dates[first].date()), str(dates[-1].date())], "tickers_with_prices": int(len(tick)),
                    "earnings_tickers_returned": e_cov, "earnings_tickers_nonempty": int(has_e.sum()),
                    "cost_round_trip": COST, "cost_stress": COST_STRESS, "slots": SLOTS, "max_new": MAX_NEW},
           "baseline": {}, "trade_level": {}, "portfolio": {}, "by_year": {}, "regime": {}, "exit_reasons": {}}

    # Baseline: buy ANY liquid stock above its 50-day average at the next open, hold H days.
    for Hh in HOLDS:
        tt, ii = np.nonzero(liquid_up[first:nd - Hh - 1])
        tt = tt + first
        r = A["C"][tt + Hh, ii] / A["O"][tt + 1, ii] - 1 - COST
        ok = np.isfinite(r) & (np.abs(r) < 1.0)
        r, ty = r[ok], years[tt[ok]]
        out["baseline"][Hh] = {"trades": int(ok.sum()), "expectancy": float(r.mean()), "win_rate": float((r > 0).mean()),
                               "by_year": {int(y): float(r[ty == y].mean()) for y in np.unique(ty)}}
        r2 = A["C"][tt + Hh, ii] / A["C"][tt, ii] - 1 - COST          # same, entered at the signal-day close
        ok2 = np.isfinite(r2) & (np.abs(r2) < 1.0)
        out["baseline"][f"{Hh}_sigclose"] = {"trades": int(ok2.sum()), "expectancy": float(r2[ok2].mean()),
                                             "win_rate": float((r2[ok2] > 0).mean())}

    curves = {}
    for name, (sig, score_df, exit_ind, exit_thr) in sigs.items():
        tt, ii = np.nonzero(sig.to_numpy()[first:nd - max(HOLDS) - 1])
        tt = tt + first
        sc = score_df.to_numpy()[tt, ii]
        out["meta"][f"{name}_raw_signals"] = int(len(tt))
        for Hh in HOLDS:
            blocked = (cumE[np.minimum(tt + Hh + 1, nd), ii] - cumE[tt, ii]) > 0  # earnings on signal day .. exit day
            for lag, stop in [(lg, st) for lg in (1, 0) for st in (False, True)]:
                for target in (False, True):
                    key = (f"{name}|H{Hh}|{'stop' if stop else 'nostop'}|{'tgt2' if target else 'notgt'}"
                           f"|{'nextopen' if lag else 'sigclose'}")
                    ret, held, xday, why, valid = simulate(exit_ind, exit_thr, tt, ii, A, Hh, stop, target, lag)
                    valid &= np.abs(ret) < 1.0  # drop obvious bad prints (>100% moves)
                    res = {}
                    for ef, emask in (("earn_filter", valid & has_e[ii] & ~blocked), ("no_filter", valid)):
                        sub = np.nonzero(emask)[0]
                        m = np.zeros(len(tt), dtype=bool)
                        m[sub[non_overlapping(tt[sub], ii[sub], xday[sub])]] = True
                        net = ret[m] - COST
                        res[ef] = stats(net, held[m])
                        res[ef]["expectancy_stress"] = float((ret[m] - COST_STRESS).mean()) if m.any() else None
                        if ef == "earn_filter":
                            ty = years[tt[m]]
                            out["by_year"][key] = {int(y): stats(net[ty == y]) for y in np.unique(ty)}
                            rg = spy_regime[tt[m]]
                            out["regime"][key] = {"spy_above_200d": stats(net[rg]), "spy_below_200d": stats(net[~rg])}
                            out["exit_reasons"][key] = {lab: int((why[m] == c).sum()) for c, lab in
                                                        ((1, "stop"), (2, "target"), (3, "rule"), (4, "max_hold"))}
                    out["trade_level"][key] = res
                    # portfolio run (earnings filter on)
                    pm = valid & has_e[ii] & ~blocked
                    eq, ntr, expo = portfolio(dates, tt[pm], ii[pm], sc[pm], ret[pm] - COST, held[pm], xday[pm], A, lag)
                    eq = eq[eq.index >= dates[first]]
                    cs = curve_stats(eq / eq.iloc[0])
                    cs.update({"trades": ntr, "time_invested": expo})
                    out["portfolio"][key] = cs
                    curves[key] = eq / eq.iloc[0]
    spy_eq = spy["adj"].iloc[first:] / spy["adj"].iloc[first]
    out["spy_buy_hold"] = curve_stats(spy_eq)
    curves["SPY buy and hold"] = spy_eq
    (RES / "results.json").write_text(json.dumps(out, indent=1))
    pd.DataFrame(curves).to_csv(RES / "equity_curves.csv", float_format="%.5f")
    chart(curves)
    print(json.dumps(out["meta"], indent=1))


def chart(curves):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=150)
    show = {"SPY buy and hold": ("#444444", "-"),
            "pullback_rsi45|H2|nostop|notgt|nextopen": ("#1f6fb4", "-"), "pullback_rsi2|H2|nostop|notgt|nextopen": ("#2a9d8f", "-"),
            "breakout|H2|nostop|notgt|nextopen": ("#d9822b", "-"), "breakout|H10|nostop|notgt|nextopen": ("#d9822b", "--")}
    for k, (col, ls) in show.items():
        if k in curves:
            ax.plot(curves[k].index, curves[k].values, color=col, ls=ls, lw=1.4, label=k.replace("|nostop|notgt|nextopen", ""))
    ax.set_yscale("log")
    ax.set_title("Growth of $1 (3 positions max, costs 0.20% round trip, earnings filter on)")
    ax.grid(alpha=0.3)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(RES / "equity_chart.png")


if __name__ == "__main__":
    main()
