# -*- coding: utf-8 -*-
"""r2 庫存缺口探測（僅調查，不寫入 fetch.py / series_r2.csv / report.md）。

缺口：
  #8  COMEX 銅庫存歷史（Registered / Eligible / Total）
  #10 SHFE 銅庫存（官方週/日庫存、倉單）與中國保稅區銅庫存

執行（設 PYTHONUTF8=1）：
    venv\\Scripts\\python.exe probe_stocks.py [--skip-wayback] [--skip-shfe-sweep]

輸出：印到 stdout（建議重導向成 probe_stocks.log）。快取於 probe_raw/，同一份快照不重抓。
"""
import argparse
import collections
import datetime as dt
import json
import re
import time
from pathlib import Path

import requests
import xlrd
from curl_cffi import requests as cc

HERE = Path(__file__).resolve().parent
RAW = HERE / "probe_raw"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TIMEOUT = 60
PAUSE = 0.3

CME_URL = "https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls"
CDX_CME = ("https://web.archive.org/cdx/search/cdx?url=cmegroup.com/delivery_reports/"
           "Copper_Stocks.xls&output=json&fl=timestamp,original,statuscode,length&collapse=timestamp:8")
SHFE = "https://www.shfe.com.cn"
SHFE_HDR = {"Referer": SHFE + "/reports/tradedata/dailyandweeklydata/"}
EM_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
WM_OLD_SHFE = ("https://www.shfe.com.cn/data/tradedata/future/dailydata/"
               "20250718dailystock.dat?params=1752844482993")
WM_OLD_SHFE_TS = "20260504060343"


def pr(*a):
    print(*a, flush=True)


def get_cached(name, fetch_fn):
    RAW.mkdir(exist_ok=True)
    p = RAW / name
    if p.exists() and p.stat().st_size > 0:
        return p.read_bytes(), True
    data = fetch_fn()
    p.write_bytes(data)
    time.sleep(PAUSE)
    return data, False


def fetch_or_empty(url):
    """SHFE 靜態檔：200 回傳內容，其餘（404 等）回傳空位元組。"""
    rr = cc.get(url, impersonate="chrome", timeout=TIMEOUT, headers=SHFE_HDR)
    return rr.content if rr.status_code == 200 and rr.content[:1] == b"{" else b""


def status_line(label, url, status, length, extra=""):
    pr(f"  [{status}] {label} len={length} {extra}\n        {url}")


# ---------------- #8 COMEX（CME） ----------------

def parse_cme(data):
    """回傳 (activity_date, {reg, elig, tot}) 或拋出例外（附原因）。與 fetch.py 同邏輯。"""
    wb = xlrd.open_workbook(file_contents=data)
    sh = wb.sheet_by_index(0)
    rows = [sh.row_values(i) for i in range(sh.nrows)]
    activity = None
    for r in rows[:15]:
        for cell in r:
            m = re.search(r"Activity Date:\s*(\d{1,2})/(\d{1,2})/(\d{4})", str(cell))
            if m:
                activity = dt.date(int(m[3]), int(m[1]), int(m[2]))
    if activity is None:
        raise ValueError("no Activity Date")
    tot_col = None
    for r in rows[:15]:
        cells = [str(x).strip() for x in r]
        if "TOTAL TODAY" in cells:
            tot_col = cells.index("TOTAL TODAY")
            break
    if tot_col is None:
        raise ValueError("no TOTAL TODAY column")
    out = {}
    labels = {"Total Registered (warranted)": "reg",
              "Total Eligible (non-warranted)": "elig",
              "TOTAL COPPER": "tot"}
    for label, key in labels.items():
        hits = [r for r in rows if str(r[0]).strip() == label]
        if len(hits) != 1:
            raise ValueError(f"label '{label}' found {len(hits)} times")
        out[key] = float(hits[0][tot_col])
    if abs(out["reg"] + out["elig"] - out["tot"]) > 0.5:
        raise ValueError("reg+elig != tot")
    return activity, out


