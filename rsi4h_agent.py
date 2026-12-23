"""
Sub-agent 03: 4-hour RSI pullback strategy (decision-support only).

It never contacts a broker and never places, changes or cancels an order. It reads market data, finds
signals under Mainak's rules, works out suggested size, stop and take-profit levels, and writes proposals
privately to Google Drive (folder "Scanner results" / subfolder "rsi4h_agent"). Execution happens only in a
Claude session, only after Mainak replies "yes" to one specific proposal, and only with the size he sets.

Rules (Mainak, 19/12/2026)
  Stocks   US ordinary shares, est. market cap >= $10B, price >= $15 and 20-day average volume >= 500k
           (both on the previous day). Skip if earnings fall on the signal day or the next 5 trading days.
  Candles  4-hour, regular hours only: 09:30-13:30 and 13:30-16:00 New York. Built from 1-hour candles.
  Trend    EMA20 > EMA100: buys only. EMA20 < EMA100: shorts only.
  Trigger  Buy: in an uptrend RSI(14) closes < 30, later closes > 50 while the uptrend holds; a trend flip
           first cancels the setup. Short: mirror (RSI > 70, then < 50, in a downtrend).
           Enter at the open of the next 4-hour candle. On Mainak's go the entry is a MARKET order placed at once
           (Mainak 19/12/2026); the proposal shows a reference price only and there is no price-drift check.
  Size     1% of buying power / price, rounded down (Mainak 19/12/2026: the only sizing rule). Mainak sets
           the final size.
           One position per stock; total positions <= 2x account.
  Exits    Stop 2 ATR from entry: CALCULATED AND REPORTED ONLY, never placed.
           Take-profit: sell half at +2 ATR (this order IS placed on execution, after approval).
           Then breakeven, then a trail 2 ATR behind the best price: REPORT-ONLY (decided 19/12/2026);
           the agent alerts when price crosses the level. No time limit.

Run:  python rsi4h_agent.py            (normal: reads caches, writes to Drive)
      python rsi4h_agent.py --local    (test: writes to ./out_rsi4h instead of Drive; optional
                                        --tickers AAPL,MSFT to skip the caches)
      python rsi4h_agent.py --backup   (GitHub's own timer: does nothing if the run already finished)
Inputs: data/daily_cache.json and data/marketcap.json produced by scanner.py (prep / marketcap),
        rsi4h_positions.json in Drive "Scanner results" (open positions, kept by Claude after fills).
Secrets: FINNHUB_API_KEY (earnings calendar + price check), DRIVE_WEBAPP_URL, DRIVE_TOKEN.
Buying power: not read automatically (Mainak, 22/12/2026), so the e-mail gives no size; Claude works it out from
          the live figure when Mainak asks about a trade. Optional: if a recent buying_power_<date>_<am|pm>.json is
          in the private Drive folder it is used; a missing, old or invalid file means no size. Balances are never printed: this repository's logs are public. Before any order Claude
          reads buying power again. Tests can set ACCOUNT_VALUE and BUYING_POWER (USD) instead.
"""

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from rsi4h_email import KEEP_KEYS, build_email, slot_name
from scanner import (DATA, FINNHUB_HEADERS, FINNHUB_KEY, NY, download_batches, drive_call, finnhub_quote,
                     log, retry)

# ---------------------------------------------------------------- settings (tune here)
RULES = {
    "min_market_cap_musd": 10_000.0,  # $10B, Finnhub profile2 (USD millions), weekly cache
    "min_price": 15.0,
    "min_avg_volume": 500_000,
    "ema_fast": 20, "ema_slow": 100,
    "rsi_period": 14, "rsi_arm_long": 30, "rsi_arm_short": 70, "rsi_fire": 50,
    "atr_period": 14,
    "warmup_candles": 100,            # EMA100 needs ~100 candles before it means anything
    "earnings_skip_trading_days": 5,
    "stop_atr": 2.0,                  # reported only, never placed
    "tp1_atr": 2.0,                   # sell half here: placed on execution after approval
    "trail_atr": 2.0,                 # report-only
    "mandate_cap_pct_bp": 0.01,       # mandate rule 4: max 1% of buying power per trade
    "max_gross_x_account": 2.0,
    "adverse_alert_pct": 5.0,         # mandate rule 6
    "history_period": "1y",           # 1-hour candles; ~500 four-hour candles
}
BROKER_MAX_AGE_MIN = 90               # an older buying-power figure is not used
SUBFOLDER = "rsi4h_agent"
POSITIONS_FILE = "rsi4h_positions.json"
SENT_FILE = "rsi4h_sent.json"         # what was already e-mailed, so late or repeated runs stay quiet


