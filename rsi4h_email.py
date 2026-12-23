"""
Alert e-mail for sub-agent 03 (4-hour RSI): decides what is new, and builds the subject, the HTML body and a
plain-text fallback. It only formats results the agent already produced: no rules, prices or sizes are changed.

What counts as new
  Proposal        once per stock, direction, signal candle and ready / not ready state
  Position alert  once per run slot (13:31 or 16:03 New York), so a standing alert still repeats at every slot
  Problem         once per run slot
A late or repeated run therefore never sends the same signal again as if it were new.

{{PROJECT_LINK}} and {{RESULTS_LINK}} are filled in by the Drive bridge, so private addresses stay out of this
public repository. All inserted values are HTML-escaped.
"""

import re
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UK = ZoneInfo("Europe/London")
LATE_MINUTES = 30
KEEP_KEYS = 400

INK, GREY, LINE, PAGE = "#1a2230", "#5b6675", "#e1e5ea", "#f2f4f7"
GREEN, RED, AMBER, AMBER_BG, GREEN_BG, RED_BG = "#0b7a43", "#b3261e", "#8a5300", "#fff4dc", "#e6f5ec", "#fdeceb"
FONT = "font-family:Arial,Helvetica,sans-serif"


# ---------------------------------------------------------------- what is new
def slot_name(now):
    """The scheduled run this moment belongs to: 'am' candle closes 13:30 New York, 'pm' candle closes 16:00."""
    hm = now.strftime("%H:%M")
    return f"{now:%Y-%m-%d} " + ("pm" if hm >= "16:00" else "am" if hm >= "13:30" else "early")


def is_ready(p):
    return p["status"] == "PROPOSAL"


def new_items(result, sent):
    """Drop everything already e-mailed. Returns (proposals, positions, problem, keys, number of repeats)."""
    slot, seen, keys, repeats = result["slot"], set(sent), [], 0
    props, alerts, problem = [], [], None
    for p in result["proposals"]:
        k = f"{p['ticker']}|{p['side']}|{p['signal_candle']}|{'ready' if is_ready(p) else 'not ready'}"
        if k in seen:
            repeats += 1
        else:
            props.append(p)
            keys.append(k)
    for m in result["positions"]:
        kinds = ";".join(re.sub(r"[\d.]+", "#", a) for a in m.get("alerts") or [])
        k = f"{m['ticker']}|{slot}|{kinds}"
        if kinds and k in seen:
            repeats += 1
        elif kinds:
            alerts.append(m)
            keys.append(k)
    if result["status"] != "ok":
        k = f"problem|{slot}|{result['status'].split(':')[0]}"
        if k in seen:
            repeats += 1
        else:
            problem = result["status"]
            keys.append(k)
    return props, alerts, problem, keys, repeats


# ---------------------------------------------------------------- small helpers
def e(x):
    return escape(str(x), quote=True)


def money(x):
    return "-" if x is None else f"{'-' if float(x) < 0 else ''}${abs(float(x)):,.2f}"


def both_times(t, day=False):
    """'21:00 UK (16:00 New York)', with the UK date when asked."""
    uk, ny = t.astimezone(UK), t.astimezone(NY)
    return f"{uk:%H:%M} UK{f', {uk:%d/%m/%Y}' if day else ''} ({ny:%H:%M} New York)"


def parse(s):
    return datetime.fromisoformat(str(s))


PLAIN_REASONS = {
    "borrow availability and fee not confirmed (broker not connected)":
        "Short: whether the shares can be borrowed, and the fee, has to be checked first",
}


def reasons(p):
    return [PLAIN_REASONS.get(b, b[:1].upper() + b[1:]) for b in p["blocked"]]


def pct_from(level, ref):
    return f"{(float(level) / float(ref) - 1) * 100:+.1f}%"


