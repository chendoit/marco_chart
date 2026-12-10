# -*- coding: utf-8 -*-
"""任務 d3：新台幣匯率與資金流資料抓取。

用法：
  venv\\Scripts\\python.exe fetch.py [--start YYYY-MM-DD] [--refresh]

  --start    只輸出此日期（含）之後的資料列；預設輸出來源所有歷史。
  --refresh  忽略 raw/ 快取，重新請求所有來源。

來源（詳見 report.md）：
  1. usdtwd.csv         中央銀行「新臺幣對美元銀行間成交之收盤匯率」(資料來源：台北外匯經紀)
  2. usdtwd_intl.csv    Yahoo Finance TWD=X（國際報價，UTC 日線）
  3. fx_reserves.csv    中央銀行 OpenData WebF3.csv（data.gov.tw 資料集 6025「外匯存底」）
  4. foreign_flows.csv  金管會證期局 stat.fsc.gov.tw 資料集 104007（累積匯入淨額）
                        + 中央銀行 OpenData BPK2Q01.csv（國際收支-證券投資，季）
  5. twd_forwards.csv   中央銀行統計資料庫 EG55D01（美元兌新台幣遠期匯率，依期間）
"""
import argparse
import csv
import datetime as dt
import html
import io
import json
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
UA = {"User-Agent": "Mozilla/5.0 (compatible; research-data-fetch/1.0)"}
TIMEOUT = 90
SLEEP = 0.6  # 請求間隔（秒），避免爆量請求

CBC_LIST_CLOSE = "https://www.cbc.gov.tw/tw/lp-2151-1.html"   # 收盤匯率：各年度列表
CBC_LATEST_CLOSE = "https://www.cbc.gov.tw/tw/lp-645-1.html"  # 收盤匯率：最新日資料（今年迄今）
CBC_STAT_HOME = "https://cpx.cbc.gov.tw/Tree/TreeSelect"
CBC_API = "https://cpx.cbc.gov.tw/api/dataapi/Get?FileName={}"
CBC_RESERVES_CSV = "https://www.cbc.gov.tw/public/data/OpenData/WebF3.csv"
CBC_BOP_SEC_CSV = "https://www.cbc.gov.tw/public/data/OpenData/經研處/BPK2Q01.csv"
FSC_104007_CSV = "https://stat.fsc.gov.tw/api/v1/public/datasets/104007/export"
YAHOO_TWDX = ("https://query1.finance.yahoo.com/v8/finance/chart/TWD=X"
              "?period1={p1}&period2={p2}&interval=1d&events=history")

PRICE_COLS = ["date", "open", "high", "low", "close", "volume_usd"]


# ----------------------------------------------------------------- 共用工具
def cache_path(name: str) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    return RAW / name