# ---------------------------------------------------------------- indicators (same maths as backtest round 7)
def wilder(series, n):
    return series.ewm(alpha=1 / n, adjust=False).mean()


def rsi(close, n):
    d = close.diff()
    ag = wilder(d.clip(lower=0), n)
    al = wilder((-d).clip(lower=0), n)
    return 100 - 100 / (1 + ag / al.replace(0, np.nan))


def to_4h(h, now):
    """1-hour candles (New York time) -> completed 4-hour candles: 09:30-13:30 and 13:30-16:00."""
    h = h.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    idx = h.index.tz_convert(NY)
    h.index = idx
    h = h[(idx.strftime("%H:%M") >= "09:30") & (idx.strftime("%H:%M") < "16:00")]  # regular hours only
    if h.empty:
        return h
    idx = h.index
    half = np.where(idx.strftime("%H:%M") >= "13:30", 1, 0)
    start = [pd.Timestamp(d.date(), tz=NY) + (pd.Timedelta(hours=13, minutes=30) if s else pd.Timedelta(hours=9, minutes=30))
             for d, s in zip(idx, half)]
    h["start"] = start
    g = h.groupby("start", sort=True)
    c4 = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(),
                       "Close": g["Close"].last(), "Volume": g["Volume"].sum()})
    end = [s + (pd.Timedelta(hours=4) if s.hour == 9 else pd.Timedelta(hours=2, minutes=30)) for s in c4.index]
    c4["end"] = end
    # keep completed candles only. A half-day session's 09:30 candle ends at 13:00, before any run that uses it.
    complete = [(e <= now) or (st.date() < now.date()) for st, e in zip(c4.index, c4["end"])]
    return c4[np.array(complete, dtype=bool)]


def indicators(c4):
    r = RULES
    c = c4["Close"]
    out = c4.copy()
    out["ema_fast"] = c.ewm(span=r["ema_fast"], adjust=False).mean()
    out["ema_slow"] = c.ewm(span=r["ema_slow"], adjust=False).mean()
    out["rsi"] = rsi(c, r["rsi_period"])
    pc = c.shift(1)
    tr = pd.concat([c4["High"] - c4["Low"], (c4["High"] - pc).abs(), (c4["Low"] - pc).abs()], axis=1).max(axis=1)
    out["atr"] = wilder(tr, r["atr_period"])
    out["n"] = np.arange(1, len(out) + 1)
    return out


def scan_signal(df):
    """Replay the setup state machine over all history. Returns (signal on the LAST candle or 0, state dict)."""
    r = RULES
    arm_l = arm_s = False
    arm_l_time = arm_s_time = None
    sig = 0
    for t, row in df.iterrows():
        warm = row["n"] >= r["warmup_candles"]
        up = warm and row["ema_fast"] > row["ema_slow"]
        dn = warm and row["ema_fast"] < row["ema_slow"]
        x = row["rsi"]
        sig = 0
        if not up:
            arm_l = False
        if not dn:
            arm_s = False
        if np.isfinite(x):
            if arm_l and up and x > r["rsi_fire"]:
                sig, arm_l = 1, False
            elif arm_s and dn and x < r["rsi_fire"]:
                sig, arm_s = -1, False
            if up and x < r["rsi_arm_long"]:
                arm_l, arm_l_time = True, t
            if dn and x > r["rsi_arm_short"]:
                arm_s, arm_s_time = True, t
    last = df.iloc[-1]
    trend = "up" if last["n"] >= r["warmup_candles"] and last["ema_fast"] > last["ema_slow"] else (
        "down" if last["n"] >= r["warmup_candles"] and last["ema_fast"] < last["ema_slow"] else "none")
    state = {"trend": trend, "armed_long": arm_l, "armed_short": arm_s,
             "armed_since": str(arm_l_time if arm_l else arm_s_time if arm_s else "") or None}
    return sig, state


