#!/usr/bin/env python3
"""r3：美國科技巨頭單季 CapEx / OCF / FCF（SEC EDGAR companyfacts）與 10 年期公債殖利率（FRED DGS10）。

用法（於任務資料夾執行，Python 用共用 venv，執行時 PYTHONUTF8=1）：
    C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py
    ... fetch.py --start 2026-01-01      # 只處理此日期（含）之後的資料，既有列保留
    ... fetch.py --refresh               # 忽略 raw/ 快取重新請求

輸出：series_r3.csv、series_catalog.csv；原始回應快取在 raw/。
"""
import argparse
import csv
import datetime as dt
import io
import os
import sys
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
SERIES_CSV = os.path.join(HERE, "series_r3.csv")
CATALOG_CSV = os.path.join(HERE, "series_catalog.csv")

UA = "MacroMicroResearch/1.0 (research use)"
TIMEOUT = 60
REQ_GAP = 0.6  # 秒，每次請求間隔至少 0.5 秒

PPE = "PaymentsToAcquirePropertyPlantAndEquipment"
PPA = "PaymentsToAcquireProductiveAssets"
OCF = "NetCashProvidedByUsedInOperatingActivities"
# MSFT 2014–2016 年度（停止營運部門期間）的營業現金流只以 ContinuingOperations 概念申報，總額概念沒有該期間值
OCF_CO = "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"

# 每家公司的 CapEx 概念依優先順序；同一季取第一個有值的概念。
# AMZN：PaymentsToAcquirePropertyPlantAndEquipment 只到 2017 Q1，之後改用 PaymentsToAcquireProductiveAssets
#（2017 Q3 起兩者不重疊，已以 10-Q 原始值核對一致的交接點）。
COMPANIES = {
    "msft": {"cik": "0000789019", "name": "Microsoft", "capex": [PPE], "ocf": [OCF, OCF_CO]},
    "googl": {"cik": "0001652044", "name": "Alphabet", "capex": [PPE], "ocf": [OCF]},
    "amzn": {"cik": "0001018724", "name": "Amazon", "capex": [PPE, PPA], "ocf": [OCF]},
    "meta": {"cik": "0001326801", "name": "Meta", "capex": [PPE], "ocf": [OCF]},
}

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=2015-01-01"
SEC_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
HISTORY_START = dt.date(2015, 1, 1)
UNIT = "USD"


def log(msg):
    print(msg, flush=True)


def http_get_cached(url, cache_path, refresh, binary=False):
    """取得 URL 內容；有快取且未 --refresh 時讀快取。每次實際請求後等待 REQ_GAP 秒。"""
    if os.path.exists(cache_path) and not refresh:
        mode = "rb" if binary else "r"
        with open(cache_path, mode, **({} if binary else {"encoding": "utf-8"})) as f:
            return f.read()
    headers = {"User-Agent": UA, "Accept-Encoding": "gzip, deflate"}
    resp = requests.get(url, headers=headers, timeout=TIMEOUT)
    resp.raise_for_status()
    time.sleep(REQ_GAP)
    body = resp.content if binary else resp.text
    mode = "wb" if binary else "w"
    with open(cache_path, mode, **({} if binary else {"encoding": "utf-8"})) as f:
        f.write(body)
    return body


def parse_date(s):
    return dt.date.fromisoformat(s)