def fetch(name: str, url: str, refresh: bool, session=None, binary=True):
    """取得 url 內容；結果快取到 raw/<name>，refresh=True 時重抓。"""
    p = cache_path(name)
    if p.exists() and not refresh:
        return p.read_bytes() if binary else p.read_text(encoding="utf-8")
    s = session or requests
    r = s.get(url, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    content = r.content
    p.write_bytes(content)
    time.sleep(SLEEP)
    return content if binary else content.decode("utf-8", errors="replace")


def cbc_session():
    """CBC 統計資料庫需先取得 session cookie（否則 API 可能拒絕）。"""
    s = requests.Session()
    s.headers.update(UA)
    s.get(CBC_STAT_HOME, timeout=TIMEOUT)
    time.sleep(SLEEP)
    return s


def strip_tags(s: str) -> str:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", "", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def in_range(date_str: str, start: str | None) -> bool:
    return start is None or date_str >= start


def month_end(y: int, m: int) -> str:
    nxt = dt.date(y + (m == 12), (m % 12) + 1, 1)
    return (nxt - dt.timedelta(days=1)).isoformat()


# ------------------------------------------------- 1. 台北外匯市場收盤匯率
def parse_close_table(page_html: str):
    """解析 CBC 收盤匯率頁面的表格：日期 | 數值 成對排列。"""
    out = []
    for cell in re.findall(r"<td[^>]*>(.*?)</td>", page_html, flags=re.S | re.I):
        out.append(strip_tags(cell))
    rows = []
    i = 0
    while i < len(out) - 1:
        m = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", out[i])
        if m:
            v = out[i + 1].replace(",", "")
            d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            if re.fullmatch(r"\d+(\.\d+)?", v):
                rows.append((d, float(v)))
            i += 2
        else:
            i += 1
    return rows


def close_year_links(list_html: str):
    """從年度列表頁取出 '○○年 新臺幣對美元銀行間成交之收盤匯率 ─日資料' 連結。"""
    links = []
    for href, text in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', list_html, flags=re.S):
        t = strip_tags(text)
        if "收盤匯率" in t and "日資料" in t and re.match(r"\d{4}年", t):
            url = href if href.startswith("http") else "https://www.cbc.gov.tw" + (
                href if href.startswith("/") else "/tw/" + href)
            links.append((t[:4], url))
    return sorted(set(links))


def build_usdtwd(refresh, start):
    list_html = fetch("close_list.html", CBC_LIST_CLOSE, refresh, binary=False)
    links = close_year_links(list_html)
    if not links:
        raise RuntimeError("找不到收盤匯率年度連結，頁面結構可能已變更")
    rows = {}
    for year, url in links:
        page = fetch(f"close_{year}.html", url, refresh, binary=False)
        for d, v in parse_close_table(page):
            rows[d] = v
        print(f"  收盤匯率 {year}: 累計 {len(rows)} 日", flush=True)
    latest = fetch("close_latest.html", CBC_LATEST_CLOSE, refresh, binary=False)
    for d, v in parse_close_table(latest):
        rows[d] = v
    print(f"  收盤匯率 最新頁合併後: 累計 {len(rows)} 日", flush=True)
    out = [(d, "", "", "", f"{rows[d]:.3f}", "") for d in sorted(rows) if in_range(d, start)]
    return write_csv_fixed(HERE / "usdtwd.csv", PRICE_COLS, out)


def write_csv_fixed(path: Path, header, rows):
    rows = sorted(rows, key=lambda r: r[0])
    keys = [r[0] for r in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{path.name} 主鍵 date 重複")
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return len(rows)


# ------------------------------------------------------ 2. 國際報價（Yahoo）
def build_usdtwd_intl(refresh, start):
    p2 = int(time.time()) + 86400
    url = YAHOO_TWDX.format(p1=946684800, p2=p2)  # 2000-01-01 起
    raw = fetch("yahoo_TWDX.json", url, refresh)
    j = json.loads(raw)
    res = j["chart"]["result"][0]
    ts = res.get("timestamp", [])
    q = res["indicators"]["quote"][0]
    out = []
    for k, t in enumerate(ts):
        d = dt.datetime.fromtimestamp(t, tz=dt.timezone.utc).date().isoformat()
        if not in_range(d, start):
            continue

        def g(name):
            arr = q.get(name) or []
            v = arr[k] if k < len(arr) else None
            return "" if v is None else f"{v:.4f}"

        if not g("close"):  # 來源該日無收盤報價（Yahoo 缺值），不列入
            continue
        vol = (q.get("volume") or [None] * len(ts))[k]
        vol_s = "" if (vol is None or vol == 0) else str(int(vol))  # 0 = 來源無成交量，留空
        out.append((d, g("open"), g("high"), g("low"), g("close"), vol_s))
    # 去重（同一 UTC 日理論上只有一筆）
    seen = {}
    for r in out:
        seen[r[0]] = r
    return write_csv_fixed(HERE / "usdtwd_intl.csv", PRICE_COLS, list(seen.values()))


# ------------------------------------------------------------ 3. 外匯存底
def build_reserves(refresh, start):
    raw = fetch("cbc_opendata_WebF3.csv", CBC_RESERVES_CSV, refresh)
    text = raw.decode("utf-8-sig", errors="replace")
    rows = []
    for rec in csv.DictReader(io.StringIO(text)):
        ym = rec["日期"].strip()
        m = re.fullmatch(r"(\d{4})\.(\d{1,2})", ym)
        if not m:
            continue
        mon = int(m.group(2))
        # 來源以數值格式輸出，十月被寫成 "YYYY.1"（尾零遺失）；原始列位置已確認位於 11 月與 9 月之間
        if ym.endswith(".1"):
            mon = 10
        d = month_end(int(m.group(1)), mon)
        v = rec["金額"].strip()
        if not in_range(d, start):
            continue
        # 來源 OpenData 欄位定義為 BillionUSD（十億美元）；596.44 = 5,964.4 億美元，與央行新聞稿相符
        rows.append((d, v if re.fullmatch(r"-?\d+(\.\d+)?", v) else "", "十億美元"))
    return write_csv_fixed(HERE / "fx_reserves.csv", ["date", "fx_reserves_usd", "unit"], rows)


# ------------------------------------------------------------ 4. 外資資金流
def build_foreign_flows(refresh, start):
    rows = []
    # 4a. 金管會證期局：累積匯入淨額（月）
    raw = fetch("fsc_104007.csv", FSC_104007_CSV, refresh).decode("utf-8-sig", errors="replace")
    keep = {
        "合計數_總累積匯入淨額_億美元": "證期局_合計_累積匯入淨額",
        "境外外國機構投資人及陸資_累積匯入淨額_億美元": "證期局_境外外國機構投資人及陸資_累積匯入淨額",
        "境外華僑及外國自然人_累積匯入淨額_億美元": "證期局_境外華僑及外國自然人_累積匯入淨額",
    }
    for rec in csv.DictReader(io.StringIO(raw)):
        ym = rec["年月"].strip()
        d = month_end(int(ym[:4]), int(ym[4:6]))
        for col, series in keep.items():
            v = rec[col].strip()
            if in_range(d, start) and v:
                rows.append((d, series, v, "億美元"))
    # 4b. 中央銀行 國際收支：證券投資（季，美金百萬元）
    raw2 = fetch("cbc_BPK2Q01.csv", CBC_BOP_SEC_CSV, refresh).decode("utf-8-sig", errors="replace")
    bop_keep = {
        "證券投資-淨額": "央行BOP_證券投資_淨額",
        "證券投資-資產": "央行BOP_證券投資_資產",
        "證券投資-負債": "央行BOP_證券投資_負債",
    }
    for rec in csv.DictReader(io.StringIO(raw2)):
        q = rec["期間"].strip()
        m = re.fullmatch(r"(\d{4})Q([1-4])", q)
        if not m:
            continue
        mon = int(m.group(2)) * 3
        d = month_end(int(m.group(1)), mon)
        for col, series in bop_keep.items():
            v = rec[col].strip()
            if v in ("", "-"):  # CBC 以「─/-」表示無數值，不補值
                continue
            if in_range(d, start):
                rows.append((d, series, v, "美金百萬元"))
    return write_csv_keyed(HERE / "foreign_flows.csv", ["date", "series", "value", "unit"], rows,
                           key_idx=(0, 1), sort_key=lambda r: (r[0], r[1]))


def write_csv_keyed(path: Path, header, rows, key_idx, sort_key):
    """key_idx：主鍵欄位在 rows 中的索引；sort_key：排序函式。主鍵重複即報錯。"""
    rows = sorted(rows, key=sort_key)
    keys = [tuple(r[i] for i in key_idx) for r in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{path.name} 主鍵 {header[:len(key_idx)]} 重複")
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return len(rows)


# ------------------------------------------------------- 5. 新台幣遠期匯率
def build_forwards(refresh, start, session):
    raw = fetch("cbc_api_EG55D01.json", CBC_API.format("EG55D01"), refresh, session=session)
    j = json.loads(raw)
    structure = j["data"]["structure"]
    tenors = [x["data"] for x in structure["Table1"]]
    sides = [x["data"] for x in structure["Table2"]]
    # 排列順序已驗證：依 tenor 為外層、(買入, 賣出) 為內層成對
    cols = [(t, s) for t in tenors for s in sides]
    rows = []
    for rec in j["data"]["dataSets"]:
        ymd = rec[0]
        d = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
        if not in_range(d, start):
            continue
        for (t, s), v in zip(cols, rec[1:]):
            if v in ("", "-"):
                continue
            rows.append((d, t, s, v))
    def tenor_days(t: str) -> int:
        m = re.match(r"(\d+)天", t)
        return int(m.group(1)) if m else 10**6

    side_order = {s: k for k, s in enumerate(sides)}
    return write_csv_keyed(HERE / "twd_forwards.csv", ["date", "tenor", "instrument", "value"], rows,
                           key_idx=(0, 1, 2),
                           sort_key=lambda r: (r[0], tenor_days(r[1]), side_order.get(r[2], 99)))


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=None, help="YYYY-MM-DD，只輸出此日期之後")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取重抓")
    args = ap.parse_args()
    if args.start:
        dt.date.fromisoformat(args.start)  # 格式檢查

    print("[1] 台北外匯市場收盤匯率 usdtwd.csv", flush=True)
    n1 = build_usdtwd(args.refresh, args.start)
    print(f"    列數 {n1}", flush=True)

    print("[2] 國際報價 usdtwd_intl.csv", flush=True)
    n2 = build_usdtwd_intl(args.refresh, args.start)
    print(f"    列數 {n2}", flush=True)

    print("[3] 外匯存底 fx_reserves.csv", flush=True)
    n3 = build_reserves(args.refresh, args.start)
    print(f"    列數 {n3}", flush=True)

    print("[4] 外資資金流 foreign_flows.csv", flush=True)
    n4 = build_foreign_flows(args.refresh, args.start)
    print(f"    列數 {n4}", flush=True)

    print("[5] 新台幣遠期 twd_forwards.csv", flush=True)
    s = cbc_session()
    n5 = build_forwards(args.refresh, args.start, s)
    print(f"    列數 {n5}", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    sys.exit(main())