# ---------------------------------------------------------------- data helpers
def load_universe(args, now):
    """Large, liquid stocks from scanner.py caches (previous-day price and 20-day volume)."""
    if args.tickers:
        return {t.strip().upper().replace(".", "-"): {"prev_close": None, "adv20": None, "mcap": None}
                for t in args.tickers.split(",") if t.strip()}, "manual ticker list (test)"
    cache = json.loads((DATA / "daily_cache.json").read_text())
    caps = json.loads((DATA / "marketcap.json").read_text())
    if cache["date"] != now.strftime("%Y-%m-%d"):
        raise RuntimeError(f"daily cache is from {cache['date']}, not today: run scanner prep first")
    uni = {}
    for t, s in cache["stocks"].items():
        cap = caps["caps_musd"].get(t, 0)
        if cap >= RULES["min_market_cap_musd"] and s["prev_close"] >= RULES["min_price"] and s["adv20"] >= RULES["min_avg_volume"]:
            uni[t] = {"prev_close": s["prev_close"], "adv20": s["adv20"], "mcap": cap}
    return uni, f"daily cache {cache['date']}, market caps {caps['date']}"


def trading_days_ahead(start, n):
    """Signal day plus the next n weekdays (US holidays ignored, which only makes the window a day longer)."""
    return (pd.Timestamp(start) + pd.offsets.BDay(n)).date()


def earnings_calendar(start, end):
    if not FINNHUB_KEY:
        return None
    r = retry(lambda: requests.get("https://finnhub.io/api/v1/calendar/earnings", headers=FINNHUB_HEADERS,
                                   params={"from": start.isoformat(), "to": end.isoformat()}, timeout=20))
    if r is None or r.status_code != 200:
        return None
    out = {}
    for e in r.json().get("earningsCalendar", []):
        out.setdefault(e["symbol"], e["date"])
    return out


def parse_broker_file(text, now):
    """Check the saved broker figures and convert them to USD. Raises ValueError if anything looks wrong."""
    d = json.loads(text)
    as_of = datetime.fromisoformat(d["as_of"].replace("Z", "+00:00"))
    if as_of.tzinfo is None:
        raise ValueError("time has no time zone")
    age = (now - as_of).total_seconds() / 60
    if not -2 <= age <= BROKER_MAX_AGE_MIN:
        raise ValueError(f"figure is {age:.0f} minutes old")
    per_usd = 1.0 if d["currency"] == "USD" else float(d["account_currency_per_usd"])   # GBP per 1 USD, broker's rate
    nums = [float(d[k]) for k in ("buying_power", "net_liquidation", "gross_position_value")]
    if not all(math.isfinite(x) for x in nums + [per_usd]) or per_usd <= 0 or nums[0] < 0 or nums[1] <= 0 or nums[2] < 0:
        raise ValueError("a figure is missing or out of range")
    if d["currency"] == "GBP" and not 0.5 < per_usd < 1.1:
        raise ValueError("exchange rate is out of range")
    return {"bp": nums[0] / per_usd, "account": nums[1] / per_usd, "gross": nums[2] / per_usd,
            "as_of": as_of.astimezone(NY).isoformat(), "source": "Interactive Brokers"}


def account_figures(slot, now, local):
    """Live figures in USD, or None when there is no trustworthy recent figure."""
    acc, bp = os.environ.get("ACCOUNT_VALUE"), os.environ.get("BUYING_POWER")
    if acc and bp:
        return {"bp": float(bp), "account": float(acc), "gross": 0.0, "as_of": now.isoformat(), "source": "test figures"}
    if local:
        return None
    name = f"buying_power_{slot.replace(' ', '_')}.json"
    reply = retry(lambda: drive_call({"action": "read", "name": name}))
    text = (reply or {}).get("content") or ""
    if not text.strip():
        log("no broker figures for this run: sizes left open")
        return None
    try:
        return parse_broker_file(text, now)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        log(f"broker figures not used ({type(e).__name__}): sizes left open")   # never log the figures themselves
        return None


