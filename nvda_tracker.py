#!/opt/nvda-tracker/bin/python3
"""
nvda_tracker.py — NVDA stock price tracker during NASDAQ trading hours.
"""

import json
import os
import sys
import time
from datetime import date, datetime

import pytz
import yfinance as yf

TICKER     = "NVDA"
STATE_FILE = "/var/lib/nvda-tracker/state.json"
POLL_SECS  = 60
ET = pytz.timezone("America/New_York")
OPEN_H,  OPEN_M  = 9,  30
CLOSE_H, CLOSE_M = 16,  0

def load_state():
    try:
        with open(STATE_FILE) as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, STATE_FILE)

def fresh_state(today):
    return {"date": today, "open": None, "last": None,
            "min": None, "max": None, "eod_printed": False}

OPEN_MIN  = OPEN_H  * 60 + OPEN_M
CLOSE_MIN = CLOSE_H * 60 + CLOSE_M

def _msm(dt):
    return dt.hour * 60 + dt.minute

def is_trading_hours(now_et):
    if now_et.weekday() >= 5:
        return False
    return OPEN_MIN <= _msm(now_et) < CLOSE_MIN

def is_after_close(now_et):
    if now_et.weekday() >= 5:
        return False
    return _msm(now_et) >= CLOSE_MIN

def fetch_price():
    try:
        df = yf.Ticker(TICKER).history(period="1d", interval="1m")
        if df.empty:
            return None
        return float(df["Close"].iloc[-1])
    except Exception as exc:
        print(f"  [WARN] fetch failed: {exc}", flush=True)
        return None

SEP = "─" * 54

def fmt_ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S ET")

def fmt_delta(current, previous):
    if previous is None:
        return "  (first tick today)"
    delta = current - previous
    arrow = "▲" if delta > 0 else ("▼" if delta < 0 else "–")
    pct   = delta / previous * 100
    return f"  {arrow} {delta:+.4f}  ({pct:+.3f}%)"

def print_eod(state):
    o, c = state["open"], state["last"]
    chg  = c - o
    pct  = chg / o * 100
    print(SEP, flush=True)
    print(f"  END-OF-DAY SUMMARY  ·  {state['date']}", flush=True)
    print(SEP, flush=True)
    print(f"  Open  : ${o:.4f}", flush=True)
    print(f"  Close : ${c:.4f}  ({chg:+.4f} / {pct:+.3f}%)", flush=True)
    print(f"  Low   : ${state['min']:.4f}", flush=True)
    print(f"  High  : ${state['max']:.4f}", flush=True)
    print(SEP, flush=True)
    print("", flush=True)

def main():
    state = load_state()
    today = date.today().isoformat()

    if state.get("date") != today:
        state = fresh_state(today)
        save_state(state)
        print(f"[INFO] New trading day: {today}", flush=True)
    else:
        last_known = f"${state['last']:.4f}" if state["last"] else "none"
        print(f"[INFO] Resumed for {today}  (last known price: {last_known})", flush=True)

    now_et = datetime.now(ET)
    if (is_after_close(now_et) and not state["eod_printed"] and state["open"] is not None):
        print("[INFO] Restarted after close — printing deferred EOD summary.", flush=True)
        print_eod(state)
        state["eod_printed"] = True
        save_state(state)

    print(f"[INFO] Polling every {POLL_SECS}s.  Market timezone: America/New_York", flush=True)
    print("", flush=True)

    while True:
        now_et = datetime.now(ET)
        today  = date.today().isoformat()

        if state["date"] != today:
            state = fresh_state(today)
            save_state(state)
            print(f"\n[INFO] New trading day: {today}\n", flush=True)

        if is_trading_hours(now_et):
            price = fetch_price()
            if price is not None:
                prev = state["last"]
                if state["open"] is None:
                    state["open"] = price
                state["min"]  = price if state["min"]  is None else min(state["min"],  price)
                state["max"]  = price if state["max"]  is None else max(state["max"],  price)
                state["last"] = price
                save_state(state)
                print(f"[{fmt_ts(now_et)}]  {TICKER}: ${price:.4f}{fmt_delta(price, prev)}", flush=True)
            else:
                print(f"[{fmt_ts(now_et)}]  Price unavailable — will retry.", flush=True)

        elif (is_after_close(now_et) and not state["eod_printed"] and state["open"] is not None):
            print_eod(state)
            state["eod_printed"] = True
            save_state(state)

        time.sleep(POLL_SECS)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[INFO] Tracker stopped.", flush=True)
        sys.exit(0)