def cme_part(refresh_live=True):
    pr("\n## #8 COMEX（CME Copper_Stocks.xls）")
    r = cc.get(CME_URL, impersonate="chrome", timeout=TIMEOUT)
    status_line("CME 現行檔", CME_URL, r.status_code, len(r.content))
    if r.status_code == 200 and r.content[:4] == b"\xd0\xcf\x11\xe0":
        act, v = parse_cme(r.content)
        pr(f"        Activity Date={act} reg={v['reg']} elig={v['elig']} tot={v['tot']}")
    for u in ["https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls?date=20250102",
              "https://www.cmegroup.com/delivery_reports/Copper_Stocks_20250102.xls",
              "https://www.cmegroup.com/delivery_reports/copper_stocks_archive.xls",
              "https://www.cmegroup.com/delivery_reports/Copper_Stocks_2025.xls",
              "https://www.cmegroup.com/clearing/metals/copper-stocks.html",
              "https://www.cmegroup.com/market-data/datamine-historical-data/"]:
        try:
            rr = cc.get(u, impersonate="chrome", timeout=TIMEOUT)
            same = rr.content == r.content
            status_line("CME 參數/歷史嘗試", u, rr.status_code, len(rr.content),
                        f"與現行檔相同={same}")
        except Exception as e:
            pr(f"  [ERR] {u} {type(e).__name__}: {str(e)[:120]}")


def wayback_cme(skip):
    pr("\n## #8 COMEX Wayback Machine 快照")
    if skip:
        pr("  (skipped)")
        return {}
    cdx = cc.get(CDX_CME, impersonate="chrome", timeout=180)
    rows = json.loads(cdx.content)[1:]
    pr(f"  CDX status={cdx.status_code} 每日一筆（collapse=timestamp:8）快照數={len(rows)}")
    by_year = collections.Counter(r[0][:4] for r in rows)
    pr(f"  各年快照數: {sorted(by_year.items())}")
    results = {}
    fails = collections.Counter()
    fail_ex = {}
    for ts, orig, sc, ln in rows:
        name = f"wayback_cme_{ts}.xls"
        p = RAW / name
        try:
            if p.exists() and p.stat().st_size > 1000:
                data = p.read_bytes()
            else:
                rr = cc.get(f"https://web.archive.org/web/{ts}id_/{orig}",
                            impersonate="chrome", timeout=120)
                if rr.status_code != 200 or rr.content[:4] != b"\xd0\xcf\x11\xe0":
                    fails[f"http {rr.status_code}/非 XLS"] += 1
                    fail_ex.setdefault(f"http {rr.status_code}/非 XLS", (ts, orig))
                    continue
                RAW.mkdir(exist_ok=True)
                p.write_bytes(rr.content)
                data = rr.content
                time.sleep(PAUSE)
            act, v = parse_cme(data)
            results[act] = v
        except Exception as e:  # 解析失敗（格式不同）
            k = f"parse: {str(e)[:60]}"
            fails[k] += 1
            fail_ex.setdefault(k, (ts, orig))
    pr(f"  成功解析 Activity Date 數={len(results)}；失敗={sum(fails.values())}")
    for k, v in fails.most_common():
        pr(f"    失敗原因 {v} 筆：{k}；範例 {fail_ex[k]}")
    if results:
        ds = sorted(results)
        pr(f"  起訖：{ds[0]} ～ {ds[-1]}；各年筆數："
           f"{sorted(collections.Counter(d.year for d in ds).items())}")
        for d in ds[-3:]:
            v = results[d]
            pr(f"    {d}  reg={v['reg']}  elig={v['elig']}  tot={v['tot']}")
    return results


# ---------------- #10 SHFE ----------------