def company_of(t):
    """{"name", "sector", "industry"} from Yahoo; Finnhub fills a missing name or sector. Display only."""
    info = retry(lambda: yf.Ticker(t).info, attempts=2, waits=(3,)) or {}
    out = {"name": info.get("longName") or info.get("shortName"), "sector": info.get("sector"), "industry": info.get("industry")}
    if FINNHUB_KEY and not (out["name"] and out["sector"]):
        r = retry(lambda: requests.get("https://finnhub.io/api/v1/stock/profile2", headers=FINNHUB_HEADERS,
                                       params={"symbol": t.replace("-", ".")}, timeout=15), attempts=2, waits=(3,))
        if r is not None and r.status_code == 200:
            out["name"] = out["name"] or r.json().get("name") or None
            out["sector"] = out["sector"] or r.json().get("finnhubIndustry") or None
    return out


def read_positions(local):
    if local:
        p = Path("out_rsi4h") / POSITIONS_FILE
        return json.loads(p.read_text()) if p.exists() else []
    reply = retry(lambda: drive_call({"action": "read", "name": POSITIONS_FILE}))
    if reply is None:
        raise RuntimeError("could not read open positions from Drive")
    text = (reply.get("content") or "").strip()
    return json.loads(text) if text else []


# ---------------------------------------------------------------- proposals and monitoring
def build_proposal(t, sig, df, info, broker, gross_open, earn, earn_known):
    r = RULES
    last = df.iloc[-1]
    atr, ref = float(last["atr"]), float(last["Close"])
    side = "BUY" if sig == 1 else "SHORT"
    s = 1 if sig == 1 else -1
    if broker:
        cap_usd = r["mandate_cap_pct_bp"] * broker["bp"]
        cap_sh = math.floor(cap_usd / ref)
        room = r["max_gross_x_account"] * broker["account"] - gross_open
        room_sh = max(0, math.floor(room / ref))
        head = min(cap_sh, room_sh)
    else:
        cap_usd = cap_sh = room_sh = head = None
    blocks = []
    if not earn_known:
        blocks.append("earnings calendar unavailable")
    if earn:
        blocks.append(f"earnings {earn} inside window")
    if side == "SHORT":
        blocks.append("borrow availability and fee not confirmed (broker not connected)")
    if head is None:
        blocks.append("the size still has to be worked out from your live buying power")
    elif room_sh < min(cap_sh, 2):
        blocks.append("total positions are at or near the limit of 2x the account")
    elif head == 0:
        blocks.append(f"too small: 1% of buying power is ${cap_usd:,.2f}, less than one share")
    elif head == 1:
        blocks.append("size is only 1 share: half for the take-profit rounds to 0")
    reason = ("RSI dip<30 recovered >50, EMA20>100" if s == 1 else "RSI pop>70 fell <50, EMA20<100")
    if head is None:
        size, value = "size not set", "max 1.0% BP"
    else:
        share = head * ref / broker["bp"] * 100 if broker["bp"] else 0
        size, value = head, f"${head * ref:,.0f} ({share:.1f}% BP)"
    line = f"{side} | {t.replace('-', '.')} | {size} | MKT (ref ${ref:,.2f}) | {value} | {reason}"
    return {
        "ticker": t.replace("-", "."), "side": side, "signal_candle": str(df.index[-1]),
        "signal_candle_close_time": str(last["end"]), "reference_price": round(ref, 2),
        "order_type": "market", "atr14_4h": round(atr, 4),
        "rsi14": round(float(last["rsi"]), 1), "ema20": round(float(last["ema_fast"]), 2), "ema100": round(float(last["ema_slow"]), 2),
        "shares_1pct_bp": cap_sh, "shares_room_under_2x": room_sh, "suggested_shares": head,
        "stop_reference_not_placed": round(ref - s * r["stop_atr"] * atr, 2),
        "take_profit_half": round(ref + s * r["tp1_atr"] * atr, 2),
        "take_profit_shares": None if head is None else head // 2,
        "trail_rule_report_only": f"after take-profit: breakeven, then {r['trail_atr']} ATR behind best price",
        "loss_at_reference_stop_usd": None if head is None else round(head * r["stop_atr"] * atr, 0),
        "loss_per_share_at_stop_usd": round(r["stop_atr"] * atr, 2), "size_cap_usd": None if cap_usd is None else round(cap_usd, 2),
        "market_cap_musd": info.get("mcap"), "adv20": info.get("adv20"), "earnings_date": earn,
        "buying_power_usd": round(broker["bp"], 2) if broker else None, "buying_power_time": broker["as_of"] if broker else None,
        "buying_power_source": broker["source"] if broker else None, "blocked": blocks, "proposal_line": line,
        "status": "PROPOSAL" if not blocks else "NOT READY: " + "; ".join(blocks),
    }


