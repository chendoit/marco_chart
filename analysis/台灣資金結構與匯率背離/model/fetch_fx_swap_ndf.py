"""Fetch historical USD/TWD FX Swap Points, Forward Rates, Implied Hedging Cost, and NDF series.

Sources:
1. Bank of Taiwan (BOT) Historical Forward & Spot FX CSV:
   https://rate.bot.com.tw/xrt/flcsv/0/YYYY-MM-DD (available from 2008-11-17)
   - Extracts USD Spot Buying/Selling and Forward 10D/30D/60D/90D/120D/150D/180D Buying/Selling.
   - Computes Mid = (Buying + Selling) / 2.
   - Computes Swap Points = Forward_Mid - Spot_Mid (in TWD).
   - Computes Annualized Implied Hedging Cost (%) = ((Forward_Mid - Spot_Mid) / Spot_Mid) * (365 / tenor_days) * 100.
2. TradingView WebSocket public chart series:
   - GOMARKETS:USDTWD (US Dollar vs Taiwan Dollar - NDF, daily from 2015-10-01)
   - FX_IDC:USDTWD (ICE USD/TWD Spot, daily, 5000 bars from 2007-09-12)

Output:
   analysis/台灣資金結構與匯率背離/model/data/series_supplement_swap_ndf.csv
   Columns: date,series,value,unit
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import random
import re
import string
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import websockets
from curl_cffi import requests

OUT_DIR = Path(__file__).resolve().parent / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_CSV = OUT_DIR / "series_supplement_swap_ndf.csv"

BOT_START_DATE = date(2008, 11, 17)
BOT_TENORS = [
    (10, "10d", "遠期10天", "Forward-10Days"),
    (30, "30d", "遠期30天", "Forward-30Days"),
    (60, "60d", "遠期60天", "Forward-60Days"),
    (90, "90d", "遠期90天", "Forward-90Days"),
    (120, "120d", "遠期120天", "Forward-120Days"),
    (150, "150d", "遠期150天", "Forward-150Days"),
    (180, "180d", "遠期180天", "Forward-180Days"),
]

_thread_local = threading.local()


def _get_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        _thread_local.session = requests.Session(impersonate="chrome124")
    return _thread_local.session


def _build_target_dates(start: date, end: date, daily: bool = False) -> list[date]:
    """Build target calendar dates: all weekdays if daily=True, else Fridays + month-ends."""
    if daily:
        cur = start
        out = []
        while cur <= end:
            if cur.weekday() < 5:
                out.append(cur)
            cur += timedelta(days=1)
        return out

    targets: set[date] = set()
    # Every Friday
    cur = start
    while cur <= end:
        if cur.weekday() == 4:
            targets.add(cur)
        cur += timedelta(days=1)
    # Every month-end weekday
    y, m = start.year, start.month
    while date(y, m, 1) <= end:
        if m == 12:
            next_m = date(y + 1, 1, 1)
        else:
            next_m = date(y, m + 1, 1)
        me = next_m - timedelta(days=1)
        while me.weekday() >= 5:
            me -= timedelta(days=1)
        if start <= me <= end:
            targets.add(me)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    # Include end date (if weekday)
    latest = end
    while latest.weekday() >= 5:
        latest -= timedelta(days=1)
    if start <= latest <= end:
        targets.add(latest)
    return sorted(targets)


def _parse_bot_csv(text: str) -> dict[str, float] | None:
    """Parse BOT flcsv text and extract USD Spot and Forward mid-rates."""
    if not text or "USD," not in text:
        return None
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    rows = list(reader)
    if len(rows) < 2:
        return None
    header = rows[0]
    usd_row = next((r for r in rows[1:] if r and r[0].strip() == "USD"), None)
    if not usd_row:
        return None

    # Header has Buying block (cols 1..10) and Selling block (cols 11..20)
    # Locate second "Rate"/"匯率" column to split Buying vs Selling safely
    split_idx = None
    for i in range(2, len(header)):
        if header[i].strip() in ("Rate", "匯率"):
            split_idx = i
            break
    if split_idx is None:
        return None

    buy_headers = [h.strip() for h in header[1:split_idx]]
    buy_vals = usd_row[1:split_idx]
    sell_headers = [h.strip() for h in header[split_idx:]]
    sell_vals = usd_row[split_idx:]

    buy_map = dict(zip(buy_headers, buy_vals))
    sell_map = dict(zip(sell_headers, sell_vals))

    def get_mid(zh_key: str, en_key: str) -> float | None:
        bv = buy_map.get(zh_key) or buy_map.get(en_key)
        sv = sell_map.get(zh_key) or sell_map.get(en_key)
        if not bv or not sv:
            return None
        try:
            b, s_val = float(bv), float(sv)
            if b <= 0 or s_val <= 0:
                return None
            return (b + s_val) / 2.0
        except ValueError:
            return None

    spot_mid = get_mid("即期", "Spot")
    if spot_mid is None:
        return None

    out: dict[str, float] = {"spot_mid": spot_mid}
    for days, tag, zh_k, en_k in BOT_TENORS:
        fwd_mid = get_mid(zh_k, en_k)
        if fwd_mid is not None:
            out[f"fwd_{tag}"] = fwd_mid
            out[f"swap_{tag}"] = fwd_mid - spot_mid
            if days in (30, 90, 180):
                out[f"implied_cost_{tag}_pct"] = ((fwd_mid - spot_mid) / spot_mid) * (365.0 / days) * 100.0
    return out


def _fetch_bot_with_fallback(target: date, max_lookback: int = 4) -> tuple[str, dict[str, float]] | None:
    """Fetch BOT CSV for target date; if holiday, walk back up to max_lookback days."""
    sess = _get_session()
    for offset in range(max_lookback + 1):
        d = target - timedelta(days=offset)
        if d < BOT_START_DATE or d.weekday() >= 5:
            continue
        dt_str = d.strftime("%Y-%m-%d")
        url = f"https://rate.bot.com.tw/xrt/flcsv/0/{dt_str}"
        for attempt in range(2):
            try:
                r = sess.get(url, timeout=15)
                if r.status_code == 200:
                    parsed = _parse_bot_csv(r.text)
                    if parsed is not None:
                        return dt_str, parsed
                    break
            except Exception:
                if attempt == 1:
                    pass
    return None


def fetch_bot_series(daily: bool = False, max_workers: int = 10) -> pd.DataFrame:
    """Fetch BOT USD/TWD spot, forward, swap points, and implied hedging cost series."""
    end = date.today()
    targets = _build_target_dates(BOT_START_DATE, end, daily=daily)
    print(f"Fetching BOT forward CSVs for {len(targets)} target dates (daily={daily})...")

    by_date: dict[str, dict[str, float]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [ex.submit(_fetch_bot_with_fallback, d, 0 if daily else 4) for d in targets]
        for f in as_completed(futs):
            res = f.result()
            if res is not None:
                dt_str, parsed = res
                by_date[dt_str] = parsed

    rows = []
    for dt_str in sorted(by_date):
        vals = by_date[dt_str]
        rows.append({"date": dt_str, "series": "bot_usdtwd_spot_mid", "value": round(vals["spot_mid"], 5), "unit": "TWD"})
        for days, tag, _, _ in BOT_TENORS:
            if f"swap_{tag}" in vals:
                rows.append({"date": dt_str, "series": f"bot_usdtwd_swap_{tag}", "value": round(vals[f"swap_{tag}"], 5), "unit": "TWD"})
            if days in (30, 90, 180) and f"fwd_{tag}" in vals:
                rows.append({"date": dt_str, "series": f"bot_usdtwd_fwd_{tag}", "value": round(vals[f"fwd_{tag}"], 5), "unit": "TWD"})
            if f"implied_cost_{tag}_pct" in vals:
                rows.append({"date": dt_str, "series": f"bot_usdtwd_implied_cost_{tag}_pct", "value": round(vals[f"implied_cost_{tag}_pct"], 4), "unit": "%"})

    df = pd.DataFrame(rows)
    print(f"  BOT OK: {len(by_date)} unique trading dates, {len(df)} total rows")
    return df


async def _tv_fetch_one(symbol: str, n_bars: int = 5000) -> list[tuple[str, float]]:
    """Fetch daily close history from TradingView public WebSocket."""
    async with websockets.connect(
        "wss://data.tradingview.com/socket.io/websocket",
        origin="https://www.tradingview.com",
        open_timeout=20,
    ) as ws:
        def fmt(m: str, p: list) -> str:
            d = json.dumps({"m": m, "p": p}, separators=(",", ":"))
            return f"~m~{len(d)}~m~{d}"

        cs = "cs_" + "".join(random.choices(string.ascii_letters, k=12))
        await ws.send(fmt("set_auth_token", ["unauthorized_user_token"]))
        await ws.send(fmt("chart_create_session", [cs, ""]))
        await ws.send(fmt("resolve_symbol", [cs, "sds_sym_1", f'={{"symbol":"{symbol}","adjustment":"splits"}}']))
        await ws.send(fmt("create_series", [cs, "sds_1", "s1", "sds_sym_1", "1D", n_bars, ""]))

        bars: list[tuple[int, float]] = []
        for _ in range(60):
            raw = await asyncio.wait_for(ws.recv(), timeout=15)
            if "~h~" in raw:
                await ws.send(raw)
                continue
            for part in re.split(r"~m~\d+~m~", raw):
                if not part.strip():
                    continue
                try:
                    j = json.loads(part)
                except Exception:
                    continue
                m = j.get("m")
                if m == "timescale_update":
                    sdata = j["p"][1].get("sds_1", {}).get("s", [])
                    bars.extend((int(x["v"][0]), float(x["v"][4])) for x in sdata)
                elif m in ("series_completed", "symbol_error", "series_error"):
                    if m != "series_completed":
                        raise RuntimeError(f"TradingView error for {symbol}: {j.get('p')}")
                    seen: dict[str, float] = {}
                    for ts, val in bars:
                        dt_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
                        seen[dt_str] = val
                    return sorted(seen.items())
        return []


def fetch_tradingview_series() -> pd.DataFrame:
    """Fetch TradingView GOMARKETS:USDTWD (NDF) and FX_IDC:USDTWD (ICE Spot)."""
    jobs = [
        ("GOMARKETS:USDTWD", "tv_gomarkets_usdtwd_ndf_d", "TWD"),
        ("FX_IDC:USDTWD", "tv_ice_usdtwd_spot_d", "TWD"),
    ]
    rows = []
    for symbol, series_name, unit in jobs:
        print(f"Fetching TradingView {symbol} -> {series_name}...")
        try:
            pts = asyncio.run(_tv_fetch_one(symbol, n_bars=5000))
            for dt_str, val in pts:
                rows.append({"date": dt_str, "series": series_name, "value": round(val, 5), "unit": unit})
            if pts:
                print(f"  OK: {len(pts)} rows ({pts[0][0]} ~ {pts[-1][0]})")
        except Exception as e:
            print(f"  WARNING: TradingView {symbol} failed: {e}")
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description="Fetch USD/TWD Swap Points, Forward Rates & NDF series.")
    parser.add_argument("--daily", action="store_true", help="Fetch all weekdays from BOT instead of weekly+month-end")
    args = parser.parse_args()

    df_bot = fetch_bot_series(daily=args.daily)
    df_tv = fetch_tradingview_series()

    df = pd.concat([df_bot, df_tv], ignore_index=True)
    df = df.drop_duplicates(subset=["date", "series"], keep="last")
    df = df.sort_values(["series", "date"]).reset_index(drop=True)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    print(f"\nSaved {len(df)} total rows -> {OUT_CSV}")
    for s_name, grp in df.groupby("series"):
        print(f"  {s_name:34s} n={len(grp):5d}  {grp['date'].min()} ~ {grp['date'].max()}  unit={grp['unit'].iloc[0]}")


if __name__ == "__main__":
    main()