def shfe_part(skip_sweep):
    pr("\n## #10 SHFE 官網（shfe.com.cn）")
    r = cc.get(SHFE + "/", impersonate="chrome", timeout=TIMEOUT)
    status_line("SHFE 首頁", SHFE + "/", r.status_code, len(r.content))
    api = cc.get(SHFE + "/images/api.js", impersonate="chrome", timeout=TIMEOUT).text
    for m in re.finditer(r"function (api_\w*(?:stock|week)\w*)\([^)]*\)\s*\{\s*(?:[^}]*?)return ([^;]+);",
                         api, flags=re.I):
        pr(f"  api.js: {m[1]} => {m[2].strip()[:120]}")

    lst = cc.get(SHFE + "/data/tradedata/future/dailydata/stock_data_list.dat?params=1",
                 impersonate="chrome", timeout=TIMEOUT)
    dl = sorted(set(re.findall(r"\d{8}", lst.text)))
    pr(f"  stock_data_list.dat status={lst.status_code} 日期數={len(dl)} 起訖={dl[0]}～{dl[-1]}")

    # 逐日：現行格式 stock_cu_YYYYMMDD.dat（逐倉庫明細）
    daily = {}
    miss = []
    for d in dl:
        name = f"shfe_stock_cu_{d}.json"
        url = f"{SHFE}/data/tradedata/future/dailydata/stock_cu_{d}.dat?params=1"
        try:
            data, _ = get_cached(name, lambda u=url: fetch_or_empty(u))
            if not data:
                miss.append(d)
                continue
            rows = json.loads(data.decode("utf-8"))["StockOutData"]
            daily[d] = dict(
                n=len(rows),
                wrt=sum(float(x["WRTWEIGHT"] or 0) for x in rows),
                crg=sum(float(x["CRGWEIGHT"] or 0) for x in rows))
        except Exception as e:
            miss.append(f"{d}:{type(e).__name__}")
    pr(f"  stock_cu_{{date}}.dat 成功={len(daily)} 缺={len(miss)} {miss[:5]}")
    if daily:
        ds = sorted(daily)
        pr(f"  現行逐倉庫明細起訖：{ds[0]} ～ {ds[-1]}（共 {len(ds)} 個交易日）")
        for d in ds[-3:]:
            v = daily[d]
            pr(f"    {d}  倉庫列數={v['n']}  倉單合計 WRTWEIGHT={v['wrt']:.0f}  CRGWEIGHT={v['crg']:.0f}")
    # 與東方財富 ON_WARRANT_NUM 比對
    try:
        em = requests.get(EM_URL, params=dict(reportName="RPT_FUTU_STOCKDATA", columns="ALL",
                                              pageSize="500", pageNumber="1",
                                              filter='(SECURITY_CODE="CU")'),
                          headers={"User-Agent": UA}, timeout=TIMEOUT).json()
        emd = {x["TRADE_DATE"][:10].replace("-", ""): x["ON_WARRANT_NUM"]
               for x in em["result"]["data"]}
        both = sorted(set(emd) & set(daily))
        diffs = [daily[d]["wrt"] - emd[d] for d in both]
        pr(f"  與東方財富 ON_WARRANT_NUM 重疊日={len(both)}；差值範圍 {min(diffs):.0f}～{max(diffs):.0f}"
           f"；差值為 0 的日數={sum(1 for x in diffs if abs(x) < 0.5)}")
    except Exception as e:
        pr(f"  東方財富比對失敗：{type(e).__name__} {str(e)[:100]}")

    # 負面結果：舊路徑、週庫存路徑
    neg = [
        f"{SHFE}/data/tradedata/future/dailydata/20261207dailystock.dat?params=1",
        f"{SHFE}/data/tradedata/future/weeklydata/20261204weeklystock.dat?params=1",
        f"{SHFE}/data/tradedata/future/weeklydata/20261207weeklystock.html",
        f"{SHFE}/data/tradedata/future/stockdata/weeklystock_20261204/ZH/cu.html",
        f"{SHFE}/data/tradedata/future/stockdata/dailystock_20261207/ZH/cu.html",
        f"{SHFE}/data/tradedata/future/dailydata/stock_cu_20260601.dat?params=1",
        f"{SHFE}/data/tradedata/future/dailydata/stock_cu_20250102.dat?params=1",
        f"{SHFE}/data/tradedata/future/dailydata/stock_cu_20150105.dat?params=1",
        f"{SHFE}/data/tradedata/future/dailydata/stock_cu_f_20261207.dat?params=1",
        f"{SHFE}/data/tradedata/future/stockdata/dailystock_20261207/ZH/all.html?params=1",
        f"{SHFE}/data/tradedata/future/stockdata/dailystock_20250718/ZH/all.html?params=1",
        f"{SHFE}/data/tradedata/future/stockdata/dailystock_20200103/ZH/all.html?params=1",
        f"{SHFE}/data/tradedata/future/stockdata/dailystock_20150105/ZH/all.html?params=1",
    ]
    for u in neg:
        rr = cc.get(u, impersonate="chrome", timeout=TIMEOUT, headers=SHFE_HDR)
        status_line("SHFE 負面測試", u, rr.status_code, len(rr.content))

    if not skip_sweep:
        pr("  -- 掃描 SHFE 週庫存 iframe（每個週五 2015-01-02 起）--")
        d = dt.date(2015, 1, 2)
        cnt = collections.Counter()
        hit = []
        while d <= dt.date(2026, 12, 7):
            if d.weekday() == 4:
                rr = cc.get(f"{SHFE}/data/tradedata/future/stockdata/weeklystock_"
                            f"{d:%Y%m%d}/ZH/cu.html?params=1", impersonate="chrome",
                            timeout=30, headers=SHFE_HDR)
                cnt[rr.status_code] += 1
                if rr.status_code == 200:
                    hit.append(d)
            d += dt.timedelta(days=1)
        pr(f"  週庫存 iframe 狀態碼統計：{dict(cnt)}；命中={hit[:5]}")
        d = dt.date(2026, 8, 1)
        cnt2 = collections.Counter()
        while d <= dt.date(2026, 12, 7):
            rr = cc.get(f"{SHFE}/data/tradedata/future/weeklydata/{d:%Y%m%d}weeklystock.dat?params=1",
                        impersonate="chrome", timeout=30, headers=SHFE_HDR)
            cnt2[rr.status_code] += 1
            d += dt.timedelta(days=1)
        pr(f"  weeklydata/{{date}}weeklystock.dat（2026-08～12 每日）狀態碼統計：{dict(cnt2)}")

    # Wayback：SHFE 舊格式（2025-07-18）
    try:
        data, cached_flag = get_cached(
            "wayback_shfe_old_20250718.json",
            lambda: cc.get(f"https://web.archive.org/web/{WM_OLD_SHFE_TS}id_/{WM_OLD_SHFE}",
                           impersonate="chrome", timeout=120).content)
        j = json.loads(data.decode("utf-8"))
        cu = [x for x in j["o_cursor"] if x.get("VARID") == "cu"]
        pr(f"  Wayback SHFE 舊格式 dailystock（o_tradingday={j.get('o_tradingday')}）"
           f" cu 倉庫列數={len(cu)} WRTWGHTS 合計={sum(float(x['WRTWGHTS']) for x in cu):.0f}")
    except Exception as e:
        pr(f"  Wayback SHFE 舊格式失敗：{type(e).__name__} {str(e)[:100]}")
    # Wayback 其他 SHFE 庫存路徑 CDX 計數
    for q in ["https://web.archive.org/cdx/search/cdx?url=shfe.com.cn/data/tradedata/future/dailydata/"
              "&matchType=prefix&output=json&fl=timestamp,original,statuscode&limit=3000",
              "https://web.archive.org/cdx/search/cdx?url=shfe.com.cn/data/tradedata/future/stockdata/"
              "&matchType=prefix&output=json&fl=timestamp,original,statuscode&limit=3000"]:
        rr = cc.get(q, impersonate="chrome", timeout=180)
        if rr.status_code == 200 and len(rr.content) > 5:
            rows = json.loads(rr.content)[1:]
            st = [x for x in rows if "stock" in x[1].lower()]
            pr(f"  Wayback CDX prefix={q.split('url=')[1].split('&')[0]} 總列數={len(rows)} "
               f"含 stock 者={len(st)}：{[x[1].split('shfe.com.cn')[1][:60] for x in st[:3]]}")
        else:
            pr(f"  Wayback CDX status={rr.status_code} len={len(rr.content)} ({q.split('url=')[1][:60]})")