def calendar_quarter_start(d):
    """期末日 -> 所屬日曆季第一天（9/30 -> 7/1，12/31 -> 10/1）。"""
    return dt.date(d.year, ((d.month - 1) // 3) * 3 + 1, 1)


def quarterly_from_concept(facts):
    """把單一 XBRL 概念的 10-Q/10-K 事實轉成「期末日 -> (單季值, 方法, 申報日)」。

    1. 直接取 3 個月期間的值（10-Q 有單季欄位時）。
    2. 沒有單季欄位時，用同一起算日（會計年度起日）的累計（YTD）值做差分：
       Q2 = YTD6M - YTD3M、Q3 = YTD9M - YTD6M、Q4 = FY - YTD9M。
       差分只在相鄰季末（相差 80–100 天）之間進行，且只用同一概念內的值。
    同一 (start, end) 有多次申報時取最新申報日。
    """
    best = {}
    for f in facts:
        if f.get("form") not in ("10-Q", "10-K"):
            continue
        if "start" not in f or "end" not in f or "val" not in f:
            continue
        key = (f["start"], f["end"])
        if key not in best or f["filed"] > best[key]["filed"]:
            best[key] = f

    out = {}
    groups = {}
    for (s, e), f in best.items():
        s_d, e_d = parse_date(s), parse_date(e)
        days = (e_d - s_d).days
        if 80 <= days <= 100:
            out[e_d] = (f["val"], "單季直接申報", f["filed"])
        groups.setdefault(s_d, []).append((e_d, f["val"], f["filed"]))

    for s_d, lst in groups.items():
        lst.sort()
        for e_d, val, filed in lst:
            if e_d in out:
                continue
            if (e_d - s_d).days < 150:  # 只有累計期間才需要差分
                continue
            prev = [(pe, pv) for pe, pv, _ in lst if 80 <= (e_d - pe).days <= 100]
            if not prev:
                continue
            pe, pv = prev[-1]
            out[e_d] = (val - pv, "YTD 差分", filed)
    return out


def build_quarterly(company, usd_facts):
    """依概念優先順序，回傳 (capex, capex_src, ocf, ocf_src)。

    每個概念各自做差分（不跨概念相減），同一季取第一個有值的概念。
    值為 {quarter_start_date: int}；src 為 {quarter_start_date: (概念, 方法, 期末日)}。
    """
    def pick(concepts):
        by_q, src = {}, {}
        for concept in concepts:
            q = quarterly_from_concept(usd_facts.get(concept, []))
            for e_d, (val, method, _filed) in q.items():
                qd = calendar_quarter_start(e_d)
                if qd not in by_q:
                    by_q[qd] = int(val)
                    src[qd] = (concept, method, e_d.isoformat())
        return by_q, src

    capex, capex_src = pick(company["capex"])
    ocf, ocf_src = pick(company["ocf"])
    return capex, capex_src, ocf, ocf_src


def load_company(key, company, refresh):
    path = os.path.join(RAW, f"sec_companyfacts_{key.upper()}_CIK{company['cik']}.json")
    import json

    body = http_get_cached(SEC_URL.format(cik=company["cik"]), path, refresh)
    data = json.loads(body)
    us_gaap = data.get("facts", {}).get("us-gaap", {})
    usd_facts = {}
    for concept, obj in us_gaap.items():
        if UNIT in obj.get("units", {}):
            usd_facts[concept] = obj["units"][UNIT]
    return usd_facts


def fred_series(refresh):
    path = os.path.join(RAW, "fred_DGS10.csv")
    body = http_get_cached(FRED_URL, path, refresh)
    rows = []
    for rec in csv.DictReader(io.StringIO(body)):
        d = rec.get("observation_date") or rec.get("DATE")
        v = rec.get("DGS10")
        if not d or v in (None, "", "."):  # FRED 用 "." 表示該日無資料，不插補
            continue
        d_obj = parse_date(d)
        if d_obj < HISTORY_START:
            continue
        rows.append((d_obj.isoformat(), "us_10y_yield_d", v, "percent"))
    return rows


def load_existing():
    if not os.path.exists(SERIES_CSV):
        return {}
    out = {}
    with open(SERIES_CSV, "r", encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            out[(rec["date"], rec["series"])] = (rec["date"], rec["series"], rec["value"], rec["unit"])
    return out


def write_series(rows_by_key):
    rows = sorted(rows_by_key.values(), key=lambda r: (r[1], r[0]))
    with open(SERIES_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        w.writerows(rows)
    return rows


CATALOG_META = {
    "msft_capex_q": ("微軟單季資本支出（Additions to property and equipment）", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（PaymentsToAcquirePropertyPlantAndEquipment）"),
    "googl_capex_q": ("Alphabet 單季資本支出（Purchases of property and equipment）", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（PaymentsToAcquirePropertyPlantAndEquipment）"),
    "amzn_capex_q": ("亞馬遜單季資本支出（Purchases of property and equipment）", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（PaymentsToAcquirePropertyPlantAndEquipment 至 2017Q1；之後 PaymentsToAcquireProductiveAssets）"),
    "meta_capex_q": ("Meta 單季資本支出（Purchases of property and equipment）", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（PaymentsToAcquirePropertyPlantAndEquipment）"),
    "msft_ocf_q": ("微軟單季營業現金流", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（NetCashProvidedByUsedInOperatingActivities）"),
    "googl_ocf_q": ("Alphabet 單季營業現金流", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（NetCashProvidedByUsedInOperatingActivities）"),
    "amzn_ocf_q": ("亞馬遜單季營業現金流", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（NetCashProvidedByUsedInOperatingActivities）"),
    "meta_ocf_q": ("Meta 單季營業現金流", "USD", "quarterly", "SEC EDGAR 10-Q/10-K（NetCashProvidedByUsedInOperatingActivities）"),
    "msft_fcf_q": ("微軟單季自由現金流（OCF − CapEx）", "USD", "quarterly", "衍生：OCF − CapEx"),
    "googl_fcf_q": ("Alphabet 單季自由現金流（OCF − CapEx）", "USD", "quarterly", "衍生：OCF − CapEx"),
    "amzn_fcf_q": ("亞馬遜單季自由現金流（OCF − CapEx）", "USD", "quarterly", "衍生：OCF − CapEx"),
    "meta_fcf_q": ("Meta 單季自由現金流（OCF − CapEx）", "USD", "quarterly", "衍生：OCF − CapEx"),
    "hyperscaler4_capex_q": ("四大巨頭合計單季資本支出（MSFT+GOOGL+AMZN+META，僅四家同季皆有值時）", "USD", "quarterly", "衍生：四家加總"),
    "hyperscaler4_ocf_q": ("四大巨頭合計單季營業現金流（僅四家同季皆有值時）", "USD", "quarterly", "衍生：四家加總"),
    "hyperscaler4_fcf_q": ("四大巨頭合計單季自由現金流（僅四家同季皆有值時）", "USD", "quarterly", "衍生：四家加總"),
    "us_10y_yield_d": ("美國 10 年期公債殖利率（日頻）", "percent", "daily", "FRED DGS10（fredgraph.csv）"),
}


def write_catalog(rows):
    spans = {}
    for d, s, _, _ in rows:
        lo, hi = spans.get(s, (d, d))
        spans[s] = (min(lo, d), max(hi, d))
    with open(CATALOG_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "name_zh", "unit", "frequency", "source_org", "source_url", "method", "first_date", "last_date", "publish_note"])
        for s in sorted(CATALOG_META):
            name, unit, freq, method = CATALOG_META[s]
            if s.startswith("us_10y"):
                org, url = "Federal Reserve Bank of St. Louis（FRED，原始：美國財政部）", FRED_URL
                note = "每個美國交易日收盤後公布，有 1 個交易日左右延遲；假日無列"
            else:
                key = s.split("_")[0]
                org = "U.S. SEC EDGAR（公司申報 10-Q/10-K）"
                if key in COMPANIES:
                    url = SEC_URL.format(cik=COMPANIES[key]["cik"])
                else:
                    url = "（由上列公司數列加總或差分）"
                note = "季報：10-Q 於季末後約 4–6 週（MSFT 約 4 週；AMZN、GOOGL、META 約 4–5 週）；10-K 約季末後 2 個月內。資料期間為財報季，date 為該季所屬日曆季第一天"
            first, last = spans.get(s, ("", ""))
            w.writerow([s, name, unit, freq, org, url, method, first, last, note])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="只處理此日期（含）之後的資料，YYYY-MM-DD")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取重新請求")
    args = ap.parse_args()
    os.makedirs(RAW, exist_ok=True)
    start = parse_date(args.start) if args.start else None

    new_rows = []
    per_company = {}
    for key, company in COMPANIES.items():
        usd_facts = load_company(key, company, args.refresh)
        capex, capex_src, ocf, ocf_src = build_quarterly(company, usd_facts)
        per_company[key] = (capex, ocf)
        for qd, v in capex.items():
            new_rows.append((qd.isoformat(), f"{key}_capex_q", str(v), UNIT))
        for qd, v in ocf.items():
            new_rows.append((qd.isoformat(), f"{key}_ocf_q", str(v), UNIT))
        for qd, v in capex.items():
            if qd in ocf:
                new_rows.append((qd.isoformat(), f"{key}_fcf_q", str(ocf[qd] - v), UNIT))
        log(f"[{key}] CapEx 季數 {len(capex)}，OCF 季數 {len(ocf)}；來源概念分佈 CapEx："
            + str({c: sum(1 for x in capex_src.values() if x[0] == c) for c in company["capex"]})
            + "，OCF："
            + str({c: sum(1 for x in ocf_src.values() if x[0] == c) for c in company["ocf"]}))

    # 四大巨頭合計：僅四家同季皆有值
    quarters = set()
    for capex, ocf in per_company.values():
        quarters |= set(capex) | set(ocf)
    for qd in sorted(quarters):
        cx = [per_company[k][0].get(qd) for k in COMPANIES]
        oc = [per_company[k][1].get(qd) for k in COMPANIES]
        if all(v is not None for v in cx):
            new_rows.append((qd.isoformat(), "hyperscaler4_capex_q", str(sum(cx)), UNIT))
        if all(v is not None for v in oc):
            new_rows.append((qd.isoformat(), "hyperscaler4_ocf_q", str(sum(oc)), UNIT))
        if all(v is not None for v in cx) and all(v is not None for v in oc):
            new_rows.append((qd.isoformat(), "hyperscaler4_fcf_q", str(sum(oc) - sum(cx)), UNIT))

    new_rows.extend(fred_series(args.refresh))

    # 只保留歷史起點以後的列，並套用 --start
    filtered = []
    for d, s, v, u in new_rows:
        d_obj = parse_date(d)
        if d_obj < HISTORY_START:
            continue
        if start and d_obj < start:
            continue
        filtered.append((d, s, v, u))

    merged = load_existing()
    for r in filtered:
        merged[(r[0], r[1])] = r
    rows = write_series(merged)
    write_catalog(rows)

    # 摘要
    by_series = {}
    for d, s, v, _ in rows:  # rows 已依 series、date 升冪排序，最後一列即最新
        by_series.setdefault(s, []).append((d, v))
    log(f"寫入 {SERIES_CSV}，總列數 {len(rows)}")
    for s in sorted(by_series):
        items = by_series[s]
        log(f"  {s}: {len(items)} 列，{items[0][0]} ~ {items[-1][0]}，最新 {items[-1][0]} = {items[-1][1]}")


if __name__ == "__main__":
    sys.exit(main())
