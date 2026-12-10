# -*- coding: utf-8 -*-
"""r4 權重龍頭風向標、市場基準與月度 OPEX 事件日曆 抓取程式。

用法（在任務資料夾執行，Python 用專案 venv，並設 PYTHONUTF8=1）：
    PYTHONUTF8=1 C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py
    PYTHONUTF8=1 C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py --start 2026-01-01
    PYTHONUTF8=1 C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py --refresh

數列來源：
- Yahoo Finance Chart API（與專案 get_yfinance_series.py 相同端點格式）：
  https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&period1=0&period2=<now>
  - NVDA  -> yf_nvda_close（indicators.quote[0].close，拆分調整、未含配息調整）
          -> yf_nvda_adjclose（indicators.adjclose，拆分與配息皆調整；口徑不同所以另存一列數列）
  - ^GSPC -> yf_spx_close、yf_spx_adjclose
- 日期口徑：Yahoo 時間戳（UTC epoch）轉為美東 America/New_York 的日期，即美股交易日。

事件來源（events_r4.csv）：
- 不需網路。依 OCC 月度標準選擇權到期規則產生：每月第三個週五；若該日為美股休市日，
  依 OCC 規則提前至前一個交易日（通常為週四）。休市日依 NYSE 規則計算（見 nyse_holidays）。
- 2015-01-01 至 2027-12-31 全部列出。
- 驗證：若 Yahoo NVDA 交易日資料涵蓋該期間，會逐月核對「規則算出的到期日」是否為交易日，
  以及「未調整的第三週五」是否確實不是交易日；不一致會印出警告。
- 已知案例強制斷言：2019-04-18、2022-04-14、2025-04-17（Good Friday 提前）、2026-06-18（Juneteenth 提前）。

輸出（任務資料夾）：
- series_r4.csv      長格式 date,series,value,unit（主鍵 date+series；合併寫入，不刪既有列）
- series_catalog.csv 數列目錄
- events_r4.csv      date,event,detail,source_url
- raw/yf_<TAG>.json  Yahoo 原始回應快取（重跑時優先讀快取；--refresh 才重抓）
"""

import argparse
import csv
import json
import sys
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

TASK_DIR = Path(__file__).resolve().parent
RAW_DIR = TASK_DIR / "raw"
SERIES_CSV = TASK_DIR / "series_r4.csv"
CATALOG_CSV = TASK_DIR / "series_catalog.csv"
EVENTS_CSV = TASK_DIR / "events_r4.csv"

NY = ZoneInfo("America/New_York")
HDRS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
REQ_INTERVAL_SEC = 0.5
YF_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YF_CHART_PAGE = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol_q}?interval=1d&period1=0"
OCC_URL = "https://www.theocc.com/"

EVENT_START = date(2015, 1, 1)
EVENT_END = date(2027, 12, 31)

# (Yahoo symbol, 快取檔名用 TAG, series 前綴, 中文名, 單位)
YF_SOURCES = [
    ("NVDA", "NVDA", "yf_nvda", "NVIDIA 股價（Yahoo 日線，拆分調整）", "usd"),
    ("^GSPC", "GSPC", "yf_spx", "S&P 500 指數（Yahoo 日線）", "index_pts"),
]
# 每個來源輸出的兩種口徑：後綴 -> 中文說明
YF_FIELDS = [
    ("close", "收盤價（indicators.quote.close）"),
    ("adjclose", "調整後收盤價（indicators.adjclose）"),
]

_last_request_ts = 0.0


def _throttle():
    global _last_request_ts
    wait = REQ_INTERVAL_SEC - (time.time() - _last_request_ts)
    if wait > 0:
        time.sleep(wait)
    _last_request_ts = time.time()