def facts(p):
    """The key figures of one proposal: (label, value, note)."""
    ref, n = p["reference_price"], p["suggested_shares"]
    exit_verb = "Sell" if p["side"] == "BUY" else "Buy back"
    source = "Candle close at " + both_times(parse(p["signal_candle_close_time"]), True)
    if p.get("check_price") is not None:
        source += f". Second source: {money(p['check_price'])} at {str(p['check_time'])[:5]} New York"
    if n is None:
        size = ("Not set", "At most 1% of your buying power. Ask Claude in the project for the exact number of shares")
    else:
        size = (f"{n} share{'' if n == 1 else 's'}, ${n * ref:,.0f}",
                f"Limit {money(p['size_cap_usd'])}: 1% of your buying power of {money(p['buying_power_usd'])}. "
                f"{p['buying_power_source']}, {both_times(parse(p['buying_power_time']))}")
    part = f"{exit_verb} {n // 2} of {n} here (half, rounded down)" if n and n > 1 else f"{exit_verb} half here"
    loss = f"about ${p['loss_at_reference_stop_usd']:,.0f} loss at this size" if n else f"about {money(p['loss_per_share_at_stop_usd'])} loss per share"
    out = [
        ("Reference price", money(ref), source),
        ("Size", *size),
        ("Take-profit", money(p["take_profit_half"]),
         f"{pct_from(p['take_profit_half'], ref)}. {part}. Placed with the entry once you approve"),
        ("Stop level", money(p["stop_reference_not_placed"]),
         f"{pct_from(p['stop_reference_not_placed'], ref)}, {loss}. For information only: no stop order is placed"),
        ("Earnings", p["earnings_date"] or "None due", "Checked for the signal day and the next 5 trading days"),
    ]
    if "earnings calendar unavailable" in p["blocked"]:
        out[-1] = ("Earnings", "Not checked", "The earnings calendar was unavailable")
    return out


def entry_note(p):
    if parse(p["signal_candle_close_time"]).astimezone(NY).hour >= 16:
        return "Entry under your rules: the next market open (normally 14:30 UK, 09:30 New York)."
    return "Entry under your rules: straight away, while the market is open."


NEXT_STEP = "To take it, open the project. Claude reads your live buying power and gives you the final size to approve."


def sector_line(p):
    if not p.get("sector"):
        return "Sector: not available"
    return f"Sector: {p['sector']}" + (f" ({p['industry']})" if p.get("industry") else "")


def qualified_title(result):
    n = len(result.get("signals", []))
    if n == 1:
        return f"Only {result['signals'][0]['ticker']} met your entry rules at this candle"
    return f"{n} stocks met your entry rules at this candle, strongest trend first"


def late_note(result, props):
    if not props:
        return None
    ran = datetime.strptime(result["run_time"], "%Y-%m-%d %H:%M").replace(tzinfo=NY)
    closed = max(parse(p["signal_candle_close_time"]) for p in props)
    mins = int((ran - closed).total_seconds() // 60)
    if mins <= LATE_MINUTES:
        return None
    return f"Late run: this ran {mins // 60} h {mins % 60} min after the candle closed, so the prices below are old."


# ---------------------------------------------------------------- plain text
def text_body(result, props, alerts, problem, repeats, ran):
    out = [f"4-hour RSI agent, {both_times(ran, True)}", "Nothing has been traded.", ""]
    late = late_note(result, props)
    if late:
        out += [late, ""]
    if problem:
        out += ["PROBLEM: the run did not finish normally.", problem, ""]
    for p in props:
        out += [p["proposal_line"], *([p["name"]] if p.get("name") else []), sector_line(p), "READY for your decision" if is_ready(p) else "NOT READY: " + "; ".join(reasons(p))]
        out += [f"  {a}: {b} ({c})" for a, b, c in facts(p)]
        out += [entry_note(p), NEXT_STEP, ""]
    for m in alerts:
        out += [f"POSITION ALERT: {m['side']} {m['ticker']}, entry {money(m['entry'])}, now {money(m.get('price'))} "
                f"({m.get('pnl_pct')}%)"] + [f"  {a}" for a in m["alerts"]] + [""]
    if props:
        out += [qualified_title(result) + ":"] + [
            f"  {x['side']} {x['ticker']}, " + (f"{x['name']}, " if x.get("name") else "") + (x["sector"] or "sector not available") + (f". Left out: {x['left_out']}" if x["left_out"] else "")
            for x in result.get("signals", [])] + [""]
    out.append(positions_line(result, alerts))
    out.append(watch_line(result))
    if repeats:
        out.append(f"{repeats} item(s) already e-mailed earlier are left out.")
    return "\n".join(out)


def positions_line(result, alerts):
    n = len(result["positions"])
    if not n:
        return "Open positions: none in this agent's own list. It does not list positions held at your broker."
    return f"Open positions tracked by this agent: {n}, {len(alerts)} with a new alert."


def watch_line(result):
    return (f"Watch list: {len(result.get('armed', []))} stocks are halfway to a signal. "
            "They are not trades and need nothing from you.")


# ---------------------------------------------------------------- HTML (tables and inline styles: e-mail apps ignore the rest)
def row(cells):
    return f'<tr>{cells}</tr>'


def box(inner, bg="#ffffff", border=LINE):
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{bg};border:1px solid {border};'
            f'border-radius:8px;margin:0 0 16px"><tr><td style="padding:18px 20px;{FONT};color:{INK};font-size:15px;line-height:1.45">'
            f'{inner}</td></tr></table>')


