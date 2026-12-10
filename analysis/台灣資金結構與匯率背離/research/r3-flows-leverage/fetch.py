"""Fetch public series for r3-flows-leverage (TWSE & TPEx institutional flows and margin)."""

import argparse
import csv
import datetime as dt
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
SERIES_CSV = BASE_DIR / "series_r3.csv"
CATALOG_CSV = BASE_DIR / "series_catalog.csv"

TIMEOUT = 60
SLEEP_SEC = 1.0  # TWSE 會對短時間內的密集請求回 HTTP 428，請求間隔要夠寬

CATALOG_META = [
    ("twse_insti_foreign_ex_dealer_net_twd", "上市三大法人買賣超-外資及陸資(不含外資自營商)", "元", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/fund/BFI82U", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("twse_insti_trust_net_twd", "上市三大法人買賣超-投信", "元", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/fund/BFI82U", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("twse_insti_dealer_net_twd", "上市三大法人買賣超-自營商(自行買賣+避險)", "元", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/fund/BFI82U", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("twse_insti_total_net_twd", "上市三大法人買賣超-合計", "元", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/fund/BFI82U", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("tpex_insti_foreign_ex_dealer_net_twd", "上櫃三大法人買賣超-外資及陸資(不含自營商)", "元", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/insti/summary", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("tpex_insti_trust_net_twd", "上櫃三大法人買賣超-投信", "元", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/insti/summary", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("tpex_insti_dealer_net_twd", "上櫃三大法人買賣超-自營商合計", "元", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/insti/summary", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("tpex_insti_total_net_twd", "上櫃三大法人買賣超-三大法人合計", "元", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/insti/summary", "API JSON", "每個交易日盤後約 15:00-16:00 公布當日資料"),
    ("twse_margin_purchase_balance_lots", "集中市場融資餘額(張)", "張", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN", "API JSON", "每個交易日盤後約 21:00 前公布當日資料"),
    ("twse_margin_purchase_balance_k_twd", "集中市場融資金額餘額(仟元)", "仟元", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN", "API JSON", "每個交易日盤後約 21:00 前公布當日資料"),
    ("twse_short_sale_balance_lots", "集中市場融券餘額(張)", "張", "日", "臺灣證券交易所", "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN", "API JSON", "每個交易日盤後約 21:00 前公布當日資料"),
    ("tpex_margin_purchase_balance_lots", "上櫃市場融資餘額(張)", "張", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/margin/balance", "API JSON", "每個交易日盤後約 21:00 前公布當日資料"),
    ("tpex_margin_purchase_balance_k_twd", "上櫃市場融資金額餘額(仟元)", "仟元", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/margin/balance", "API JSON", "每個交易日盤後約 21:00 前公布當日資料"),
    ("tpex_short_sale_balance_lots", "上櫃市場融券餘額(張)", "張", "日", "證券櫃檯買賣中心", "https://www.tpex.org.tw/www/zh-tw/margin/balance", "API JSON", "每個交易日盤後約 21:00 前公布當日資料"),
]


def parse_num(val):
    if val is None:
        return None
    s = str(val).replace(",", "").strip()
    if not s or s == "--":
        return None
    return float(s)


FAIL_LOG = BASE_DIR / "fetch_failures.log"
RETRIES = 4


def log_failure(url: str, reason: str) -> None:
    # 失敗不再靜默跳過：每次最終失敗都寫入 fetch_failures.log，之後可據此重跑
    with FAIL_LOG.open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{url}\t{reason}\n")


def fetch_json_cached(url: str, cache_path: Path, refresh: bool) -> dict | None:
    if cache_path.exists() and not refresh:
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    last_reason = ""
    for attempt in range(RETRIES):
        # 第一次正常間隔；重試時指數退避（5、10、20、40 秒），等限流解除
        time.sleep(SLEEP_SEC if attempt == 0 else SLEEP_SEC * (2 ** attempt) * 5)
        try:
            r = requests.get(url, timeout=TIMEOUT)
            if r.status_code != 200:
                last_reason = f"HTTP {r.status_code}"
                continue
            data = r.json()
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return data
        except Exception as e:  # 連線錯誤、逾時、JSON 解析失敗
            last_reason = repr(e)
    log_failure(url, last_reason)
    return None


def iter_weekdays(start_date: dt.date, end_date: dt.date):
    cur = start_date
    while cur <= end_date:
        if cur.weekday() < 5:
            yield cur
        cur += dt.timedelta(days=1)


def fetch_twse_insti(dates: list[dt.date], refresh: bool) -> list[tuple]:
    rows = []
    for d in dates:
        ymd = d.strftime("%Y%m%d")
        iso = d.strftime("%Y-%m-%d")
        url = f"https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json&dayDate={ymd}&type=day"
        j = fetch_json_cached(url, RAW_DIR / "twse_bfi82u" / f"{ymd}.json", refresh)
        if not j or j.get("stat") != "OK" or not j.get("data"):
            continue
        dealer_sum = 0.0
        has_dealer = False
        for row in j["data"]:
            name = str(row[0]).strip()
            net = parse_num(row[3])
            if net is None:
                continue
            if "外資及陸資" in name and "自營商" in name and "不含" in name:
                rows.append((iso, "twse_insti_foreign_ex_dealer_net_twd", net, "元"))
            elif name == "外資及陸資":
                rows.append((iso, "twse_insti_foreign_ex_dealer_net_twd", net, "元"))
            elif name == "投信":
                rows.append((iso, "twse_insti_trust_net_twd", net, "元"))
            elif name.startswith("自營商"):
                dealer_sum += net
                has_dealer = True
            elif name == "合計":
                rows.append((iso, "twse_insti_total_net_twd", net, "元"))
        if has_dealer:
            rows.append((iso, "twse_insti_dealer_net_twd", dealer_sum, "元"))
    return rows


def fetch_twse_margin(dates: list[dt.date], refresh: bool) -> list[tuple]:
    rows = []
    for d in dates:
        ymd = d.strftime("%Y%m%d")
        iso = d.strftime("%Y-%m-%d")
        url = f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&date={ymd}&selectType=MS"
        j = fetch_json_cached(url, RAW_DIR / "twse_mi_margn" / f"{ymd}.json", refresh)
        if not j or j.get("stat") != "OK" or not j.get("tables"):
            continue
        for row in j["tables"][0].get("data") or []:
            name = str(row[0]).strip()
            bal = parse_num(row[5])
            if bal is None:
                continue
            if "融資(交易單位)" in name:
                rows.append((iso, "twse_margin_purchase_balance_lots", bal, "張"))
            elif "融券(交易單位)" in name:
                rows.append((iso, "twse_short_sale_balance_lots", bal, "張"))
            elif "融資金額(仟元)" in name:
                rows.append((iso, "twse_margin_purchase_balance_k_twd", bal, "仟元"))
    return rows


def fetch_tpex_insti(dates: list[dt.date], refresh: bool) -> list[tuple]:
    rows = []
    for d in dates:
        ymd = d.strftime("%Y%m%d")
        qdate = d.strftime("%Y/%m/%d")
        iso = d.strftime("%Y-%m-%d")
        url = f"https://www.tpex.org.tw/www/zh-tw/insti/summary?type=Daily&date={qdate}&response=json"
        j = fetch_json_cached(url, RAW_DIR / "tpex_insti" / f"{ymd}.json", refresh)
        if not j or not j.get("tables"):
            continue
        for row in j["tables"][0].get("data") or []:
            # \u4f86\u6e90\u5076\u723e\u56de\u50b3\u7a7a\u5217\u6216\u6b04\u4f4d\u4e0d\u8db3\u7684\u5217\uff1b\u4e0d\u80fd\u8b93\u55ae\u5217\u8cc7\u6599\u628a\u6574\u6279\u56de\u88dc\u5d29\u6f70
            if not row:
                continue  # \u4f86\u6e90\u8868\u5c3e\u7684\u7a7a\u4f54\u4f4d\u5217 []\uff0c\u4e0d\u662f\u7f3a\u6f0f\uff0c\u975c\u9ed8\u7565\u904e
            if len(row) < 4:
                log_failure(url, f"malformed row skipped: {row!r}")
                continue
            name = str(row[0]).strip().replace("\u3000", "")
            net = parse_num(row[3])
            if net is None:
                continue
            if "外資及陸資(不含自營商)" in name:
                rows.append((iso, "tpex_insti_foreign_ex_dealer_net_twd", net, "元"))
            elif name == "投信":
                rows.append((iso, "tpex_insti_trust_net_twd", net, "元"))
            elif name == "自營商合計":
                rows.append((iso, "tpex_insti_dealer_net_twd", net, "元"))
            elif name.startswith("三大法人合計"):
                rows.append((iso, "tpex_insti_total_net_twd", net, "元"))
    return rows


def fetch_tpex_margin(dates: list[dt.date], refresh: bool) -> list[tuple]:
    rows = []
    for d in dates:
        ymd = d.strftime("%Y%m%d")
        qdate = d.strftime("%Y/%m/%d")
        iso = d.strftime("%Y-%m-%d")
        url = f"https://www.tpex.org.tw/www/zh-tw/margin/balance?date={qdate}&id=&response=json"
        j = fetch_json_cached(url, RAW_DIR / "tpex_margin" / f"{ymd}.json", refresh)
        if not j or not j.get("tables"):
            continue
        for row in j["tables"][0].get("summary") or []:
            if not row or len(row) < 7:
                log_failure(url, f"malformed row skipped: {row!r}")
                continue
            label = str(row[1]).strip()
            if label == "合計(張)":
                m_bal = parse_num(row[6])
                s_bal = parse_num(row[14])
                if m_bal is not None:
                    rows.append((iso, "tpex_margin_purchase_balance_lots", m_bal, "張"))
                if s_bal is not None:
                    rows.append((iso, "tpex_short_sale_balance_lots", s_bal, "張"))
            elif label == "融資金(仟元)":
                m_amt = parse_num(row[6])
                if m_amt is not None:
                    rows.append((iso, "tpex_margin_purchase_balance_k_twd", m_amt, "仟元"))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2015-01-01", help="Start date YYYY-MM-DD")
    parser.add_argument("--refresh", action="store_true", help="Ignore raw/ cache")
    args = parser.parse_args()

    start_d = dt.date.fromisoformat(args.start)
    end_d = dt.date(2026, 11, 15)
    dates = list(iter_weekdays(start_d, end_d))
    print(f"Fetching {len(dates)} weekdays from {start_d} to {end_d} (refresh={args.refresh})...")

    all_rows = []
    # 2 個執行緒：每個來源一條，避免同時對 TWSE 多路併發被限流
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = [
            ex.submit(fetch_twse_insti, dates, args.refresh),
            ex.submit(fetch_twse_margin, dates, args.refresh),
            ex.submit(fetch_tpex_insti, dates, args.refresh),
            ex.submit(fetch_tpex_margin, dates, args.refresh),
        ]
        for f in futs:
            all_rows.extend(f.result())

    df = pd.DataFrame(all_rows, columns=["date", "series", "value", "unit"])
    df = df.drop_duplicates(subset=["date", "series"]).sort_values(["series", "date"]).reset_index(drop=True)
    df.to_csv(SERIES_CSV, index=False, encoding="utf-8-sig")

    # Build series_catalog.csv
    cat_rows = []
    for s_id, name_zh, unit, freq, org, url, method, note in CATALOG_META:
        sub = df[df["series"] == s_id]
        first_d = sub["date"].min() if not sub.empty else ""
        last_d = sub["date"].max() if not sub.empty else ""
        cat_rows.append({
            "series": s_id,
            "name_zh": name_zh,
            "unit": unit,
            "frequency": freq,
            "source_org": org,
            "source_url": url,
            "method": method,
            "first_date": first_d,
            "last_date": last_d,
            "publish_note": note,
        })
    pd.DataFrame(cat_rows).to_csv(CATALOG_CSV, index=False, encoding="utf-8-sig")

    print("\nSummary:")
    for s_id, grp in df.groupby("series"):
        print(f"  {s_id}: {len(grp)} rows, {grp['date'].min()} ~ {grp['date'].max()}")
    print(f"Total rows: {len(df)}")
    n_fail = sum(1 for _ in FAIL_LOG.open(encoding="utf-8")) if FAIL_LOG.exists() else 0
    print(f"Failed requests logged in {FAIL_LOG.name}: {n_fail}")


if __name__ == "__main__":
    main()
