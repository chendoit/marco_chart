"""r1：CBOE 波動率、期限結構、偏度、離散度與相關性數列抓取。

用法（於任務資料夾內，或以絕對路徑執行）：
    C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py
    C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py --start 2026-01-01
    C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py --refresh

來源：
- 主要：CBOE 公開 CDN 歷史 JSON（cdn-api.cboe.com，需瀏覽器 User-Agent 與 Referer，
  否則 Cloudflare 回 403；cdn.cboe.com 會 307 轉址到 cdn-api）。
- 備援（僅 CBOE 失敗時）：Yahoo Finance Chart API（^DSPX、^VIXEQ）。

輸出：
- series_r1.csv：長格式，欄位 date,series,value,unit，主鍵 (date, series) 不重複。
- series_catalog.csv：每個 series 的中文名、單位、來源、取得方式、日期範圍。
- raw/：來源原始回應快取（cboe_<SYM>.json、yahoo_<SYM>.json），重跑時優先讀快取，--refresh 才重抓。

合併寫入：既有 CSV 的列不會被刪除；同一 (date, series) 以本次抓到的值覆蓋。
"""

import argparse
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW_DIR = HERE / "raw"
OUT_CSV = HERE / "series_r1.csv"
CATALOG_CSV = HERE / "series_catalog.csv"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
CBOE_URL = "https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_{sym}.json"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=max&interval=1d"
TIMEOUT = 60
SLEEP_BETWEEN_REQUESTS = 0.5

# (series, CBOE 代碼, Yahoo 備援代碼或 None, 中文名, 單位)
BASE_SERIES = [
    ("cboe_vix", "VIX", None, "30天基準 VIX", "index_pts"),
    ("cboe_vix9d", "VIX9D", None, "9天超短端 VIX9D", "index_pts"),
    ("cboe_vix3m", "VIX3M", None, "3個月 VIX3M（舊稱 VXV）", "index_pts"),
    ("cboe_vvix", "VVIX", None, "VVIX 波動率的波動率", "index_pts"),
    ("cboe_skew", "SKEW", None, "CBOE SKEW 偏度指數", "index_pts"),
    ("cboe_dspx", "DSPX", "^DSPX", "DSPX 官方離散度指數", "index_pts"),
    ("cboe_cor1m", "COR1M", None, "COR1M 1個月隱含相關性指數", "index_pts"),
    ("cboe_vixeq", "VIXEQ", "^VIXEQ", "VIXEQ 個股波動率指數", "index_pts"),
]

# (series, 分子 series, 分母 series, 中文名, 單位)
DERIVED_SERIES = [
    ("cboe_vix_vix3m_ratio", "cboe_vix", "cboe_vix3m", "VIX / VIX3M 期限結構倒掛比率", "ratio"),
    ("cboe_vix9d_vix_ratio", "cboe_vix9d", "cboe_vix", "VIX9D / VIX 短端爆發斜率", "ratio"),
    ("cboe_vixeq_vix_ratio", "cboe_vixeq", "cboe_vix", "VIXEQ / VIX 比值", "ratio"),
]

PUBLISH_NOTE = {
    "cboe_dspx": "CBOE 日頻，資料日期為交易日；本次實測 CDN 最新列與檔案時戳見 report.md。",
    "cboe_vixeq": "CBOE 日頻，資料日期為交易日；本次實測 CDN 最新列與檔案時戳見 report.md。",
}
DEFAULT_PUBLISH_NOTE = "CBOE 日頻，資料日期為交易日；CDN 歷史檔收盤後更新，延遲見 report.md。"

CSV_FIELDS = ["date", "series", "value", "unit"]