def _yf_request(symbol: str) -> str:
    """向 Yahoo Chart API 取回原始 JSON 文字（含 timeout、重試）。"""
    url = YF_CHART_URL.format(symbol=urllib.parse.quote(symbol, safe=""))
    params = {"interval": "1d", "period1": 0, "period2": int(time.time())}
    last_err = None
    for attempt in range(1, 4):
        try:
            _throttle()
            r = requests.get(url, params=params, headers=HDRS, timeout=60)
            r.raise_for_status()
            return r.text
        except Exception as e:  # noqa: BLE001 - 重試後仍失敗才往外拋
            last_err = e
            print(f"  [warn] {symbol} 第 {attempt} 次請求失敗：{e}", file=sys.stderr)
            time.sleep(2 * attempt)
    raise RuntimeError(f"Yahoo {symbol} 抓取失敗：{last_err}")


def load_yf_payload(symbol: str, tag: str, refresh: bool) -> dict:
    """讀 raw/ 快取；沒有或 --refresh 才重抓，並把原始回應存回 raw/。"""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache = RAW_DIR / f"yf_{tag}.json"
    if cache.exists() and not refresh:
        text = cache.read_text(encoding="utf-8")
        print(f"[{symbol}] 使用快取 {cache.name}")
    else:
        text = _yf_request(symbol)
        cache.write_text(text, encoding="utf-8")
        print(f"[{symbol}] 已抓取並寫入 {cache.name}（{len(text)} bytes）")
    return json.loads(text)


def parse_yf_chart(payload: dict, symbol: str) -> dict:
    """回傳 {'meta': meta, 'close': {date: float}, 'adjclose': {date: float}}，日期為美東交易日。"""
    results = payload.get("chart", {}).get("result")
    if not results:
        err = payload.get("chart", {}).get("error")
        raise RuntimeError(f"Yahoo {symbol} 無資料：{err}")
    res = results[0]
    meta = res.get("meta", {})
    tz_name = meta.get("exchangeTimezoneName")
    if tz_name != "America/New_York":
        raise RuntimeError(f"Yahoo {symbol} 交易所時區為 {tz_name}，與預期 America/New_York 不符")

    ts = res.get("timestamp") or []
    ind = res.get("indicators", {})
    closes = (ind.get("quote") or [{}])[0].get("close") or []
    adj_block = ind.get("adjclose") or [{}]
    adjs = adj_block[0].get("adjclose") or []

    out = {"meta": meta, "close": {}, "adjclose": {}}
    dup = 0
    for i, t in enumerate(ts):
        # 以美東時區轉換日期，避免 UTC 換算造成跨日偏移
        d = datetime.fromtimestamp(t, tz=timezone.utc).astimezone(NY).date().isoformat()
        for field, arr in (("close", closes), ("adjclose", adjs)):
            v = arr[i] if i < len(arr) else None
            if v is None:
                continue
            if d in out[field]:
                dup += 1
            out[field][d] = float(v)
    if dup:
        print(f"  [warn] {symbol} 有 {dup} 筆重複交易日（已保留後者）", file=sys.stderr)
    return out


# ---------- 數列 CSV（合併寫入） ----------

def load_series_csv() -> dict:
    """{(date, series): (value_str, unit)}；沒有檔案回傳空 dict。"""
    rows = {}
    if SERIES_CSV.exists():
        with SERIES_CSV.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                rows[(r["date"], r["series"])] = (r["value"], r["unit"])
    return rows