def monitor(pos, hourly, now):
    """Report-only levels for an open position: no orders, ever."""
    r = RULES
    t = pos["ticker"].replace(".", "-")
    h = hourly.get(t)
    if h is None or h.empty:
        return {**pos, "status": "no price data"}
    h = h.dropna(subset=["Close"])
    h.index = h.index.tz_convert(NY)
    s = 1 if pos["side"].upper() in ("BUY", "LONG") else -1
    entry, atr = float(pos["entry"]), float(pos["atr"])
    since = h[h.index >= pd.Timestamp(pos["entry_time"]).tz_convert(NY)] if pos.get("entry_time") else h
    px, px_time = float(h["Close"].iloc[-1]), str(h.index[-1])
    best = float(since["High"].max() if s == 1 else since["Low"].min()) if len(since) else entry
    tp1 = entry + s * r["tp1_atr"] * atr
    tp1_hit = pos.get("half_sold") or (s * (best - tp1) >= 0)
    stop_ref = entry - s * r["stop_atr"] * atr
    level = None
    if tp1_hit:
        trail = best - s * r["trail_atr"] * atr
        level = max(entry, trail) if s == 1 else min(entry, trail)
    move = s * (px / entry - 1) * 100
    alerts = []
    if move <= -r["adverse_alert_pct"]:
        alerts.append(f"{-move:.1f}% against entry (5% alert, mandate rule 6)")
    if not tp1_hit and s * (px - stop_ref) <= 0:
        alerts.append(f"through 2 ATR reference stop {stop_ref:.2f} (not placed; your call)")
    if tp1_hit and not pos.get("half_sold"):
        alerts.append(f"+2 ATR {tp1:.2f} reached: take-profit order should have filled; confirm with broker")
    if level is not None and s * (px - level) <= 0:
        alerts.append(f"crossed report-only trail/breakeven {level:.2f}: consider closing the rest")
    return {**pos, "price": round(px, 2), "price_time": px_time, "pnl_pct": round(move, 2),
            "pnl_usd": round(s * (px - entry) * float(pos.get("shares", 0)), 2), "best_price": round(best, 2),
            "stop_reference_not_placed": round(stop_ref, 2), "take_profit_half": round(tp1, 2),
            "trail_level_report_only": None if level is None else round(level, 2), "alerts": alerts}


# ---------------------------------------------------------------- alert e-mail
def read_state(local):
    """What was already e-mailed, and which scheduled runs finished. None if Drive could not be read."""
    if local:
        p = Path("out_rsi4h") / SENT_FILE
        return json.loads(p.read_text()) if p.exists() else {}
    reply = retry(lambda: drive_call({"action": "read", "name": SENT_FILE}))
    if reply is None:
        return None
    try:
        return json.loads(reply.get("content") or "{}")
    except ValueError:
        log("sent-list file is unreadable; starting a new one")
        return {}


def save_state(state, local):
    text = json.dumps(state, indent=2)
    if local:
        (Path("out_rsi4h") / SENT_FILE).write_text(text)
    elif retry(lambda: drive_call({"action": "save", "files": [{"name": SENT_FILE, "content": text}]})) is None:
        log("could not save the sent list: a repeated run may e-mail the same item again")