def http_get(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json,text/plain,*/*",
            "Referer": "https://www.cboe.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def load_or_fetch(cache_name: str, url: str, refresh: bool) -> bytes:
    """回傳原始位元組；優先讀 raw/ 快取，refresh 或無快取才請求。"""
    RAW_DIR.mkdir(exist_ok=True)
    path = RAW_DIR / cache_name
    if path.exists() and not refresh:
        return path.read_bytes()
    body = http_get(url)
    path.write_bytes(body)
    time.sleep(SLEEP_BETWEEN_REQUESTS)
    return body


def parse_cboe(body: bytes) -> dict:
    """CBOE JSON → {date: close 字串}。close 為 null 或空字串者略過。"""
    doc = json.loads(body.decode("utf-8"))
    out = {}
    for item in doc.get("data", []):
        close = item.get("close")
        if close is None or str(close).strip() == "":
            continue
        out[item["date"]] = str(float(close))
    return out


def parse_yahoo(body: bytes) -> dict:
    """Yahoo Chart JSON → {date: close 字串}。日期取 UTC 日期（日線時戳位於當日）。"""
    doc = json.loads(body.decode("utf-8"))
    res = doc["chart"]["result"][0]
    ts = res.get("timestamp") or []
    closes = res["indicators"]["quote"][0].get("close") or []
    out = {}
    for t, c in zip(ts, closes):
        if c is None:
            continue
        d = datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d")
        out[d] = str(float(c))
    return out


def fmt_base(v: str) -> str:
    """基礎數列保留來源精度（去除尾端多餘 0）。"""
    s = f"{float(v):.6f}".rstrip("0").rstrip(".")
    return s


def load_existing_csv() -> dict:
    """既有 CSV → {(date, series): (value, unit)}。"""
    rows = {}
    if not OUT_CSV.exists():
        return rows
    with OUT_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows[(r["date"], r["series"])] = (r["value"], r["unit"])
    return rows


def load_existing_catalog() -> dict:
    if not CATALOG_CSV.exists():
        return {}
    with CATALOG_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        return {r["series"]: r for r in csv.DictReader(f)}


def write_csv_atomic(path: Path, fields, rows):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    os.replace(tmp, path)


def write_series_csv(store: dict):
    """store: {(date, series): (value, unit)}；依 series 再依 date 升冪寫出。"""
    rows = [
        {"date": d, "series": s, "value": v, "unit": u}
        for (d, s), (v, u) in sorted(store.items(), key=lambda kv: (kv[0][1], kv[0][0]))
    ]
    write_csv_atomic(OUT_CSV, CSV_FIELDS, rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default=None, help="只處理此日期（含）之後的資料，YYYY-MM-DD")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取，重新請求")
    args = ap.parse_args()

    start = args.start or None
    if start:
        datetime.strptime(start, "%Y-%m-%d")  # 格式檢查

    store = load_existing_csv()
    catalog_old = load_existing_catalog()
    meta = {}  # series -> {"method", "url", "source_org", "source_url", "timestamp"}
    base_values = {}  # series -> {date: value_str}（本次抓到的，供衍生計算用）

    # 1) 基礎數列
    for series, sym, yahoo_sym, name_zh, unit in BASE_SERIES:
        cboe_url = CBOE_URL.format(sym=sym)
        values = None
        try:
            body = load_or_fetch(f"cboe_{sym}.json", cboe_url, args.refresh)
            values = parse_cboe(body)
            doc_ts = json.loads(body.decode("utf-8")).get("timestamp", "")
            meta[series] = {
                "method": "CBOE CDN JSON",
                "source_org": "Cboe Global Markets",
                "source_url": cboe_url,
                "timestamp": doc_ts,
                "raw": f"raw/cboe_{sym}.json",
            }
        except Exception as e:  # noqa: BLE001
            print(f"[WARN] {series}: CBOE 取得失敗 ({e})", file=sys.stderr)
            if yahoo_sym:
                try:
                    y_url = YAHOO_URL.format(sym=urllib.parse.quote(yahoo_sym))
                    body = load_or_fetch(f"yahoo_{sym}.json", y_url, args.refresh)
                    values = parse_yahoo(body)
                    meta[series] = {
                        "method": "Yahoo Chart API（CBOE 備援）",
                        "source_org": "Yahoo Finance（來源指數：Cboe）",
                        "source_url": y_url,
                        "timestamp": "",
                        "raw": f"raw/yahoo_{sym}.json",
                    }
                except Exception as e2:  # noqa: BLE001
                    print(f"[WARN] {series}: Yahoo 備援也失敗 ({e2})", file=sys.stderr)
            if values is None:
                print(f"[SKIP] {series}: 本次無資料，保留既有列", file=sys.stderr)
                continue

        if start:
            values = {d: v for d, v in values.items() if d >= start}
        base_values[series] = values
        for d, v in values.items():
            store[(d, series)] = (fmt_base(v), unit)
        write_series_csv(store)  # 每個數列抓完即寫出，中途中斷也保留已抓到的資料

    # 2) 衍生比率：同一交易日、分子與分母皆有值且分母 > 0
    def base_lookup(series):
        if series in base_values:
            return base_values[series]
        # 本次未抓到的基礎數列：從既有 CSV 讀回
        return {d: v for (d, s), (v, _u) in store.items() if s == series}

    for series, num, den, name_zh, unit in DERIVED_SERIES:
        n_vals = base_lookup(num)
        d_vals = base_lookup(den)
        if not n_vals or not d_vals:
            print(f"[SKIP] {series}: 分子或分母無資料", file=sys.stderr)
            continue
        count = 0
        for d in sorted(set(n_vals) & set(d_vals)):
            denom = float(d_vals[d])
            if denom <= 0:
                continue
            ratio = round(float(n_vals[d]) / denom, 4)
            store[(d, series)] = (f"{ratio:.4f}", unit)
            count += 1
        meta[series] = {
            "method": "衍生",
            "source_org": "本專案計算（" + f"{num} / {den}" + "）",
            "source_url": "",
            "timestamp": "",
            "raw": "",
        }
        print(f"[DERIVED] {series}: {count} 列（{num} / {den}）")

    write_series_csv(store)

    # 3) 目錄
    by_series = {}
    for (d, s), (v, u) in store.items():
        info = by_series.setdefault(s, {"unit": u, "first": d, "last": d, "n": 0})
        info["n"] += 1
        info["first"] = min(info["first"], d)
        info["last"] = max(info["last"], d)

    names = {s: n for s, _sym, _y, n, _u in BASE_SERIES}
    names.update({s: n for s, _n, _d, n, _u in DERIVED_SERIES})
    cat_rows = []
    for series in sorted(by_series):
        info = by_series[series]
        m = meta.get(series)
        old = catalog_old.get(series, {})
        if m:
            method = m["method"]
            source_org = m["source_org"]
            source_url = m["source_url"]
        else:
            method = old.get("method", "")
            source_org = old.get("source_org", "")
            source_url = old.get("source_url", "")
        if series in names and method == "衍生":
            note = "由同交易日的兩個基礎數列相除得出，無獨立公布時間。"
        else:
            note = PUBLISH_NOTE.get(series, DEFAULT_PUBLISH_NOTE)
        cat_rows.append({
            "series": series,
            "name_zh": names.get(series, old.get("name_zh", series)),
            "unit": info["unit"],
            "frequency": "daily",
            "source_org": source_org,
            "source_url": source_url,
            "method": method,
            "first_date": info["first"],
            "last_date": info["last"],
            "publish_note": note,
        })
    write_csv_atomic(
        CATALOG_CSV,
        ["series", "name_zh", "unit", "frequency", "source_org", "source_url",
         "method", "first_date", "last_date", "publish_note"],
        cat_rows,
    )

    # 4) 摘要
    print(f"\n寫出 {OUT_CSV.name}：共 {len(store)} 列")
    for series in sorted(by_series):
        info = by_series[series]
        print(f"  {series:24s} n={info['n']:6d}  {info['first']} ~ {info['last']}")


if __name__ == "__main__":
    main()