def proposal_html(p):
    side_col = GREEN if p["side"] == "BUY" else RED
    ready = is_ready(p)
    s_col, s_bg = (GREEN, GREEN_BG) if ready else (AMBER, AMBER_BG)
    why = "" if ready else "<br>" + "<br>".join(e(b) for b in reasons(p))
    head = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="{FONT};font-size:26px;font-weight:bold;color:{INK}"><span style="background:{side_col};color:#ffffff;'
            f'font-size:15px;padding:5px 10px;border-radius:4px;vertical-align:middle">{e(p["side"])}</span>&nbsp; {e(p["ticker"])}</td>'
            f'<td align="right" style="{FONT};font-size:26px;font-weight:bold;color:{INK}">{e(money(p["reference_price"]))}</td></tr></table>')
    name = f'<div style="color:{INK};font-size:16px;font-weight:bold">{e(p["name"])}</div>' if p.get("name") else ""
    head += f'<div style="color:{GREY};font-size:14px;margin-top:6px">{name}{e(sector_line(p))}</div>'
    status = (f'<div style="background:{s_bg};color:{s_col};border-radius:6px;padding:10px 12px;margin:14px 0;font-size:14px">'
              f'<b>{"READY for your decision" if ready else "NOT READY"}</b>{why}</div>')
    rows = "".join(row(
        f'<td valign="top" width="34%" style="{FONT};padding:9px 8px 9px 0;border-top:1px solid {LINE};color:{GREY};font-size:14px">{e(a)}</td>'
        f'<td valign="top" style="{FONT};padding:9px 0;border-top:1px solid {LINE};color:{INK};font-size:16px"><b>{e(b)}</b>'
        f'<br><span style="color:{GREY};font-size:13px">{e(c)}</span></td>') for a, b, c in facts(p))
    line = (f'<div style="background:{PAGE};border-radius:6px;padding:10px 12px;margin:14px 0 12px;font-family:Consolas,Menlo,monospace;'
            f'font-size:13px;color:{INK}">{e(p["proposal_line"])}</div>')
    return box(head + status + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>' + line
               + f'<div style="font-size:14px">{e(entry_note(p))}<br>{e(NEXT_STEP)}</div>')