def send_alert(result, local):
    """E-mail what is new. Quiet runs and repeats send nothing. The bridge mails its owner's own Gmail only."""
    state = read_state(local) or {}   # if unreadable, a duplicate e-mail is better than a missed one
    msg, keys = build_email(result, state.get("sent", []))
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out and not local:   # tells the workflow whether to start the Claude check in the project
        with open(gh_out, "a") as f:
            f.write(f"actionable={'true' if msg else 'false'}\nrun_time={result['run_time']}\n")
    if msg is None:
        log("nothing new to report: no e-mail")
    elif local:
        (Path("out_rsi4h") / "email.html").write_text(msg["html"])
        print("---- alert e-mail (local dry run, not sent) ----\n" + msg["subject"] + "\n\n" + msg["body"])
    elif retry(lambda: drive_call({"action": "notify", **msg})) is None:
        # failing the job makes GitHub send its own "run failed" e-mail, so the alert is never silently lost
        raise SystemExit("results saved to Drive but the alert e-mail could not be sent")
    else:
        log("alert e-mail sent")
    state["sent"] = (state.get("sent", []) + keys)[-KEEP_KEYS:]
    if result["status"] == "ok":
        state["done"] = (state.get("done", []) + [result["slot"]])[-20:]
    save_state(state, local)


