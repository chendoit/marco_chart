#!/usr/bin/env python3
"""r1：銅價、期限結構與跨資產公開數列。

來源：
  - Westmetall 年度表（LME 銅現貨結算價、3 個月期貨）
  - Yahoo Finance chart v8（COMEX 銅連續與遠月合約、SOX、黃金、白銀期貨）

衍生數列（只在任務 prompt 允許的範圍內計算）：
  - comex_cu_term_spread_d = comex_cu_hgz26_d - comex_cu_hgz27_d
  - comex_lme_spread_d     = comex_cu_front_d * 2204.62 - lme_cu_cash_d（同日）
  - gold_silver_ratio_d    = gold_fut_d / silver_fut_d（同日）

用法：
  python fetch.py                 # 增量：抓全部歷史（從 2015-01-01），合併進 CSV
  python fetch.py --start 2026-01-01
  python fetch.py --refresh       # 忽略 raw/ 快取重新請求
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT_CSV = HERE / "series_r1.csv"
CAT_CSV = HERE / "series_catalog.csv"

HIST_START = dt.date(2015, 1, 1)
TODAY = dt.date.today()
LB_PER_TONNE = 2204.62
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
REQ_GAP = 0.5  # 秒，每次請求間隔
TIMEOUT = 60

WM_URL = "https://www.westmetall.com/en/markdaten.php"
YF_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"

# ---------------------------------------------------------------- 數列定義
YF_SERIES = [
    # (series, yahoo symbol, 中文名, 單位, 說明)
    ("comex_cu_front_d", "HG=F", "COMEX 銅期貨連續（近月）", "USD/lb", "連續合約收盤價"),
    ("comex_cu_hgz26_d", "HGZ26.CMX", "COMEX 銅期貨 2026 年 12 月合約", "USD/lb", "近月（距到期約 3 週，量低）"),
    ("comex_cu_hgh27_d", "HGH27.CMX", "COMEX 銅期貨 2027 年 3 月合約", "USD/lb", "約 3M 遠月"),
    ("comex_cu_hgk27_d", "HGK27.CMX", "COMEX 銅期貨 2027 年 5 月合約", "USD/lb", "約 6M 遠月"),
    ("comex_cu_hgn27_d", "HGN27.CMX", "COMEX 銅期貨 2027 年 7 月合約", "USD/lb", "約 8M 遠月"),
    ("comex_cu_hgz27_d", "HGZ27.CMX", "COMEX 銅期貨 2027 年 12 月合約", "USD/lb", "約 12M 遠月"),
    ("sox_d", "^SOX", "費城半導體指數", "index", "Nasdaq 編製之 SOX 指數收盤"),
    ("gold_fut_d", "GC=F", "COMEX 黃金期貨連續", "USD/oz", "連續合約收盤價"),
    ("silver_fut_d", "SI=F", "COMEX 白銀期貨連續", "USD/oz", "連續合約收盤價"),
]
WM_SERIES = [
    ("lme_cu_cash_d", 1, "LME 銅現貨結算價", "USD/t"),
    ("lme_cu_3m_d", 2, "LME 銅 3 個月期貨", "USD/t"),
]
DERIVED = {
    "comex_cu_term_spread_d": ("COMEX 銅近月減遠月價差（HGZ26 − HGZ27）", "USD/lb", "衍生"),
    "comex_lme_spread_d": ("COMEX–LME 銅價差（COMEX 連續 × 2204.62 − LME 現貨）", "USD/t", "衍生"),
    "gold_silver_ratio_d": ("金銀比（黃金期貨 ÷ 白銀期貨）", "ratio", "衍生"),
}

# ---------------------------------------------------------------- 工具
_last_req = [0.0]


def _throttle() -> None:
    gap = time.time() - _last_req[0]
    if gap < REQ_GAP:
        time.sleep(REQ_GAP - gap)
    _last_req[0] = time.time()


def http_get(url: str, params: dict | None = None, *, is_json: bool) -> str | dict:
    headers = {"User-Agent": UA, "Accept": "*/*"}
    last_err: Exception | None = None
    for attempt in range(3):
        _throttle()
        try:
            r = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
            r.raise_for_status()
            return r.json() if is_json else r.text
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"請求失敗 {url} {params}: {last_err}")


def read_or_fetch(cache: Path, fetch_fn, refresh: bool) -> str:
    if cache.exists() and not refresh:
        return cache.read_text(encoding="utf-8")
    text = fetch_fn()
    RAW.mkdir(exist_ok=True)
    cache.write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------- Westmetall
WM_ROW = re.compile(
    r"<tr>\s*<td\s*>([^<]+)</td>\s*<td\s*>([^<]+)</td>\s*<td\s*>([^<]+)</td>",
    re.S,
)
MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}


def parse_wm_date(s: str) -> dt.date | None:
    m = re.match(r"\s*(\d{1,2})\.\s*([A-Za-z]+)\s+(\d{4})", s)
    if not m or m.group(2) not in MONTHS:
        return None
    return dt.date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))


def parse_num(s: str) -> float | None:
    s = s.strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def fetch_westmetall(refresh: bool) -> dict[str, dict[dt.date, float]]:
    """回傳 {series: {date: value}}。"""
    out: dict[str, dict[dt.date, float]] = {s: {} for s, *_ in WM_SERIES}
    for year in range(HIST_START.year, TODAY.year + 1):
        # 歷史年度快取固定；當年度依抓取日命名，每天更新一次
        stamp = "" if year < TODAY.year else f"_{TODAY:%Y%m%d}"
        cache = RAW / f"westmetall_LME_Cu_cash_{year}{stamp}.html"
        html = read_or_fetch(
            cache,
            lambda y=year: http_get(WM_URL, {"action": "table", "field": "LME_Cu_cash", "year": y}, is_json=False),
            refresh,
        )
        n = 0
        for d_txt, cash_txt, m3_txt in WM_ROW.findall(html):
            d = parse_wm_date(d_txt)
            if d is None:
                continue
            for series, col_val in ((WM_SERIES[0][0], cash_txt), (WM_SERIES[1][0], m3_txt)):
                v = parse_num(col_val)
                if v is not None:
                    out[series][d] = v
            n += 1
        print(f"  westmetall {year}: {n} 列表格資料")
    return out


# ---------------------------------------------------------------- Yahoo
def fetch_yahoo(sym: str, refresh: bool) -> dict[dt.date, float]:
    p1 = int(dt.datetime(HIST_START.year, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    p2 = int(dt.datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=dt.timezone.utc).timestamp()) + 86400
    safe = re.sub(r"[^A-Za-z0-9]+", "_", sym)
    cache = RAW / f"yahoo_{safe}_{TODAY:%Y%m%d}.json"
    import json

    text = read_or_fetch(
        cache,
        lambda: json.dumps(http_get(YF_URL.format(sym=sym),
                                    {"period1": p1, "period2": p2, "interval": "1d"}, is_json=True)),
        refresh,
    )
    j = json.loads(text)
    res = j["chart"]["result"]
    if not res:
        raise RuntimeError(f"Yahoo 無資料 {sym}: {j['chart'].get('error')}")
    res = res[0]
    gmt = int(res["meta"].get("gmtoffset", 0))
    ts = res.get("timestamp") or []
    closes = res["indicators"]["quote"][0].get("close") or []
    out: dict[dt.date, float] = {}
    for t, c in zip(ts, closes):
        if c is None:
            continue
        d = (dt.datetime.fromtimestamp(t, dt.timezone.utc) + dt.timedelta(seconds=gmt)).date()
        if d >= TODAY:  # 當日尚未收盤的 bar 不納入
            continue
        out[d] = float(c)
    return out


# ---------------------------------------------------------------- CSV 讀寫
def load_existing() -> dict[tuple[str, str], tuple[str, str]]:
    """{(date, series): (value, unit, ...)} 目前 CSV 內容。"""
    rows: dict[tuple[str, str], tuple[str, str]] = {}
    if OUT_CSV.exists():
        with OUT_CSV.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                rows[(r["date"], r["series"])] = (r["value"], r["unit"])
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=lambda s: dt.date.fromisoformat(s), default=HIST_START,
                    help="只寫入此日期（含）之後的資料")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取重新請求")
    args = ap.parse_args()
    RAW.mkdir(exist_ok=True)

    print("抓取 Westmetall（LME 銅）…")
    base: dict[str, dict[dt.date, float]] = fetch_westmetall(args.refresh)
    units: dict[str, str] = {s: u for s, _, _, u in WM_SERIES}
    names: dict[str, str] = {s: n for s, _, n, _ in WM_SERIES}
    methods: dict[str, str] = {s: "網頁表格解析" for s, *_ in WM_SERIES}
    sources: dict[str, str] = {s: WM_URL + "?action=table&field=LME_Cu_cash&year=<YYYY>" for s, *_ in WM_SERIES}

    print("抓取 Yahoo Finance…")
    for series, sym, name, unit, _note in YF_SERIES:
        base[series] = fetch_yahoo(sym, args.refresh)
        units[series] = unit
        names[series] = name
        methods[series] = "Yahoo Finance chart v8 API"
        sources[series] = YF_URL.format(sym=sym)
        print(f"  {series} ({sym}): {len(base[series])} 日")

    # 合併：既有列先載入，新抓到的覆蓋同鍵值；衍生列每次重算
    merged = load_existing()
    for k in [k for k in merged if k[1] in DERIVED]:
        del merged[k]
    for series, data in base.items():
        for d, v in data.items():
            if d >= args.start:
                merged[(d.isoformat(), series)] = (repr(round(v, 6)), units[series])

    # 衍生數列（只使用同日兩邊都有值的日期）
    def by_series(name: str) -> dict[str, float]:
        return {d: float(v) for (d, s), (v, _u) in merged.items() if s == name}

    lme = by_series("lme_cu_cash_d")
    front = by_series("comex_cu_front_d")
    hgz26 = by_series("comex_cu_hgz26_d")
    hgz27 = by_series("comex_cu_hgz27_d")
    gold = by_series("gold_fut_d")
    silver = by_series("silver_fut_d")

    derived_vals: dict[str, dict[str, float]] = {k: {} for k in DERIVED}
    for d in set(hgz26) & set(hgz27):
        derived_vals["comex_cu_term_spread_d"][d] = hgz26[d] - hgz27[d]
    for d in set(front) & set(lme):
        derived_vals["comex_lme_spread_d"][d] = front[d] * LB_PER_TONNE - lme[d]
    for d in set(gold) & set(silver):
        if silver[d] != 0:
            derived_vals["gold_silver_ratio_d"][d] = gold[d] / silver[d]
    for series, vals in derived_vals.items():
        units[series] = DERIVED[series][1]
        names[series] = DERIVED[series][0]
        methods[series] = "衍生"
        for d, v in vals.items():
            if dt.date.fromisoformat(d) >= args.start:
                merged[(d, series)] = (repr(round(v, 6)), units[series])

    # 寫 CSV（依 series、date 升冪）
    all_series = sorted({s for _, s in merged})
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        for s in all_series:
            for (d, ss) in sorted(k for k in merged if k[1] == s):
                v, u = merged[(d, ss)]
                w.writerow([d, ss, v, u])

    # 目錄
    freq_map = {s: "日" for s in all_series}
    cat_meta = {
        "lme_cu_cash_d": ("每交易日；Westmetall 彙整，延遲通常為當日或次一交易日（未逐一驗證）", "Westmetall (LME 結算價)", WM_URL),
        "lme_cu_3m_d": ("每交易日；同上", "Westmetall (LME 結算價)", WM_URL),
    }
    with CAT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "name_zh", "unit", "frequency", "source_org", "source_url",
                    "method", "first_date", "last_date", "publish_note"])
        for s in all_series:
            ds = sorted(d for d, ss in merged if ss == s)
            if s in cat_meta:
                note, org, url = cat_meta[s]
            elif s in DERIVED:
                note, org, url = "由同日來源數列計算，公布時間取決於來源", "衍生", ""
            else:
                note = "交易日收盤後；Yahoo 為第三方彙整，非交易所官方公布"
                org = "Yahoo Finance"
                url = sources.get(s, "")
            w.writerow([s, names[s], units[s], freq_map[s], org, url, methods[s],
                        ds[0] if ds else "", ds[-1] if ds else "", note])

    # 摘要
    print("\n=== 結果 ===")
    for s in all_series:
        rows = sorted((d, v) for (d, ss), (v, _u) in merged.items() if ss == s)
        print(f"{s:26s} 列數={len(rows):5d} 起={rows[0][0]} 迄={rows[-1][0]} 最新={rows[-1][1]}")
    print(f"總列數={len(merged)} → {OUT_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