def qualified_html(result):
    rows = ""
    for x in result.get("signals", []):
        col = GREEN if x["side"] == "BUY" else RED
        note = f"Left out: {x['left_out']}" if x["left_out"] else "Details below"
        name = f'<b style="color:{INK}">{e(x["name"])}</b><br>' if x.get("name") else ""
        cell = f"{FONT};padding:8px 8px 8px 0;border-top:1px solid {LINE};font-size:14px"
        rows += row(f'<td valign="top" style="{cell};color:{INK}"><b>{e(x["ticker"])}</b></td>'
                    f'<td valign="top" style="{cell};color:{col}"><b>{e(x["side"])}</b></td>'
                    f'<td valign="top" style="{cell};color:{GREY}">{name}{e(x["sector"] or "Sector not available")}<br>{e(note)}</td>')
    return box(f'<div style="font-weight:bold;margin-bottom:10px">{e(qualified_title(result))}</div>'
               f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>')


def position_html(m):
    items = "".join(f'<li style="margin:4px 0">{e(a)}</li>' for a in m["alerts"])
    when = f' at {both_times(parse(m["price_time"]))} candle' if m.get("price_time") else ""
    return box(f'<b style="color:{RED}">POSITION ALERT</b><div style="font-size:22px;font-weight:bold;margin:4px 0">'
               f'{e(m["side"])} {e(m["ticker"])} &nbsp;<span style="color:{RED if (m.get("pnl_pct") or 0) < 0 else GREEN}">{e(m.get("pnl_pct"))}%</span></div>'
               f'<div style="color:{GREY};font-size:14px">Entry {e(money(m["entry"]))}, now {e(money(m.get("price")))}{e(when)}, '
               f'profit or loss {e(money(m.get("pnl_usd")))}</div><ul style="margin:10px 0 0;padding-left:20px">{items}</ul>', RED_BG, "#f3c9c6")


def html_body(result, props, alerts, problem, repeats, ran):
    late = late_note(result, props)
    parts = []
    if late:
        parts.append(box(f'<b style="color:{RED}">{e(late)}</b>', RED_BG, "#f3c9c6"))
    if problem:
        parts.append(box(f'<b style="color:{RED}">The run did not finish normally</b><br>{e(problem)}', RED_BG, "#f3c9c6"))
    parts += [position_html(m) for m in alerts]
    several = props and len(result.get("signals", [])) > 1
    if several:
        parts.append(qualified_html(result))
    parts += [proposal_html(p) for p in props]
    button = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 20px"><tr><td style="background:{INK};border-radius:6px">'
              f'<a href="{{{{PROJECT_LINK}}}}" style="display:inline-block;padding:12px 20px;{FONT};font-size:15px;font-weight:bold;color:#ffffff;'
              f'text-decoration:none">Open the project</a></td></tr></table>')
    foot = [positions_line(result, alerts), watch_line(result)]
    if props and not several:
        foot.insert(0, qualified_title(result) + ".")
    if repeats:
        foot.append(f"{repeats} item(s) already e-mailed earlier are left out.")
    small = "".join(f'<div style="margin:0 0 8px">{e(x)}</div>' for x in foot)
    small += '<div><a href="{{RESULTS_LINK}}" style="color:#2457a6">Full results and watch list in Google Drive</a></div>'
    return (f'<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>'
            f'<body style="margin:0;padding:0;background:{PAGE}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAGE}">'
            f'<tr><td align="center" style="padding:20px 10px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px">'
            f'<tr><td align="left"><div style="{FONT};color:{INK};font-size:18px;font-weight:bold">4-hour RSI agent</div>'
            f'<div style="{FONT};color:{GREY};font-size:14px;margin:3px 0 16px">{e(both_times(ran, True))}. Nothing has been traded.</div>'
            f'{"".join(parts)}{button}<div style="{FONT};color:{GREY};font-size:13px;line-height:1.45">{small}</div>'
            f'</td></tr></table></td></tr></table></body></html>')


# ---------------------------------------------------------------- entry point
def build_email(result, sent=()):
    """Returns (message or None, keys to remember). message = {subject, body, html}."""
    props, alerts, problem, keys, repeats = new_items(result, sent)
    if not keys:
        return None, []
    ran = datetime.strptime(result["run_time"], "%Y-%m-%d %H:%M").replace(tzinfo=NY)
    bits = [f"{p['side']} {p['ticker']}, ref {money(p['reference_price'])}, {'READY' if is_ready(p) else 'NOT READY'}" for p in props[:2]]
    if len(props) > 2:
        bits.append(f"{len(props) - 2} more")
    if alerts:
        bits.append("position alert: " + ", ".join(m["ticker"] for m in alerts[:4]))
    if problem:
        bits.append("PROBLEM, run did not finish normally")
    subject = f"RSI 4h agent: {'; '.join(bits)} ({ran.astimezone(UK):%H:%M} UK)"
    args = (result, props, alerts, problem, repeats, ran)
    return {"subject": re.sub(r"\s+", " ", subject)[:240], "body": text_body(*args), "html": html_body(*args)}, keys