def eastmoney_part():
    pr("\n## 東方財富 RPT_FUTU_STOCKDATA（其他品種與歷史）")
    rows = []
    page = 1
    while True:
        j = requests.get(EM_URL, params=dict(reportName="RPT_FUTU_STOCKDATA", columns="ALL",
                                             pageSize="500", pageNumber=str(page),
                                             sortColumns="TRADE_DATE", sortTypes="1"),
                         headers={"User-Agent": UA}, timeout=TIMEOUT).json()
        r = j["result"]
        rows += r["data"]
        if page >= r["pages"]:
            break
        page += 1
    by = collections.defaultdict(list)
    for x in rows:
        by[x["SECURITY_CODE"]].append(x["TRADE_DATE"][:10])
    spans = collections.Counter(len(v) for v in by.values())
    pr(f"  全報表列數={len(rows)}；代號數={len(by)}；每代號列數分布={dict(spans)}")
    cu = sorted(by.get("CU", []))
    pr(f"  CU：{len(cu)} 列，{cu[0]} ～ {cu[-1]}")
    pr(f"  全報表最早日期={min(min(v) for v in by.values())}（僅最近約 65 個交易日，為滾動視窗）")
    for flt in ['(SECURITY_CODE="HG")']:
        j = requests.get(EM_URL, params=dict(reportName="RPT_FUTU_STOCKDATA", columns="ALL",
                                             pageSize="5", pageNumber="1", filter=flt),
                         headers={"User-Agent": UA}, timeout=TIMEOUT).json()
        pr(f"  {flt} success={j.get('success')} msg={str(j.get('message'))[:40]}")
    for n in ["RPT_FUTU_STOCKDATA_HIS", "RPT_FUTU_WAREHOUSE", "RPT_FUTU_WARRANT",
              "RPT_FUTU_STOCK", "RPT_FUTU_SHFESTOCK"]:
        j = requests.get(EM_URL, params=dict(reportName=n, columns="ALL", pageSize="5",
                                             pageNumber="1"),
                         headers={"User-Agent": UA}, timeout=TIMEOUT).json()
        pr(f"  reportName={n} success={j.get('success')} msg={str(j.get('message'))[:40]}")