def write_series_csv(rows: dict):
    ordered = sorted(rows.items(), key=lambda kv: (kv[0][1], kv[0][0]))
    tmp = SERIES_CSV.with_name(SERIES_CSV.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        for (d, s), (v, u) in ordered:
            w.writerow([d, s, v, u])
    tmp.replace(SERIES_CSV)


def merge_series(rows: dict, series: str, unit: str, points: dict, start: str | None) -> int:
    """把 points {date: float} 合併進 rows；新值覆蓋同主鍵，不刪既有列。回傳寫入筆數。"""
    n = 0
    for d, v in sorted(points.items()):
        if start and d < start:
            continue
        # Yahoo 的 adjclose 在不同請求之間有約 1e-5 的浮點雜訊（float32 等級），
        # 取 6 位有效數字可讓重跑結果穩定；close 原本即為整分價位，不受影響。
        rows[(d, series)] = (repr(float(f"{float(v):.6g}")), unit)
        n += 1
    return n


# 專案既有 S&P 500 pkl（title=sp500）。Yahoo ^GSPC 只回溯到 1970，此檔含更早歷史（1927 起）。
# 它是專案既有資料（歷史段來自先前的 M² 抓取，口徑與 Yahoo 不同），因此另存為獨立數列，不與 Yahoo 混合。
LEGACY_SPX_PKL = Path("C:/code/2025-12-05-MacroMicro-Data/data/series_2.pkl")
LEGACY_SPX_SERIES = "legacy_spx_close_pkl"


def read_legacy_spx() -> dict:
    """只讀專案既有 pkl，回傳 {date: float}；檔案不存在則回傳空 dict。"""
    if not LEGACY_SPX_PKL.exists():
        print(f"  [warn] 找不到 {LEGACY_SPX_PKL}，略過 {LEGACY_SPX_SERIES}", file=sys.stderr)
        return {}
    import pickle  # 僅讀取本機既有 pkl

    with LEGACY_SPX_PKL.open("rb") as f:
        obj = pickle.load(f)
    out = {}
    for dt, v in obj["data"]:
        if v is None:
            continue
        out[dt.date().isoformat()] = float(v)
    return out


def write_catalog(rows: dict, info: list):
    """info: list of dict(series,name_zh,unit,source_url,method,publish_note)。"""
    spans = {}
    for (d, s) in rows:
        lo, hi = spans.get(s, (d, d))
        spans[s] = (min(lo, d), max(hi, d))
    with CATALOG_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "name_zh", "unit", "frequency", "source_org", "source_url",
                    "method", "first_date", "last_date", "publish_note"])
        for it in info:
            if it["series"] not in spans:
                continue
            lo, hi = spans[it["series"]]
            w.writerow([it["series"], it["name_zh"], it["unit"], "日頻（美股交易日）",
                        it["source_org"], it["source_url"], it["method"], lo, hi, it["publish_note"]])


# ---------- 休市日與 OPEX 事件 ----------

