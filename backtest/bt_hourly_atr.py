"""
Backtest round 4: Mainak's hourly rules with ATR position sizing and a +2 ATR profit target.
Research only, never trades.

Entry rules (same as round 3): 1-hour candles; EMA20 above EMA100 -> buys only, below -> shorts only;
signal when a candle closes beyond the previous 20 candles' high (buy) or low (short); entry at the
next candle's open. Large caps only, earnings filter on.

Sizing and exits (this round):
  * ATR = 14-period Wilder ATR of 1-hour candles at the signal candle (variant: daily ATR(14)).
  * Shares = 1% of current account equity / ATR, rounded down: a 1 ATR move against = 1% of the account.
  * Target = entry +/- 2 ATR. PRIMARY CASE: no stop at all, the trade is held until the target is hit.
    COMPARISON: stop at 1 ATR against (1:2 reward/risk). If stop and target fall in the same candle,
    the stop is assumed first.
  * Account: starts at $100,000; total position value (longs + shorts) may not exceed 2x equity
    (US overnight margin limit). A new trade is cut down to fit, and skipped if under a quarter of its size.
    One position per stock. Signals ranked by volume surge.
  * Costs: 0.10% of position value per side (0.20% round trip); shorts pay 1% a year borrow;
    borrowed money (positions above equity) costs 6% a year.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bt_run import DATA, earnings_matrix, indicators, load  # noqa: E402
from bt_run2 import large_cap_mask  # noqa: E402

RES = Path(__file__).resolve().parent / "results4"
RES.mkdir(exist_ok=True)
START = pd.Timestamp("2025-02-03")
START_EQ = 100_000.0
RISK = 0.01
MAX_GROSS = 2.0
SIDE_COST = 0.001
BORROW = 0.01
MARGIN_RATE = 0.06
MAINT = 0.30          # maintenance margin (IBKR-style, approximate)


def prepare():
    dates, tick, O, H, L, C, V, factor, spy = load()
    ind = indicators(O, H, L, C, V, factor)
    large, _ = large_cap_mask(C, factor)
    univ_d = (ind["liquid"] & large).shift(1, fill_value=False)
    atr_d = ind["atr"].shift(1)
    E, has_e, _ = earnings_matrix(dates, tick)
    h = np.load(DATA / "hourly.npz", allow_pickle=False)
    times = pd.to_datetime(h["times"])
    htick = list(h["tickers"])
    tset = set(tick)
    cols = [t for t in htick if t in tset and t != "SPY"]
    hj = [htick.index(t) for t in cols]
    dj = np.array([list(tick).index(t) for t in cols])
    HO, HH, HL, HC, HV = (h[f][:, hj].astype(np.float64) for f in ("Open", "High", "Low", "Close", "Volume"))
    nb = len(times)
    sess, sess_days = pd.factorize(times.normalize())
    sess_last = pd.Series(np.arange(nb)).groupby(sess).max().to_numpy()
    di = dates.get_indexer(sess_days)
    U = univ_d.to_numpy()[di][:, dj][sess]
    ATRD = atr_d.to_numpy()[di][:, dj][sess]
    pc = np.vstack([np.full((1, HC.shape[1]), np.nan), HC[:-1]])
    tr = np.fmax(HH - HL, np.fmax(np.abs(HH - pc), np.abs(HL - pc)))
    ATRH = pd.DataFrame(tr).ewm(alpha=1 / 14, adjust=False, ignore_na=True).mean().to_numpy()
    Cdf = pd.DataFrame(HC)
    e20 = Cdf.ewm(span=20, adjust=False, ignore_na=True).mean().to_numpy()
    e100 = Cdf.ewm(span=100, adjust=False, ignore_na=True).mean().to_numpy()
    hh20 = pd.DataFrame(HH).shift(1).rolling(20, min_periods=20).max().to_numpy()
    ll20 = pd.DataFrame(HL).shift(1).rolling(20, min_periods=20).min().to_numpy()
    rvol = HV / pd.DataFrame(HV).shift(1).rolling(20, min_periods=20).mean().to_numpy()
    with np.errstate(invalid="ignore"):
        sig_long = U & (e20 > e100) & (HC > hh20)
        sig_short = U & (e20 < e100) & (HC < ll20)
    # earnings: skip a signal if the stock reports on the signal day or the next 5 trading days
    # (the planned holding window is open-ended, so this only removes the obvious cases)
    cumE = np.vstack([np.zeros((1, E.shape[1]), dtype=np.int32), np.cumsum(E, axis=0)])
    d0 = di[sess]
    d1 = np.minimum(d0 + 6, len(dates))
    earn_block = (cumE[d1][:, dj] - cumE[d0][:, dj]) > 0
    ok_e = has_e[dj]
    first_bar = int(np.searchsorted(times, START))
    spy_adj = spy["adj"]
    return dict(times=times, cols=cols, HO=HO, HH=HH, HL=HL, HC=HC, sess=sess, sess_last=sess_last,
                sess_days=sess_days, ATRH=ATRH, ATRD=ATRD, sig_long=sig_long, sig_short=sig_short,
                rvol=rvol, earn_block=earn_block, ok_e=ok_e, first_bar=first_bar, spy_adj=spy_adj)


def run(P, atr_kind, use_stop):
    HO, HH, HL, HC = P["HO"], P["HH"], P["HL"], P["HC"]
    ATR = P["ATRH"] if atr_kind == "hourly" else P["ATRD"]
    sess, sess_last, times = P["sess"], P["sess_last"], P["times"]
    nb = HC.shape[0]
    is_last = np.zeros(nb, bool)
    is_last[sess_last] = True
    cash_pnl = 0.0                 # realised P&L
    pos = {}                       # ticker -> dict
    trades = []
    last_px = np.full(HC.shape[1], np.nan)
    eq_daily = {}
    equity = START_EQ
    skipped_room = 0
    max_gross_used = 0.0
    margin_calls = []

    def mtm():
        u = 0.0
        g = 0.0
        for j, p in pos.items():
            px = last_px[j] if np.isfinite(last_px[j]) else p["entry"]
            u += p["side"] * p["sh"] * (px - p["entry"])
            g += p["sh"] * px
        return START_EQ + cash_pnl + u, g

    for b in range(P["first_bar"], nb):
        # 1) enter signals from the previous candle at this candle's open
        if b - 1 >= P["first_bar"] - 1:
            cand = []
            for side, sig in ((1, P["sig_long"]), (-1, P["sig_short"])):
                js = np.nonzero(sig[b - 1])[0]
                for j in js:
                    if j in pos or P["earn_block"][b - 1, j] or not P["ok_e"][j]:
                        continue
                    a = ATR[b - 1, j]
                    o = HO[b, j]
                    if not (np.isfinite(a) and a > 0 and np.isfinite(o)):
                        continue
                    cand.append((-P["rvol"][b - 1, j], j, side, a, o))
            cand.sort()
            if cand:
                equity, gross = mtm()
                for _, j, side, a, o in cand:
                    want = int(RISK * equity / a)
                    room = MAX_GROSS * equity - gross
                    sh = min(want, int(room / o)) if room > 0 else 0
                    if want <= 0 or sh < 0.25 * want:
                        skipped_room += 1
                        continue
                    cash_pnl -= SIDE_COST * sh * o
                    pos[j] = {"side": side, "sh": sh, "entry": o, "atr": a, "b0": b, "eq0": equity,
                              "tgt": o + side * 2 * a, "stop": o - side * a, "mae": 0.0, "fees": SIDE_COST * sh * o}
                    gross += sh * o
                    max_gross_used = max(max_gross_used, gross / equity)
        # 2) exits on this candle
        for j in list(pos):
            p = pos[j]
            o, hi, lo, c = HO[b, j], HH[b, j], HL[b, j], HC[b, j]
            if not np.isfinite(c):
                continue
            s = p["side"]
            adverse = (p["entry"] - lo) if s == 1 else (hi - p["entry"])
            exit_px = None
            first = b == p["b0"]
            if use_stop:
                if not first and s * (o - p["stop"]) <= 0:
                    exit_px, why = o, "stop"
                elif s * ((lo if s == 1 else hi) - p["stop"]) <= 0:
                    exit_px, why = p["stop"], "stop"
            if exit_px is None:
                if not first and s * (o - p["tgt"]) >= 0:
                    exit_px, why = o, "target"
                elif s * ((hi if s == 1 else lo) - p["tgt"]) >= 0:
                    exit_px, why = p["tgt"], "target"
            if exit_px is not None and why == "stop":
                adverse = s * (p["entry"] - exit_px)          # loss stops at the stop (or the gap open)
            p["mae"] = max(p["mae"], adverse)
            if exit_px is not None:
                fee = SIDE_COST * p["sh"] * exit_px
                pnl = s * p["sh"] * (exit_px - p["entry"]) - fee
                cash_pnl += pnl
                p["fees"] += fee
                trades.append(dict(ticker=P["cols"][j], side=s, entry_time=str(times[p["b0"]]), exit_time=str(times[b]),
                                   hours=int(b - p["b0"] + 1), days=int(sess[b] - sess[p["b0"]]), reason=why,
                                   pnl=pnl - SIDE_COST * p["sh"] * p["entry"], pct_acct=(pnl - SIDE_COST * p["sh"] * p["entry"]) / p["eq0"],
                                   mae_atr=p["mae"] / p["atr"], mae_pct_acct=p["mae"] * p["sh"] / p["eq0"],
                                   pos_pct_acct=p["sh"] * p["entry"] / p["eq0"], open=False))
                del pos[j]
        last_px = np.where(np.isfinite(HC[b]), HC[b], last_px)
        # 3) end of day: borrow and margin interest, record equity
        if is_last[b]:
            equity, gross = mtm()
            nights = 3 if times[b].dayofweek == 4 else 1
            short_val = sum(p["sh"] * last_px[j] for j, p in pos.items() if p["side"] == -1 and np.isfinite(last_px[j]))
            cash_pnl -= BORROW * short_val * nights / 365
            cash_pnl -= MARGIN_RATE * max(0.0, gross - equity) * nights / 365
            equity, gross = mtm()
            # broker margin call: if equity falls below 30% of open position value, everything is sold
            if pos and equity < MAINT * gross:
                margin_calls.append(str(times[b].date()))
                for j in list(pos):
                    p = pos[j]
                    px = last_px[j]
                    fee = SIDE_COST * p["sh"] * px
                    pnl = p["side"] * p["sh"] * (px - p["entry"]) - fee
                    cash_pnl += pnl
                    trades.append(dict(ticker=P["cols"][j], side=p["side"], entry_time=str(times[p["b0"]]),
                                       exit_time=str(times[b]), hours=int(b - p["b0"] + 1), days=int(sess[b] - sess[p["b0"]]),
                                       reason="margin call", pnl=pnl - SIDE_COST * p["sh"] * p["entry"],
                                       pct_acct=(pnl - SIDE_COST * p["sh"] * p["entry"]) / p["eq0"],
                                       mae_atr=p["mae"] / p["atr"], mae_pct_acct=p["mae"] * p["sh"] / p["eq0"],
                                       pos_pct_acct=p["sh"] * p["entry"] / p["eq0"], open=False))
                    del pos[j]
                equity, gross = mtm()
            eq_daily[P["sess_days"][sess[b]]] = equity
            if equity <= 0.05 * START_EQ:
                break  # account effectively wiped out
    # positions still open at the end
    equity, gross = mtm()
    for j, p in pos.items():
        px = last_px[j]
        u = p["side"] * p["sh"] * (px - p["entry"]) - SIDE_COST * p["sh"] * p["entry"]
        trades.append(dict(ticker=P["cols"][j], side=p["side"], entry_time=str(times[p["b0"]]), exit_time=None,
                           hours=int(nb - p["b0"]), days=int(sess[nb - 1] - sess[p["b0"]]), reason="still open",
                           pnl=u, pct_acct=u / p["eq0"], mae_atr=p["mae"] / p["atr"], mae_pct_acct=p["mae"] * p["sh"] / p["eq0"],
                           pos_pct_acct=p["sh"] * p["entry"] / p["eq0"], open=True,
                           unreal_atr=p["side"] * (px - p["entry"]) / p["atr"]))
    eq = pd.Series(eq_daily)
    return eq, pd.DataFrame(trades), skipped_room, max_gross_used, equity, margin_calls


def summarise(eq, tr, skipped, max_gross, final_eq):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    dd = eq / eq.cummax() - 1
    closed = tr[~tr["open"]]
    op = tr[tr["open"]]
    hit = closed[closed["reason"] == "target"]
    lost = closed[closed["reason"] != "target"]
    out = {
        "final_equity": float(final_eq), "total_return": float(final_eq / START_EQ - 1),
        "cagr": float(max(eq.iloc[-1], 0) / START_EQ) ** (1 / yrs) - 1,
        "max_drawdown": float(dd.min()), "max_drawdown_date": str(dd.idxmin().date()),
        "trades_opened": int(len(tr)), "closed": int(len(closed)), "hit_target": int(len(hit)),
        "stopped": int((closed["reason"] == "stop").sum()),
        "margin_call_exits": int((closed["reason"] == "margin call").sum()),
        "win_rate_closed": float((closed["pnl"] > 0).mean()) if len(closed) else None,
        "avg_closed_pct_acct": float(closed["pct_acct"].mean()) if len(closed) else None,
        "avg_win_pct_acct": float(closed.loc[closed["pnl"] > 0, "pct_acct"].mean()) if (closed["pnl"] > 0).any() else None,
        "avg_loss_pct_acct": float(closed.loc[closed["pnl"] <= 0, "pct_acct"].mean()) if (closed["pnl"] <= 0).any() else None,
        "realised_pnl": float(closed["pnl"].sum()),
        "still_open": int(len(op)), "open_unrealised_pnl": float(op["pnl"].sum()),
        "open_unrealised_pct_final_eq": float(op["pnl"].sum() / final_eq) if len(op) else 0.0,
        "open_worst_atr": float(op["unreal_atr"].min()) if len(op) else None,
        "open_median_atr": float(op["unreal_atr"].median()) if len(op) else None,
        "open_median_days": float(op["days"].median()) if len(op) else None,
        "open_max_days": int(op["days"].max()) if len(op) else None,
        "time_to_target_hours_median": float(hit["hours"].median()) if len(hit) else None,
        "time_to_target_hours_p90": float(hit["hours"].quantile(0.9)) if len(hit) else None,
        "time_to_target_days_p90": float(hit["days"].quantile(0.9)) if len(hit) else None,
        "share_target_same_day": float((hit["days"] == 0).mean()) if len(hit) else None,
        "mae_atr_median_all": float(tr["mae_atr"].median()),
        "mae_atr_p90_all": float(tr["mae_atr"].quantile(0.9)),
        "mae_atr_max": float(tr["mae_atr"].max()),
        "mae_pct_acct_median": float(tr["mae_pct_acct"].median()),
        "mae_pct_acct_p90": float(tr["mae_pct_acct"].quantile(0.9)),
        "mae_pct_acct_max": float(tr["mae_pct_acct"].max()),
        "share_trades_mae_over_1atr": float((tr["mae_atr"] > 1).mean()),
        "share_trades_mae_over_3atr": float((tr["mae_atr"] > 3).mean()),
        "avg_position_pct_acct": float(tr["pos_pct_acct"].mean()),
        "skipped_no_buying_power": int(skipped), "max_gross_exposure_x": float(max_gross),
        "by_side": {s: {"trades": int((tr["side"] == v).sum()),
                        "closed_pnl": float(closed.loc[closed["side"] == v, "pnl"].sum()),
                        "open": int((op["side"] == v).sum())} for s, v in (("long", 1), ("short", -1))},
    }
    q = closed.copy()
    if len(q):
        q["q"] = pd.PeriodIndex(pd.to_datetime(q["exit_time"]), freq="Q").astype(str)
    eqq = eq.groupby(pd.PeriodIndex(eq.index, freq="Q").astype(str)).last()
    out["equity_end_of_quarter"] = {k: float(v) for k, v in eqq.items()}
    return out


def main():
    P = prepare()
    res, curves = {}, {}
    for atr_kind in ("hourly", "daily"):
        for use_stop in (False, True):
            key = f"{atr_kind}_ATR|{'stop_1ATR' if use_stop else 'no_stop'}"
            eq, tr, sk, mg, fe, mc = run(P, atr_kind, use_stop)
            res[key] = summarise(eq, tr, sk, mg, fe)
            res[key]["margin_calls"] = mc
            res[key]["margin_call_losses_pct"] = [float(x) for x in tr.loc[tr["reason"] == "margin call", "pct_acct"]]
            curves[key] = eq / START_EQ
            tr.to_csv(RES / f"trades_{key.replace('|', '_')}.csv", index=False)
            print(key, {k: res[key][k] for k in ("total_return", "max_drawdown", "trades_opened", "hit_target", "still_open")}, flush=True)
    spy = P["spy_adj"][P["spy_adj"].index >= START]
    res["SPY"] = {"total_return": float(spy.iloc[-1] / spy.iloc[0] - 1),
                  "max_drawdown": float((spy / spy.cummax() - 1).min())}
    curves["SPY"] = spy / spy.iloc[0]
    (RES / "results4.json").write_text(json.dumps(res, indent=1))
    pd.DataFrame(curves).to_csv(RES / "equity_curves4.csv", float_format="%.5f")


if __name__ == "__main__":
    main()