def qh99_part():
    """99期货（fx168 API）銅庫存週序列。權杖 _pcc 由 v.js 回應標頭取得（akshare futures_inventory_99 同法）。"""
    pr("\n## #10 99期货 銅庫存（fx168 API，akshare futures_inventory_99 同端點）")
    tok_r = requests.get("https://centerapi.fx168api.com/app/common/v.js",
                         headers={"User-Agent": UA, "Referer": "https://www.99qh.com/",
                                  "Origin": "https://www.99qh.com"}, timeout=TIMEOUT)
    tok = tok_r.headers.get("_pcc")
    pr(f"  v.js status={tok_r.status_code} _pcc 取得={bool(tok)}")
    page = requests.get("https://www.99qh.com/data/stockIn", headers={"User-Agent": UA}, timeout=TIMEOUT)
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page.text, flags=re.S)
    dj = json.loads(m[1])
    cu = [x for g in dj["props"]["pageProps"]["data"]["varietyListData"]
          for x in g["productList"] if x.get("code") == "cu"][0]
    pr(f"  產品：{cu['name']} productId={cu['productId']} code={cu['code']}（{cu['qhExchangeName']}）")
    hdr = {"Content-Type": "application/json;charset=UTF-8", "_pcc": tok, "site-channel": "003",
           "User-Agent": UA, "Referer": "https://www.99qh.com", "Origin": "https://www.99qh.com"}
    params = {"productId": cu["productId"], "type": "1", "pageNo": "1", "pageSize": "5000",
              "startDate": "", "endDate": dt.date.today().isoformat(), "appCategory": "web"}
    r = requests.get("https://centerapi.fx168api.com/app/qh/api/stock/trend", params=params,
                     headers=hdr, timeout=TIMEOUT)
    rows = r.json()["data"]["list"]
    status_line("99期货 stock/trend", "https://centerapi.fx168api.com/app/qh/api/stock/trend",
                r.status_code, len(r.content), f"列數={len(rows)}")
    rows.sort(key=lambda x: x[0])
    pr(f"  起訖：{rows[0][0]} ～ {rows[-1][0]}；每年筆數（2015 起）="
       f"{sorted(collections.Counter(x[0][:4] for x in rows if x[0] >= '2015').items())}")
    for x in rows[-3:]:
        pr(f"    {x[0]}  價格={x[1]}  庫存={x[2]}")
    # 與東方財富 ON_WARRANT_NUM 比對（重疊的 14 個週五）
    em = requests.get(EM_URL, params=dict(reportName="RPT_FUTU_STOCKDATA", columns="ALL",
                                          pageSize="500", pageNumber="1",
                                          filter='(SECURITY_CODE="CU")'),
                      headers={"User-Agent": UA}, timeout=TIMEOUT).json()
    emd = {x["TRADE_DATE"][:10]: x["ON_WARRANT_NUM"] for x in em["result"]["data"]}
    q = {x[0]: x[2] for x in rows}
    both = sorted(set(q) & set(emd))
    eq = sum(1 for d in both if float(q[d]) == float(emd[d]))
    pr(f"  與東方財富 ON_WARRANT_NUM 重疊日={len(both)}，完全相等={eq}")
    # 舊格式 SHFE 快照比對（2025-07-18）
    pr(f"  2025-07-18 99期货庫存={q.get('2025-07-18')}（舊格式快照 WRTWGHTS 加總為 152956，比值恰為 4，口徑未明，未採用）")