# ---------------------------------------------------------------- output
def write(result, local):
    now = datetime.now(NY)
    lines = [f"# 4h RSI agent {result['run_time']} ET, status: {result['status']}",
             f"Data: 1-hour Yahoo candles to {result.get('data_to') or '-'}; universe {result.get('universe_source')}; "
             f"account basis: {result.get('account_basis')}", "", "## Proposals"]
    if not result["proposals"]:
        lines.append("No trade: no signal on the latest completed 4-hour candle.")
    for p in result["proposals"]:
        lines += [f"- `{p['proposal_line']}`", f"  {p['status']}. Stop (reported, not placed) {p['stop_reference_not_placed']}; "
                  f"take-profit half ({'size not set' if p['take_profit_shares'] is None else str(p['take_profit_shares']) + ' sh'}) at {p['take_profit_half']}; "
                  f"ATR {p['atr14_4h']}; earnings {p['earnings_date'] or 'none in window'}"]
    if result.get("signals"):
        lines += ["", "All stocks that qualified: " + ", ".join(
            f"{x['side']} {x['ticker']}" + (f" (left out: {x['left_out']})" if x["left_out"] else "") for x in result["signals"])]
    if result.get("skipped_earnings"):
        lines += ["", "Skipped for earnings: " + ", ".join(result["skipped_earnings"])]
    lines += ["", "## Open positions (report only)"]
    if not result["positions"]:
        lines.append("None recorded.")
    for m in result["positions"]:
        lines.append(f"- {m['side']} {m['ticker']} entry {m['entry']} now {m.get('price')} ({m.get('pnl_pct')}%) "
                     f"trail {m.get('trail_level_report_only')} alerts: {'; '.join(m.get('alerts') or []) or 'none'}")
    lines += ["", f"Setups armed (watch list): {', '.join(result.get('armed', [])) or 'none'}"]
    text = json.dumps(result, indent=2, default=str)
    md = "\n".join(lines) + "\n"
    if local:
        out = Path("out_rsi4h")
        out.mkdir(exist_ok=True)
        (out / "latest.json").write_text(text)
        (out / "latest.md").write_text(md)
        log(f"written to {out.resolve()}")
        send_alert(result, local)
        return
    files = [{"name": "rsi4h_latest.json", "content": text, "subfolder": SUBFOLDER},
             {"name": "rsi4h_latest.md", "content": md, "subfolder": SUBFOLDER},
             {"name": f"rsi4h_{now:%Y-%m-%d_%H%M}.json", "content": text, "subfolder": SUBFOLDER}]
    if retry(lambda: drive_call({"action": "save", "files": files})) is None:
        raise SystemExit("could not save results to Google Drive")
    log(f"saved to Drive, status {result['status']}")
    send_alert(result, local)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--tickers", default="")
    ap.add_argument("--backup", action="store_true", help="stop at once if this scheduled run already finished")
    args = ap.parse_args()
    now = datetime.now(NY)
    if args.backup and slot_name(now) in (read_state(args.local) or {}).get("done", []):
        log("this scheduled run already finished: backup not needed")
        return
    result = {"run_time": now.strftime("%Y-%m-%d %H:%M"), "slot": slot_name(now), "status": "ok", "rules": RULES, "proposals": [],
              "positions": [], "armed": [], "signals": [], "skipped_earnings": []}
    try:
        uni, src = load_universe(args, now)
    except (FileNotFoundError, RuntimeError) as e:
        result["status"] = f"data missing: {e}"
        write(result, args.local)
        return
    result["universe_source"], result["universe_size"] = src, len(uni)
    positions = read_positions(args.local)
    tickers = sorted(set(uni) | {p["ticker"].replace(".", "-") for p in positions})
    hourly, fail = download_batches(tickers, period=RULES["history_period"], interval="1h")
    if fail > 0.2:
        result["status"] = f"degraded: {fail:.0%} of downloads failed, no proposals"
        write(result, args.local)
        return
    broker = account_figures(result["slot"], now, args.local)
    result["account_basis"] = f"{broker['source']}, read {broker['as_of'][:16]} New York" if broker else "size not set: worked out in the project from live buying power"
    result["positions"] = [monitor(p, hourly, now) for p in positions]
    gross_open = sum(float(p.get("shares", 0)) * float(m.get("price") or p["entry"]) for p, m in zip(positions, result["positions"]))
    if broker:
        gross_open = max(gross_open, broker["gross"])   # the broker also sees positions this agent does not track
    held = {p["ticker"].replace(".", "-") for p in positions}

    signals, latest = [], None
    for t in uni:
        h = hourly.get(t)
        if h is None or len(h) < 60:
            continue
        c4 = to_4h(h, now)
        if len(c4) < RULES["warmup_candles"] + 5:
            continue
        pc = uni[t]["prev_close"]
        if pc and abs(float(c4["Close"].iloc[-1]) / pc - 1) > 0.30:   # bad Yahoo intraday data (seen in round 13)
            continue
        df = indicators(c4)
        sig, st = scan_signal(df)
        latest = max(latest, df.index[-1]) if latest is not None else df.index[-1]
        if st["armed_long"] or st["armed_short"]:
            result["armed"].append(f"{t.replace('-', '.')} ({'buy' if st['armed_long'] else 'short'} setup since {st['armed_since'][:16]})")
        if sig:
            signals.append((t, sig, df))
    result["data_to"] = str(latest) if latest is not None else None
    # only signals on the most recent completed 4-hour candle are actionable
    signals = [s for s in signals if s[2].index[-1] == latest]
    if signals:
        start = latest.date()
        end = trading_days_ahead(start, RULES["earnings_skip_trading_days"])
        earn = earnings_calendar(start, end)
        known = earn is not None
        signals.sort(key=lambda s: -abs(s[2]["ema_fast"].iloc[-1] / s[2]["ema_slow"].iloc[-1] - 1))  # trend strength
        for t, sig, df in signals:
            sym = t.replace("-", ".")
            ed = earn.get(sym) if known else None
            company = company_of(t)
            found = {"ticker": sym, "side": "BUY" if sig == 1 else "SHORT", "name": company["name"],
                     "sector": company["sector"], "left_out": None}
            result["signals"].append(found)   # every stock that met the entry rules, strongest trend first
            if t in held:
                found["left_out"] = "already an open position"
                continue
            if ed:
                found["left_out"] = f"earnings on {datetime.fromisoformat(ed):%d/%m/%Y}"
                result["skipped_earnings"].append(f"{sym} ({ed})")
                continue
            p = build_proposal(t, sig, df, uni[t], broker, gross_open, ed, known)
            p.update(company)
            q = retry(lambda: finnhub_quote(sym), attempts=2, waits=(2,)) if FINNHUB_KEY else None
            p["check_price"], p["check_time"], p["check_source"] = q if q else (None, None, None)
            result["proposals"].append(p)
            gross_open += (p["suggested_shares"] or 0) * p["reference_price"]
            time.sleep(1.1)
    write(result, args.local)
    log(f"{len(result['proposals'])} proposals, {len(result['armed'])} armed setups, {len(result['positions'])} positions")


if __name__ == "__main__":
    sys.exit(main())
