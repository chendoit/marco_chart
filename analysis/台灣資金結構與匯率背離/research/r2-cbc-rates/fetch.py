import argparse
import csv
import io
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
RAW_DIR.mkdir(exist_ok=True)

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
})


def fetch_url(url, cache_name, refresh=False, method="GET", json_body=None, timeout=60):
    cache_path = RAW_DIR / cache_name
    if cache_path.exists() and not refresh:
        if cache_name.endswith(".json"):
            return json.loads(cache_path.read_text(encoding="utf-8"))
        elif cache_name.endswith((".xlsx", ".xls", ".ods", ".zip")):
            return cache_path.read_bytes()
        else:
            return cache_path.read_text(encoding="utf-8", errors="replace")

    time.sleep(0.5)
    if method == "POST":
        r = SESSION.post(url, json=json_body, timeout=timeout)
    else:
        r = SESSION.get(url, timeout=timeout)
    r.raise_for_status()

    if cache_name.endswith((".xlsx", ".xls", ".ods", ".zip")):
        cache_path.write_bytes(r.content)
        return r.content
    else:
        r.encoding = r.apparent_encoding or "utf-8"
        cache_path.write_text(r.text, encoding="utf-8")
        if cache_name.endswith(".json"):
            return json.loads(r.text)
        return r.text


def fetch_cpx(pxfilename, refresh=False):
    raw = fetch_url(
        "https://cpx.cbc.gov.tw/Data/GetJsonFromArray",
        f"cpx_{pxfilename}.json",
        refresh=refresh,
        method="POST",
        json_body={"pxfilename": pxfilename},
    )
    if isinstance(raw, str):
        raw = json.loads(raw)
    return raw