def other_sources_part():
    pr("\n## 其他來源（HTTP 探測）")
    urls = [
        "https://www.westmetall.com/en/markdaten.php?action=table&field=COMEX_Cu_stock",
        "https://metalcharts.org/copper-historical-data",
        "https://metalcharts.org/comex/inventory",
        "https://metalcharts.org/api/comex/copper/inventory",
        "https://thevaultreport.com/charts/comex/copper",
        "https://datatrack.trendforce.com/Chart/content/1543/comex-inventory-copper",
        "https://www.macromicro.me/series/comex-copper-inventory",
        "https://data.nasdaq.com/api/v3/datasets/CFTC/HG_FO_ALL.json",
        "https://www.100ppi.com/",
        "https://www.99qh.com/",
        "https://www.smm.cn/",
        "https://www.mysteel.com/",
        "https://www.metal.com/",
        "https://hq.sinajs.cn/list=CU0",
        "https://www.sge.com.cn/sjzx/mrhq",
        "https://web.archive.org/cdx/search/cdx?url=cmegroup.com/delivery_reports/Copper_Stocks.xls*&output=json&limit=5",
    ]
    for u in urls:
        try:
            r = cc.get(u, impersonate="chrome", timeout=TIMEOUT)
            pr(f"  [{r.status_code}] len={len(r.content)} {u}")
        except Exception as e:
            pr(f"  [ERR] {type(e).__name__}: {str(e)[:100]} {u}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-wayback", action="store_true")
    ap.add_argument("--skip-shfe-sweep", action="store_true")
    args = ap.parse_args()
    pr(f"探測開始 {dt.datetime.now():%Y-%m-%d %H:%M:%S}")
    cme_part()
    wayback_cme(args.skip_wayback)
    shfe_part(args.skip_shfe_sweep)
    eastmoney_part()
    qh99_part()
    other_sources_part()
    pr("\nDONE")


if __name__ == "__main__":
    main()