def _easter(y: int) -> date:
    """Anonymous Gregorian algorithm（西方復活節）。"""
    a = y % 19
    b, c = divmod(y, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return date(y, month, day + 1)


def _nth_weekday(y: int, m: int, weekday: int, n: int) -> date:
    first = date(y, m, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (n - 1))


def _last_weekday(y: int, m: int, weekday: int) -> date:
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def nyse_holidays(y: int) -> dict:
    """NYSE 整日休市日 {date: 名稱}。固定日假日遇週六提前至週五、遇週日延至週一（NYSE 規則）；
    元旦遇週六不提前至前一週五。未建模的臨時休市（如 2018-12-05、2012-10-29/30）不在此清單，
    會由 Yahoo 交易日核對時發現。"""
    h = {}

    def fixed(m: int, d: int, name: str, friday_if_sat: bool = True):
        d0 = date(y, m, d)
        if d0.weekday() == 5:
            if friday_if_sat:
                h[d0 - timedelta(days=1)] = name
        elif d0.weekday() == 6:
            h[d0 + timedelta(days=1)] = name
        else:
            h[d0] = name

    fixed(1, 1, "New Year's Day", friday_if_sat=False)
    h[_nth_weekday(y, 1, 0, 3)] = "Martin Luther King Jr. Day"
    h[_nth_weekday(y, 2, 0, 3)] = "Washington's Birthday (Presidents Day)"
    h[_easter(y) - timedelta(days=2)] = "Good Friday"
    h[_last_weekday(y, 5, 0)] = "Memorial Day"
    if y >= 2022:  # Juneteenth 自 2022 起為 NYSE 休市日
        fixed(6, 19, "Juneteenth")
    fixed(7, 4, "Independence Day")
    h[_nth_weekday(y, 9, 0, 1)] = "Labor Day"
    h[_nth_weekday(y, 11, 3, 4)] = "Thanksgiving Day"
    fixed(12, 25, "Christmas Day")
    return h


WEEKDAY_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WITCHING_MONTHS = {3, 6, 9, 12}


def opex_for_month(y: int, m: int, holidays: dict):
    """回傳 (實際到期日, detail 字串)。第三個週五；休市則往前一日找（OCC 規則）。"""
    first = date(y, m, 1)
    third_fri = first + timedelta(days=(4 - first.weekday()) % 7 + 14)
    d = third_fri
    reasons = []
    while d.weekday() >= 5 or d in holidays:
        if d in holidays:
            reasons.append(holidays[d])
        d -= timedelta(days=1)
    parts = []
    if m in WITCHING_MONTHS:
        parts.append("Quarterly Triple/Quadruple Witching")
    if d != third_fri:
        parts.append(f"Adjusted to {WEEKDAY_EN[d.weekday()]} due to {', '.join(reasons)}")
    if not parts:
        parts.append("Monthly standard expiration")
    return third_fri, d, "; ".join(parts)


def build_events() -> list:
    rows = []
    for y in range(EVENT_START.year, EVENT_END.year + 1):
        hol = nyse_holidays(y)
        for m in range(1, 13):
            third_fri, actual, detail = opex_for_month(y, m, hol)
            if EVENT_START <= actual <= EVENT_END:
                rows.append({"date": actual.isoformat(), "event": "us_monthly_opex",
                             "detail": detail, "source_url": OCC_URL,
                             "_third_fri": third_fri.isoformat()})
    return rows


def assert_known_cases():
    """規則的已知案例斷言：Good Friday 與 Juneteenth 提前。"""
    expect = {
        "2019-04-19": "2019-04-18",  # Good Friday
        "2022-04-15": "2022-04-14",  # Good Friday
        "2025-04-18": "2025-04-17",  # Good Friday
        "2026-06-19": "2026-06-18",  # Juneteenth
    }
    for raw, adj in expect.items():
        ry, rm = int(raw[:4]), int(raw[5:7])
        _, actual, _ = opex_for_month(ry, rm, nyse_holidays(ry))
        third = date.fromisoformat(raw)
        got_third = _third_friday_of(ry, rm)
        assert got_third == third, f"第三週五計算錯誤：{got_third} != {third}"
        assert actual.isoformat() == adj, f"{raw} 應提前為 {adj}，實際 {actual}"
    print("[check] 已知假日調整案例 4/4 通過：" + "、".join(f"{k}→{v}" for k, v in expect.items()))


def _third_friday_of(y: int, m: int) -> date:
    first = date(y, m, 1)
    return first + timedelta(days=(4 - first.weekday()) % 7 + 14)


def validate_events_against_trading_days(events: list, trading_days: set):
    """用 Yahoo NVDA 交易日核對事件日曆（只核對 Yahoo 涵蓋的期間）。"""
    if not trading_days:
        print("[check] 無 Yahoo 交易日資料，略過交易日核對")
        return
    lo, hi = min(trading_days), max(trading_days)
    iso_days = {d for d in trading_days}
    bad = []
    checked = 0
    for ev in events:
        third = date.fromisoformat(ev["_third_fri"])
        actual = date.fromisoformat(ev["date"])
        if not (date.fromisoformat(lo) <= third <= date.fromisoformat(hi)):
            continue
        checked += 1
        if actual.isoformat() not in iso_days:
            bad.append(f"{ev['date']} 規則到期日不是交易日")
        third_is_trading = third.isoformat() in iso_days
        adjusted = actual != third
        if adjusted and third_is_trading:
            bad.append(f"{ev['_third_fri']} 被判為休市但 Yahoo 有交易資料")
        if not adjusted and not third_is_trading:
            bad.append(f"{ev['_third_fri']} 未判為休市但 Yahoo 無交易資料")
    if bad:
        print(f"[check] 交易日核對有 {len(bad)} 項不一致（請見報告）：")
        for b in bad:
            print("   -", b)
    else:
        print(f"[check] 交易日核對 {checked} 個月全部一致（區間 {lo}～{hi}）")
    return bad


def write_events(events: list):
    with EVENTS_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "event", "detail", "source_url"])
        for ev in sorted(events, key=lambda e: e["date"]):
            w.writerow([ev["date"], ev["event"], ev["detail"], ev["source_url"]])


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser(description="r4 市場基準數列與 OPEX 事件日曆")
    ap.add_argument("--start", help="只處理此日期（含）之後的 Yahoo 資料，YYYY-MM-DD；預設全部歷史")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取，重新請求 Yahoo")
    args = ap.parse_args()
    if args.start:
        date.fromisoformat(args.start)  # 格式檢查

    rows = load_series_csv()
    catalog_info = []
    nvda_trading_days = set()

    for symbol, tag, prefix, name_zh, unit in YF_SOURCES:
        payload = load_yf_payload(symbol, tag, args.refresh)
        parsed = parse_yf_chart(payload, symbol)
        if symbol == "NVDA":
            nvda_trading_days = set(parsed["close"].keys())
        meta = parsed["meta"]
        print(f"[{symbol}] 時區={meta.get('exchangeTimezoneName')} 第一筆交易日資料="
              f"{min(parsed['close']) if parsed['close'] else '-'} 最後="
              f"{max(parsed['close']) if parsed['close'] else '-'}")
        for field, field_zh in YF_FIELDS:
            series = f"{prefix}_{field}"
            pts = parsed[field]
            if not pts:
                print(f"  [warn] {series} 無資料，略過", file=sys.stderr)
                continue
            n = merge_series(rows, series, unit, pts, args.start)
            write_series_csv(rows)  # 每個數列寫完即落盤
            latest_d = max(pts)
            print(f"  {series}: 寫入 {n} 列（最新 {latest_d} = {pts[latest_d]}）")
            catalog_info.append({
                "series": series,
                "name_zh": f"{name_zh}，{field_zh}",
                "unit": unit,
                "source_org": "Yahoo Finance",
                "source_url": YF_CHART_PAGE.format(symbol_q=urllib.parse.quote(symbol, safe="")),
                "method": "Yahoo Chart API",
                "publish_note": "Yahoo 日線於美股收盤後更新（時點不固定，通常當晚至隔日），"
                                "日期已換算為美東交易日；拆分或配息後 Yahoo 會回溯改寫歷史，"
                                "重跑時以新值覆蓋同日期。",
            })

    # 既有 pkl 的更早 S&P 500 歷史（獨立數列）
    legacy = read_legacy_spx()
    if legacy:
        n = merge_series(rows, LEGACY_SPX_SERIES, "index_pts", legacy, args.start)
        write_series_csv(rows)
        print(f"[legacy] {LEGACY_SPX_SERIES}: 寫入 {n} 列（{min(legacy)}～{max(legacy)}）")
        catalog_info.append({
            "series": LEGACY_SPX_SERIES,
            "name_zh": "S&P 500 指數（專案既有 data/series_2.pkl，title=sp500；含 Yahoo 前的更早歷史）",
            "unit": "index_pts",
            "source_org": "專案既有資料（本機 data/series_2.pkl）",
            "source_url": "C:/code/2025-12-05-MacroMicro-Data/data/series_2.pkl（本機檔）",
            "method": "本機 pkl 讀取",
            "publish_note": "本機既有檔，非 Yahoo 直接抓取；pkl 內含 1927 起的歷史段，並與 Yahoo 日線重疊。"
                            "不保證與 yf_spx_close 口徑一致，請以各自 series 分開使用。",
        })

    # 事件日曆
    assert_known_cases()
    events = build_events()
    validate_events_against_trading_days(events, nvda_trading_days)
    write_events(events)
    print(f"[events] us_monthly_opex 寫入 {len(events)} 列（{EVENT_START}～{EVENT_END}）")

    # 目錄與最終摘要
    write_catalog(rows, catalog_info)
    print("\n== 摘要 ==")
    by_series = {}
    for (d, s), _ in rows.items():
        by_series.setdefault(s, []).append(d)
    for s in sorted(by_series):
        ds = sorted(by_series[s])
        print(f"{s}: {len(ds)} 列，{ds[0]} ～ {ds[-1]}")
    print(f"series_r4.csv 總列數：{len(rows)}")
    print(f"events_r4.csv 總列數：{len(events)}")


if __name__ == "__main__":
    main()