def parse_roc_date(s):
    """Convert ROC date like '115/10/20' or '115.10.20' or '1151020' to YYYY-MM-DD."""
    s = str(s).strip()
    m = re.match(r"^(\d{2,3})[./-](\d{1,2})[./-](\d{1,2})$", s)
    if m:
        y = int(m.group(1)) + 1911
        return f"{y:04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(\d{4})[./-](\d{1,2})[./-](\d{1,2})$", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    rows = []  # (date, series, value, unit)
    catalog = []

    def add_cat(series, name_zh, unit, frequency, source_org, source_url, method, publish_note):
        s_rows = [r for r in rows if r[1] == series]
        if not s_rows:
            return
        dates = sorted(r[0] for r in s_rows)
        catalog.append({
            "series": series,
            "name_zh": name_zh,
            "unit": unit,
            "frequency": frequency,
            "source_org": source_org,
            "source_url": source_url,
            "method": method,
            "first_date": dates[0],
            "last_date": dates[-1],
            "publish_note": publish_note,
        })

    # 1. USD/TWD Close (BP01D01.px)
    print("Fetching BP01D01.px (USD/TWD close)...")
    bp01 = fetch_cpx("BP01D01.px", args.refresh)
    t1 = [h["data"] for h in bp01["headerSet"]["Table1"]]
    twd_idx = next((i for i, h in enumerate(t1) if "新台幣" in h or "新臺幣" in h or "TWD" in h), None)
    if twd_idx is not None:
        for row in bp01["data"]:
            d_str = row[0]
            if len(d_str) == 8 and d_str.isdigit():
                dt = f"{d_str[:4]}-{d_str[4:6]}-{d_str[6:8]}"
                val = row[1 + twd_idx]
                if val not in ("", "-", "...", None):
                    try:
                        rows.append((dt, "usdtwd_close_cbc", float(val), "元"))
                    except ValueError:
                        pass
    add_cat(
        "usdtwd_close_cbc",
        "新台幣兌美元銀行間收盤匯率",
        "元",
        "日",
        "中央銀行",
        "https://cpx.cbc.gov.tw/Range/RangeSelect?pxfilename=BP01D01.px",
        "統計資料庫 API",
        "每個營業日 16:00 後公布當日收盤價",
    )

    # 4. CBC FX Net Buy/Sell (lp-6305-1.html)
    print("Fetching lp-6305-1.html (CBC FX net buy/sell)...")
    html_fx = fetch_url("https://www.cbc.gov.tw/tw/lp-6305-1.html", "cbc_lp6305.html", args.refresh)
    soup_fx = BeautifulSoup(html_fx, "html.parser")
    for tr in soup_fx.find_all("tr"):
        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(tds) >= 2:
            m = re.match(r"(\d{4})年\s*第(\d)季", tds[0])
            if m:
                yr, q = int(m.group(1)), int(m.group(2))
                dt = f"{yr:04d}-{(q-1)*3+1:02d}-01"
                val_str = tds[1].replace(" ", "").replace(",", "").replace("+", "")
                try:
                    rows.append((dt, "tw_cbc_fx_net_buy_usd_100m", float(val_str), "億美元"))
                except ValueError:
                    pass
    add_cat(
        "tw_cbc_fx_net_buy_usd_100m",
        "央行買賣外匯淨額（買+/賣-）",
        "億美元",
        "季",
        "中央銀行",
        "https://www.cbc.gov.tw/tw/lp-6305-1.html",
        "網頁表格解析",
        "每季落後一季公布",
    )

    # 5. CBC NCD Balance (EG60M01.px)
    print("Fetching EG60M01.px (CBC NCD balance)...")
    eg60 = fetch_cpx("EG60M01.px", args.refresh)
    t1_ncd = [h["data"] for h in eg60["headerSet"]["Table1"]]
    # Find total balance column
    bal_idx = next((i for i, h in enumerate(t1_ncd) if "餘額" in h or "合計" in h or "總計" in h), 0)
    for row in eg60["data"]:
        m = re.match(r"(\d{4})M(\d{2})", row[0])
        if m:
            dt = f"{m.group(1)}-{m.group(2)}-01"
            val = row[1 + bal_idx]
            if val not in ("", "-", "...", None):
                try:
                    rows.append((dt, "tw_cbc_ncd_balance_twd_m", float(str(val).replace(",", "")), "百萬元"))
                except ValueError:
                    pass
    add_cat(
        "tw_cbc_ncd_balance_twd_m",
        "央行定期存單（NCD）月底餘額",
        "百萬元",
        "月",
        "中央銀行",
        "https://cpx.cbc.gov.tw/Range/RangeSelect?pxfilename=EG60M01.px",
        "統計資料庫 API",
        "每月月底後約1個月公布",
    )

    # 8. Five-bank new mortgage rate (EH45M01.px)
    print("Fetching EH45M01.px (5-bank new mortgage rate)...")
    eh45 = fetch_cpx("EH45M01.px", args.refresh)
    # Table1: 購屋貸款 is index 0, Table2: 金額(0), 利率(1) -> column index 1 in data[1:]
    for row in eh45["data"]:
        m = re.match(r"(\d{4})M(\d{2})", row[0])
        if m:
            dt = f"{m.group(1)}-{m.group(2)}-01"
            val = row[2]  # row[0]=period, row[1]=購屋貸款金額, row[2]=購屋貸款利率
            if val not in ("", "-", "...", None):
                try:
                    rows.append((dt, "tw_5banks_new_mortgage_rate", float(val), "%"))
                except ValueError:
                    pass
    add_cat(
        "tw_5banks_new_mortgage_rate",
        "五大銀行新承做購屋貸款加權平均利率",
        "%",
        "月",
        "中央銀行",
        "https://cpx.cbc.gov.tw/Range/RangeSelect?pxfilename=EH45M01.px",
        "統計資料庫 API",
        "每月22日前後公布上月數據",
    )

    # 9a. Total domestic bank loans (EI85M01.px)
    print("Fetching EI85M01.px (Total bank loans)...")
    ei85 = fetch_cpx("EI85M01.px", args.refresh)
    t1_ei85 = [h["data"] for h in ei85["headerSet"]["Table1"]]
    tot_idx = next((i for i, h in enumerate(t1_ei85) if "合計" in h or "總計" in h), 0)
    for row in ei85["data"]:
        m = re.match(r"(\d{4})M(\d{2})", row[0])
        if m:
            dt = f"{m.group(1)}-{m.group(2)}-01"
            val = row[1 + tot_idx]
            if val not in ("", "-", "...", None):
                try:
                    rows.append((dt, "tw_all_banks_loan_balance_twd_m", float(str(val).replace(",", "")), "百萬元"))
                except ValueError:
                    pass
    add_cat(
        "tw_all_banks_loan_balance_twd_m",
        "全體銀行放款餘額（合計）",
        "百萬元",
        "月",
        "中央銀行",
        "https://cpx.cbc.gov.tw/Range/RangeSelect?pxfilename=EI85M01.px",
        "統計資料庫 API",
        "每月月底後約1個月公布",
    )

    # 10. BIS NEER (Broad, Monthly)
    print("Fetching BIS NEER...")
    bis_csv = fetch_url(
        "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.N.B.TW?startPeriod=2015-01&format=csv",
        "bis_neer_tw.csv",
        args.refresh,
    )
    reader = csv.DictReader(io.StringIO(bis_csv))
    for r in reader:
        tp = r.get("TIME_PERIOD", "")
        val = r.get("OBS_VALUE", "")
        if re.match(r"^\d{4}-\d{2}$", tp) and val:
            rows.append((f"{tp}-01", "tw_neer_bis_broad", float(val), "指數(2020=100)"))
    add_cat(
        "tw_neer_bis_broad",
        "台灣名目有效匯率指數（BIS Broad 64國）",
        "指數(2020=100)",
        "月",
        "BIS 國際清算銀行",
        "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.N.B.TW?startPeriod=2015-01&format=csv",
        "BIS SDMX API CSV",
        "每月中旬公布上月數據",
    )

    # 6. 364-day NCD auction (cp-1008-162772-42520-1.html)
    print("Fetching cp-1008-162772-42520-1.html (364-day NCD auction)...")
    html_ncd364 = fetch_url("https://www.cbc.gov.tw/tw/cp-1008-162772-42520-1.html", "cbc_ncd364.html", args.refresh)
    soup_ncd364 = BeautifulSoup(html_ncd364, "html.parser")
    for tr in soup_ncd364.find_all("tr"):
        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(tds) >= 4:
            dt = parse_roc_date(tds[0])
            if dt:
                try:
                    amt = float(tds[1].replace(",", ""))
                    rows.append((dt, "tw_ncd_364d_issue_amount_twd_100m", amt, "億元"))
                except ValueError:
                    pass
                try:
                    rate = float(tds[3].replace(",", ""))
                    rows.append((dt, "tw_ncd_364d_weighted_avg_rate", rate, "%"))
                except ValueError:
                    pass
    add_cat(
        "tw_ncd_364d_issue_amount_twd_100m",
        "364天期央行定期存單標售發行總額",
        "億元",
        "不定期（每月標售）",
        "中央銀行",
        "https://www.cbc.gov.tw/tw/cp-1008-162772-42520-1.html",
        "網頁表格解析",
        "來源表列為發行日（交割日），通常為開標日後1個營業日",
    )
    add_cat(
        "tw_ncd_364d_weighted_avg_rate",
        "364天期央行定期存單標售加權平均得標利率",
        "%",
        "不定期（每月標售）",
        "中央銀行",
        "https://www.cbc.gov.tw/tw/cp-1008-162772-42520-1.html",
        "網頁表格解析",
        "來源表列為發行日（交割日），通常為開標日後1個營業日",
    )

    # --- Round 2B additions ---
    from fetch_r2b import fetch_bot_loans, fetch_gov10y_auctions, fetch_ncd1y_auctions

    rows.extend(fetch_bot_loans(refresh=args.refresh))
    add_cat(
        "tw_bot_loans_balance_mn_twd",
        "臺灣銀行放款總額（月底餘額）",
        "百萬元",
        "月",
        "金管會銀行局",
        "https://www.fsc.gov.tw/ch/home.jsp?id=134&parentpath=0,4&mcustomize=multimessage_view.jsp&dataserno=201202130001&aplistdn=ou=disclosure,ou=multisite,ou=chinese,ou=ap_root,o=fsc,c=tw&toolsflag=Y&dtable=Disclosure",
        "Excel 解析",
        "每月月底後約1個月公布上月數據",
    )
    add_cat(
        "tw_bot_loans_mom_change_mn_twd",
        "臺灣銀行單月放款增加額（本月餘額減上月餘額）",
        "百萬元",
        "月",
        "金管會銀行局（衍生計算）",
        "https://www.fsc.gov.tw/ch/home.jsp?id=134&parentpath=0,4&mcustomize=multimessage_view.jsp&dataserno=201202130001&aplistdn=ou=disclosure,ou=multisite,ou=chinese,ou=ap_root,o=fsc,c=tw&toolsflag=Y&dtable=Disclosure",
        "衍生",
        "由 tw_bot_loans_balance_mn_twd 本月減上月計算",
    )

    rows.extend(fetch_gov10y_auctions(refresh=args.refresh))
    for ser_id, name_zh, unit in [
        ("tw_gov10y_auction_high_yield_pct", "10年期中央政府公債標售最高得標利率", "%"),
        ("tw_gov10y_auction_wavg_yield_pct", "10年期中央政府公債標售得標加權平均利率", "%"),
        ("tw_gov10y_auction_coupon_pct", "10年期中央政府公債票面利率", "%"),
        ("tw_gov10y_auction_bid_cover", "10年期中央政府公債標售投標倍數", "倍"),
        ("tw_gov10y_auction_amount_bn", "10年期中央政府公債實際發行額", "億元"),
    ]:
        add_cat(
            ser_id,
            name_zh,
            unit,
            "不定期（依財政部發債計畫標售）",
            "中央銀行／財政部國庫署",
            "https://www.cbc.gov.tw/tw/lp-302-1.html",
            "網頁新聞稿解析",
            "每次開標日當日公布，date 填開標日",
        )

    rows.extend(fetch_ncd1y_auctions(refresh=args.refresh))
    for ser_id, name_zh, unit in [
        ("tw_ncd1y_auction_wavg_pct", "364天期央行定期存單標售得標加權平均利率", "%"),
        ("tw_ncd1y_auction_amount_bn", "364天期央行定期存單標售發行總額", "億元"),
        ("tw_ncd1y_auction_bid_cover", "364天期央行定期存單標售投標倍數", "倍"),
    ]:
        add_cat(
            ser_id,
            name_zh,
            unit,
            "不定期（每月標售）",
            "中央銀行",
            "https://www.cbc.gov.tw/tw/lp-1163-1.html",
            "網頁新聞稿解析",
            "每次開標日當日公布，date 填開標日",
        )

    # Deduplicate by (date, series)
    dedup = {}
    for dt, ser, val, unit in rows:
        if args.start and dt < args.start:
            continue
        dedup[(dt, ser)] = (dt, ser, val, unit)

    out_rows = sorted(dedup.values(), key=lambda x: (x[1], x[0]))
    with open(BASE_DIR / "series_r2.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        w.writerows(out_rows)

    with open(BASE_DIR / "series_catalog.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["series", "name_zh", "unit", "frequency", "source_org", "source_url", "method", "first_date", "last_date", "publish_note"],
        )
        w.writeheader()
        w.writerows(catalog)

    print(f"Wrote {len(out_rows)} rows across {len(catalog)} series.")
    for c in catalog:
        cnt = sum(1 for r in out_rows if r[1] == c["series"])
        print(f"  {c['series']}: {cnt} rows, {c['first_date']} .. {c['last_date']}")


if __name__ == "__main__":
    main()
