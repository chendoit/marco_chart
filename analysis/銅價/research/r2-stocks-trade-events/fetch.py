# -*- coding: utf-8 -*-
"""任務 r2：銅庫存（COMEX、LME、SHFE）、SHFE 價格、美國精煉銅進口（Census 金額與數量）。

用法（執行前設 PYTHONUTF8=1）：
    venv\\Scripts\\python.exe fetch.py [--start YYYY-MM-DD] [--refresh]

- 來源原始回應存在 raw/。
  歷史型來源（Wayback 的 CME 快照與 CDX 清單、SHFE 逐日明細）有快取就直接讀；
  會變動的來源（CME 現行檔、東方財富倉單、Sina、99期货、SHFE 日清單、當年度 LME 頁、Census）
  檔名帶執行日期，同一天重跑讀快取，隔天重跑才重抓。--refresh 一律重抓（含 Wayback 快照）。
- 合併寫入 series_r2.csv：只覆寫本次成功抓到的 (date, series)，其餘既有列全部保留
  （COMEX 單日快照的歷史累積靠這裡）。
- --start 未指定時，各數列依其歷史起點抓取（見各 *_FLOOR 常數）。
- events_r2.csv 不由本程式產生（事件為人工整理），本程式不會動它。
- US_CENSUS_API_KEY 只從 .env 讀入記憶體，錯誤訊息一律遮罩，不印出、不寫檔。
"""
import argparse
import collections
import csv
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as cc_requests
import xlrd

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
SERIES_CSV = HERE / "series_r2.csv"
CATALOG_CSV = HERE / "series_catalog.csv"
ENV_FILE = Path("C:/code/2025-12-05-MacroMicro-Data/.env")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TIMEOUT = 60
PAUSE = 0.5  # 每次實際網路請求後的間隔（秒）
TODAY = dt.date.today()
TODAY_TAG = TODAY.strftime("%Y%m%d")
DEFAULT_START = dt.date(2015, 1, 1)   # 日頻與月頻預設起點
COMEX_FLOOR = dt.date(2014, 1, 1)     # Wayback 最早 CME 快照 2014-07-02
QH99_FLOOR = dt.date(2005, 1, 1)      # 99期货銅庫存序列最早 2005-01-14
ANY_FLOOR = dt.date(2000, 1, 1)       # 歷史起點由來源決定
OLE_MAGIC = b"\xd0\xcf\x11\xe0"

CME_URL = "https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls"
CME_CDX_URL = ("https://web.archive.org/cdx/search/cdx?url=cmegroup.com/delivery_reports/"
               "Copper_Stocks.xls&output=json&fl=timestamp,original,statuscode,length"
               "&collapse=timestamp:8")
WAYBACK_RAW = "https://web.archive.org/web/{ts}id_/{orig}"
WM_URL = "https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash&year={year}"
SINA_URL = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_kline=/"
            "InnerFuturesNewService.getDailyKLine?symbol=CU0")
EM_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
EM_PARAMS = {
    "reportName": "RPT_FUTU_STOCKDATA",
    "columns": "ALL",
    "filter": '(SECURITY_CODE="CU")',
    "pageSize": "500",
    "sortColumns": "TRADE_DATE",
    "sortTypes": "-1",
}
FX_TOKEN_URL = "https://centerapi.fx168api.com/app/common/v.js"
FX_TREND_URL = "https://centerapi.fx168api.com/app/qh/api/stock/trend"
QH99_STOCKIN_URL = "https://www.99qh.com/data/stockIn"
SHFE_DAILY = "https://www.shfe.com.cn/data/tradedata/future/dailydata"
SHFE_HDR = {"Referer": "https://www.shfe.com.cn/reports/tradedata/dailyandweeklydata/"}
CENSUS_URL = "https://api.census.gov/data/timeseries/intltrade/imports/hs"
HS10_PREFIX = "7403"
HS10_BASE_MONTHS = ["2015-01", "2018-01", "2022-01", "2026-01"]  # 子目聯集的基準月
HS10_CATHODE = "7403110000"

MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}


def load_census_key():
    """從 .env 讀 key。只回傳值，絕不印出。"""
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("US_CENSUS_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("US_CENSUS_API_KEY 不在 .env 內")


def cached(name, fetch_fn, refresh):
    """name 已含副檔名。有快取且未 --refresh 就讀快取，否則抓取後寫入 raw/。"""
    RAW.mkdir(exist_ok=True)
    path = RAW / name
    if path.exists() and path.stat().st_size > 0 and not refresh:
        return path.read_bytes(), True
    data = fetch_fn()
    path.write_bytes(data)
    time.sleep(PAUSE)
    return data, False


def redact(msg, secret=None):
    msg = str(msg)
    return msg.replace(secret, "***") if secret else msg


# ---------------- 抓取：COMEX ----------------

def fetch_cme(refresh):
    def _get():
        r = cc_requests.get(CME_URL, impersonate="chrome", timeout=TIMEOUT)
        r.raise_for_status()
        if not r.content.startswith(OLE_MAGIC):
            raise RuntimeError("CME 回應不是 XLS（OLE）格式")
        return r.content
    return cached(f"cme_copper_stocks_{TODAY_TAG}.xls", _get, refresh)


def parse_cme(data):
    """回傳 (activity_date, {series: value})。取 COPPER - HIGH GRADE 區段的 TOTAL TODAY 欄。"""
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
        raise RuntimeError("CME 檔找不到 Activity Date")

    if not any("COPPER - HIGH GRADE" in str(x) for x in rows[7] if len(rows) > 7):
        raise RuntimeError("CME 檔第 8 列不是 COPPER - HIGH GRADE")
    tot_col = None
    for r in rows[:15]:
        if "TOTAL TODAY" in [str(x).strip() for x in r]:
            tot_col = [str(x).strip() for x in r].index("TOTAL TODAY")
            break
    if tot_col is None:
        raise RuntimeError("CME 檔找不到 TOTAL TODAY 欄")

    labels = {
        "Total Registered (warranted)": "comex_cu_stock_reg_d",
        "Total Eligible (non-warranted)": "comex_cu_stock_elig_d",
        "TOTAL COPPER": "comex_cu_stock_tot_d",
    }
    out = {}
    for label, series in labels.items():
        hits = [r for r in rows if str(r[0]).strip() == label]
        if len(hits) != 1:
            raise RuntimeError(f"CME 檔 label 『{label}』出現 {len(hits)} 次")
        out[series] = float(hits[0][tot_col])
    # 內部一致性：Registered + Eligible 應等於 TOTAL COPPER
    if abs(out["comex_cu_stock_reg_d"] + out["comex_cu_stock_elig_d"]
           - out["comex_cu_stock_tot_d"]) > 0.5:
        raise RuntimeError("CME 檔 Registered + Eligible ≠ TOTAL COPPER")
    return activity, out


def fetch_cme_cdx(refresh):
    """Wayback CDX 清單（每日一筆）。清單本身也快取；--refresh 才重抓。"""
    def _get():
        last = None
        for attempt in range(4):
            r = cc_requests.get(CME_CDX_URL, impersonate="chrome", timeout=180)
            if r.status_code == 200 and r.content.lstrip().startswith(b"["):
                return r.content
            last = r.status_code
            time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"Wayback CDX 失敗（最後 HTTP {last}）")
    data, hit = cached("wayback_cdx_cme_copper_stocks.json", _get, refresh)
    return json.loads(data.decode("utf-8"))[1:], hit


def fetch_wayback_cme(refresh):
    """逐份讀取 Wayback 的 CME 快照，回傳 ({Activity Date: (timestamp, values)}, 統計, CDX 是否快取)。

    快照逐份存於 raw/wayback_cme_{timestamp}.xls；有快取就不再下載。
    同一交易日有多份快照時取時間最晚者，數值不同者計入統計。
    解析失敗（例如 2012 年舊版格式）略過並計數。
    """
    rows, cdx_hit = fetch_cme_cdx(refresh)
    stats = collections.Counter()
    by_date = {}
    for ts, orig, _status, _length in rows:
        path = RAW / f"wayback_cme_{ts}.xls"
        if path.exists() and path.stat().st_size > 0 and not refresh:
            data = path.read_bytes()
            stats["快取"] += 1
        else:
            r = cc_requests.get(WAYBACK_RAW.format(ts=ts, orig=orig),
                                impersonate="chrome", timeout=120)
            time.sleep(PAUSE)
            if r.status_code != 200 or not r.content.startswith(OLE_MAGIC):
                stats[f"下載失敗 HTTP {r.status_code}"] += 1
                continue
            RAW.mkdir(exist_ok=True)
            path.write_bytes(r.content)
            data = r.content
            stats["下載"] += 1
        try:
            act, vals = parse_cme(data)
        except Exception:
            stats["解析失敗（格式不符）"] += 1
            continue
        prev = by_date.get(act)
        if prev is not None and prev[1] != vals:
            stats["同日快照數值不同"] += 1
        if prev is None or ts > prev[0]:
            by_date[act] = (ts, vals)
    return by_date, stats, cdx_hit


# ---------------- 抓取：LME / SHFE ----------------

def fetch_westmetall(year, refresh):
    def _get():
        r = requests.get(WM_URL.format(year=year), timeout=TIMEOUT, headers={"User-Agent": UA})
        r.raise_for_status()
        return r.content
    volatile = year == TODAY.year
    name = f"westmetall_lme_stock_{year}{'_' + TODAY_TAG if volatile else ''}.html"
    return cached(name, _get, refresh)


def parse_westmetall(html):
    soup = BeautifulSoup(html, "lxml")
    out = []
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) != 4:
            continue
        txt = [td.get_text(strip=True) for td in tds]
        m = re.match(r"(\d{1,2})\.\s+([A-Za-z]+)\s+(\d{4})$", txt[0])
        if not m or m[2] not in MONTHS:
            continue
        d = dt.date(int(m[3]), MONTHS[m[2]], int(m[1]))
        stock = txt[3].replace(",", "")
        if not stock.isdigit():
            continue
        out.append((d, int(stock)))
    return out


def fetch_sina(refresh):
    def _get():
        r = requests.get(SINA_URL, timeout=TIMEOUT,
                         headers={"User-Agent": UA, "Referer": "https://finance.sina.com.cn/"})
        r.raise_for_status()
        return r.content
    return cached(f"sina_CU0_{TODAY_TAG}.js", _get, refresh)


def parse_sina(raw):
    text = raw.decode("utf-8")
    start = text.index("[")
    end = text.rindex("]") + 1
    rows = json.loads(text[start:end])
    out = []
    for x in rows:
        out.append((dt.date.fromisoformat(x["d"]), float(x["c"])))
    return out


def fetch_eastmoney(refresh):
    """東方財富 API 分頁抓取。回傳 list of dict（每頁一檔快取）。"""
    rows = []
    page = 1
    while True:
        def _get(p=page):
            r = requests.get(EM_URL, params={**EM_PARAMS, "pageNumber": str(p)},
                             timeout=TIMEOUT, headers={"User-Agent": UA})
            r.raise_for_status()
            return r.content
        data, _ = cached(f"eastmoney_cu_warrant_p{page}_{TODAY_TAG}.json", _get, refresh)
        js = json.loads(data.decode("utf-8"))
        res = js.get("result") or {}
        rows.extend(res.get("data") or [])
        pages = int(res.get("pages") or 1)
        if page >= pages:
            break
        page += 1
    return rows


def fetch_99qh_cu(refresh):
    """99期货（fx168api）銅庫存週序列。權杖 _pcc 由 v.js 回應標頭取得（akshare futures_inventory_99 同法）。

    回傳 (rows, 是否快取)；rows 每列為 [日期字串, 價格, 庫存]。權杖不寫入 raw/。
    """
    def _get():
        hdr_web = {"User-Agent": UA, "Referer": "https://www.99qh.com/",
                   "Origin": "https://www.99qh.com"}
        tok_r = requests.get(FX_TOKEN_URL, headers=hdr_web, timeout=TIMEOUT)
        tok = tok_r.headers.get("_pcc")
        if tok_r.status_code != 200 or not tok:
            raise RuntimeError(f"fx168 權杖取得失敗（HTTP {tok_r.status_code}）")
        page = requests.get(QH99_STOCKIN_URL, headers={"User-Agent": UA}, timeout=TIMEOUT)
        page.raise_for_status()
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page.text, flags=re.S)
        if not m:
            raise RuntimeError("99期货頁面找不到 __NEXT_DATA__")
        groups = json.loads(m[1])["props"]["pageProps"]["data"]["varietyListData"]
        cu = [x for g in groups for x in g["productList"] if x.get("code") == "cu"]
        if len(cu) != 1:
            raise RuntimeError(f"99期货 cu 產品數為 {len(cu)}，預期 1")
        params = {"productId": cu[0]["productId"], "type": "1", "pageNo": "1",
                  "pageSize": "5000", "startDate": "", "endDate": TODAY.isoformat(),
                  "appCategory": "web"}
        hdr_api = {"Content-Type": "application/json;charset=UTF-8", "_pcc": tok,
                   "site-channel": "003", **hdr_web}
        r = requests.get(FX_TREND_URL, params=params, headers=hdr_api, timeout=TIMEOUT)
        r.raise_for_status()
        return r.content
    data, hit = cached(f"99qh_cu_stock_trend_{TODAY_TAG}.json", _get, refresh)
    js = json.loads(data.decode("utf-8"))
    rows = (js.get("data") or {}).get("list") or []
    if not rows:
        raise RuntimeError("99期货 API 無資料")
    return rows, hit


def fetch_shfe_dates(refresh):
    """上期所銅庫存逐日檔的日期清單（stock_data_list.dat，dataList 為字串形式的 JSON 陣列）。"""
    def _get():
        r = cc_requests.get(f"{SHFE_DAILY}/stock_data_list.dat?params=1",
                            impersonate="chrome", timeout=TIMEOUT, headers=SHFE_HDR)
        if r.status_code != 200:
            raise RuntimeError(f"SHFE 日期清單 HTTP {r.status_code}")
        return r.content
    data, _ = cached(f"shfe_stock_data_list_{TODAY_TAG}.json", _get, refresh)
    js = json.loads(data.decode("utf-8"))
    days = js["dataList"]
    if isinstance(days, str):
        days = json.loads(days)
    return sorted({dt.datetime.strptime(str(x), "%Y%m%d").date() for x in days})


def fetch_shfe_stock_cu(d, refresh):
    """上期所逐倉庫銅庫存檔。回傳 bytes；當日無檔（404）回傳 None，不快取。"""
    path = RAW / f"shfe_stock_cu_{d:%Y%m%d}.json"
    if path.exists() and path.stat().st_size > 0 and not refresh:
        return path.read_bytes()
    r = cc_requests.get(f"{SHFE_DAILY}/stock_cu_{d:%Y%m%d}.dat?params=1",
                        impersonate="chrome", timeout=TIMEOUT, headers=SHFE_HDR)
    time.sleep(PAUSE)
    if r.status_code == 404:
        return None
    if r.status_code != 200 or not r.content.startswith(b"{"):
        raise RuntimeError(f"SHFE stock_cu {d} 非預期回應 HTTP {r.status_code}")
    RAW.mkdir(exist_ok=True)
    path.write_bytes(r.content)
    return r.content


def shfe_day_warrant(d, raw):
    """加總 WRTWEIGHT（倉單）。檔內 SETTDATE 必須與檔名日期一致，否則拋錯。"""
    rows = json.loads(raw.decode("utf-8"))["StockOutData"]
    settle = {str(x["SETTDATE"]) for x in rows}
    if settle != {f"{d:%Y%m%d}"}:
        raise RuntimeError(f"SHFE {d} 的 SETTDATE 與檔名不符：{sorted(settle)[:3]}")
    return sum(float(x["WRTWEIGHT"] or 0) for x in rows)


# ---------------- 抓取：US Census ----------------

def census_request(key, params):
    """Census 請求。錯誤訊息一律遮掉 key。"""
    try:
        r = requests.get(CENSUS_URL, params={"key": key, **params},
                         timeout=TIMEOUT, headers={"User-Agent": UA})
    except Exception as e:
        raise RuntimeError(redact(e, key)) from None
    if r.status_code != 200:
        raise RuntimeError(f"Census HTTP {r.status_code}: {redact(r.text[:200], key)}")
    return r.content


def fetch_census(comm, lvl, key, refresh):
    fields = "CTY_CODE,CTY_NAME,I_COMMODITY,GEN_VAL_MO,GEN_QY1_MO,UNIT_QY1,GEN_QY1_MO_FLAG"

    def _get():
        return census_request(key, {"get": fields, "COMM_LVL": lvl, "I_COMMODITY": comm,
                                    "CTY_CODE": "-", "time": "from 2015-01"})
    return cached(f"census_{lvl}_{comm}_total_{TODAY_TAG}.json", _get, refresh)


def fetch_hs10_codes(key, refresh):
    """7403 底下的 HS10 子目：以多個基準月取聯集（代碼會隨年度變動，單一月會漏掉）。"""
    codes = set()
    for base in HS10_BASE_MONTHS:
        raw, _ = cached(f"census_hs10_codes_{base}_{TODAY_TAG}.json",
                        lambda b=base: census_request(key, {"get": "I_COMMODITY,I_COMMODITY_SDESC",
                                                            "COMM_LVL": "HS10", "time": b}),
                        refresh)
        rows = json.loads(raw.decode("utf-8"))
        codes |= {r[0] for r in rows[1:] if str(r[0]).startswith(HS10_PREFIX)}
    return sorted(codes)


def parse_census(raw):
    """HS 層級的金額（全球合計 CTY_CODE='-'）。回傳 [(月第一天, GEN_VAL_MO)]。"""
    rows = json.loads(raw.decode("utf-8"))
    head = rows[0]
    i_cty = head.index("CTY_CODE")
    i_val = head.index("GEN_VAL_MO")
    i_time = head.index("time")
    out = []
    for r in rows[1:]:
        if r[i_cty] != "-":
            continue
        out.append((dt.date.fromisoformat(r[i_time] + "-01"), int(r[i_val])))
    return out


def census_kg_by_month(raw):
    """HS10 子目：回傳 {月第一天: (GEN_QY1_MO 公斤, GEN_VAL_MO 美元)}。

    只接受 UNIT_QY1=KG 且旗標為 '-' 、數量為數字的列；其餘一律拋錯，不做插補。
    子目在某月沒有列（例如 7403120000 於 2015-09 才出現）視為該月無此子目，加總時為 0。
    """
    rows = json.loads(raw.decode("utf-8"))
    head = rows[0]
    i_cty = head.index("CTY_CODE")
    i_time = head.index("time")
    i_val = head.index("GEN_VAL_MO")
    i_qty = head.index("GEN_QY1_MO")
    i_unit = head.index("UNIT_QY1")
    i_flag = head.index("GEN_QY1_MO_FLAG")
    out = {}
    for r in rows[1:]:
        if r[i_cty] != "-":
            continue
        month = r[i_time]
        if r[i_unit] != "KG" or r[i_flag] != "-" or not str(r[i_qty]).isdigit():
            raise RuntimeError(f"HS10 {month} 數量欄非預期：UNIT={r[i_unit]} FLAG={r[i_flag]} "
                               f"QTY={r[i_qty]}")
        out[dt.date.fromisoformat(month + "-01")] = (int(r[i_qty]), int(r[i_val]))
    return out


# ---------------- 合併與輸出 ----------------

SERIES_META = {
    "comex_cu_stock_reg_d": dict(
        name_zh="COMEX 銅庫存：註冊倉單（Registered，全交割點合計）", unit="short_tons",
        frequency="日（交易日；歷史段為 Wayback 快照零星回補，見 report.md）",
        source_org="CME Group（現行檔；歷史快照來自 Wayback Machine）",
        source_url=CME_URL,
        method="XLS 解析（curl_cffi chrome + xlrd）；Wayback 快照同解析",
        publish_note="每交易日公布（實測：Activity Date 12/4、Report Date 12/5）；date 採 Activity Date"),
    "comex_cu_stock_elig_d": dict(
        name_zh="COMEX 銅庫存：合格倉單（Eligible，全交割點合計）", unit="short_tons",
        frequency="日（交易日；歷史段為 Wayback 快照零星回補，見 report.md）",
        source_org="CME Group（現行檔；歷史快照來自 Wayback Machine）",
        source_url=CME_URL,
        method="XLS 解析（curl_cffi chrome + xlrd）；Wayback 快照同解析",
        publish_note="同 comex_cu_stock_reg_d"),
    "comex_cu_stock_tot_d": dict(
        name_zh="COMEX 銅庫存：總計（TOTAL COPPER，Registered+Eligible）", unit="short_tons",
        frequency="日（交易日；歷史段為 Wayback 快照零星回補，見 report.md）",
        source_org="CME Group（現行檔；歷史快照來自 Wayback Machine）",
        source_url=CME_URL,
        method="XLS 解析（curl_cffi chrome + xlrd）；Wayback 快照同解析",
        publish_note="同 comex_cu_stock_reg_d"),
    "lme_cu_stock_d": dict(
        name_zh="LME 銅庫存（LME Copper stock）", unit="metric_tons", frequency="日（LME 交易日）",
        source_org="Westmetall（LME 數據轉載）", source_url=WM_URL.format(year="<YYYY>"),
        method="網頁表格解析（HTML，逐年頁面）",
        publish_note="Westmetall 更新時點未在來源標明；實測最新列為 12-04"),
    "shfe_cu_close_d": dict(
        name_zh="SHFE 銅期貨主力連續（CU0）日收盤價", unit="CNY/t", frequency="日（交易日）",
        source_org="新浪財經（SHFE 行情轉載）", source_url=SINA_URL,
        method="JSON API（jsonp 去殼）",
        publish_note="當日收盤後即有；非官方 SHFE 來源，口徑為新浪 CU0 連續合約"),
    "shfe_cu_warrant_d": dict(
        name_zh="SHFE 銅倉單量（ON_WARRANT_NUM，東方財富整理）", unit="metric_tons",
        frequency="日（交易日）", source_org="東方財富 datacenter（轉載）", source_url=EM_URL,
        method="JSON API（分頁）",
        publish_note="目前 API 僅回傳約 2026-08-31 起之資料；語意見 report.md"),
    "shfe_cu_warrant_99qh_w": dict(
        name_zh="SHFE 銅庫存（99期货 / fx168 轉載，週頻，口徑見 report.md）", unit="metric_tons",
        frequency="週（多為週五；見 report.md）",
        source_org="99期货（fx168api 轉載，非官方）", source_url=FX_TREND_URL,
        method="JSON API 第三方轉載（akshare futures_inventory_99 同端點，_pcc 權杖）",
        publish_note="週更；2026 年與東方財富 ON_WARRANT_NUM 逐週相等（重疊 14 週）；2005–2025 口徑未與官方核對"),
    "shfe_cu_warrant_official_d": dict(
        name_zh="SHFE 銅倉單量（上期所官方逐倉庫明細 WRTWEIGHT 加總）", unit="metric_tons",
        frequency="日（交易日）", source_org="上海期貨交易所（官方）",
        source_url=f"{SHFE_DAILY}/stock_cu_{{YYYYMMDD}}.dat",
        method="JSON API（官方逐日檔 stock_cu，加總 WRTWEIGHT）",
        publish_note="官方逐日檔僅保留約三個月；與東方財富 ON_WARRANT_NUM 差值 −86～+45（口徑不完全一致，見 report.md）"),
    "us_cu_imports_val_m": dict(
        name_zh="美國進口金額：HS 7403 精煉銅及合金（全球合計，General Imports）", unit="USD",
        frequency="月", source_org="US Census Bureau（International Trade API）",
        source_url=CENSUS_URL, method="統計資料庫 API（HS4，CTY_CODE=- 全球合計）",
        publish_note="公布時程以 Census 排程為準；實測 API 最新為 2026-09（2026-10 尚無資料）"),
    "us_cu_cathode_imports_val_m": dict(
        name_zh="美國進口金額：HS 740311 精煉銅陰極（全球合計，General Imports）", unit="USD",
        frequency="月", source_org="US Census Bureau（International Trade API）",
        source_url=CENSUS_URL, method="統計資料庫 API（HS6，CTY_CODE=- 全球合計）",
        publish_note="同 us_cu_imports_val_m"),
    "us_cu_imports_qty_m": dict(
        name_zh="美國進口數量：HS 7403 精煉銅及合金（八個 HS10 子目加總，General Imports，公噸）",
        unit="metric_tons", frequency="月",
        source_org="US Census Bureau（International Trade API）", source_url=CENSUS_URL,
        method="統計資料庫 API（HS10 逐子目 GEN_QY1_MO，kg÷1000 後加總；HS4 數量遮罩故不直接抓）",
        publish_note="同 us_cu_imports_val_m；子目金額加總已驗證等於 HS4 金額"),
    "us_cu_cathode_imports_qty_m": dict(
        name_zh="美國進口數量：HS 7403110000 精煉銅陰極（General Imports，公噸）",
        unit="metric_tons", frequency="月",
        source_org="US Census Bureau（International Trade API）", source_url=CENSUS_URL,
        method="統計資料庫 API（HS10 7403110000 GEN_QY1_MO，kg÷1000）",
        publish_note="同 us_cu_imports_val_m"),
}

FIELDS = ["date", "series", "value", "unit"]


def load_existing():
    rows = {}
    if SERIES_CSV.exists():
        with SERIES_CSV.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                rows[(r["date"], r["series"])] = r
    return rows


def fmt(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def write_outputs(merged):
    ordered = sorted(merged.values(), key=lambda r: (r["series"], r["date"]))
    with SERIES_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in ordered:
            w.writerow({k: r[k] for k in FIELDS})

    by = {}
    for r in ordered:
        by.setdefault(r["series"], []).append(r["date"])
    with CATALOG_CSV.open("w", encoding="utf-8", newline="") as f:
        cols = ["series", "name_zh", "unit", "frequency", "source_org", "source_url",
                "method", "first_date", "last_date", "publish_note"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for s in sorted(by):
            m = SERIES_META[s]
            dates = sorted(by[s])
            w.writerow(dict(series=s, name_zh=m["name_zh"], unit=m["unit"],
                            frequency=m["frequency"], source_org=m["source_org"],
                            source_url=m["source_url"], method=m["method"],
                            first_date=dates[0], last_date=dates[-1],
                            publish_note=m["publish_note"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=lambda s: dt.date.fromisoformat(s), default=None,
                    help="只處理此日期（含）之後；未指定時各數列依其歷史起點")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    def floor(default):
        return args.start or default

    existing = load_existing()
    new = {}          # (date, series) -> row，本次成功抓到的
    fetched = set()   # 本次成功的 series
    failures = []
    census_key = load_census_key()

    def put(series, unit, d, v):
        new[(d.isoformat(), series)] = dict(date=d.isoformat(), series=series,
                                            value=fmt(v), unit=unit)

    def add(series, unit, pairs, default_floor):
        lo = floor(default_floor)
        n = 0
        for d, v in pairs:
            if d < lo:
                continue
            put(series, unit, d, v)
            n += 1
        fetched.add(series)
        return n

    # 1) COMEX：先寫 Wayback 歷史快照，再用 CME 現行檔覆寫同日（現行檔為最新、權威）
    try:
        by_date, wstats, cdx_hit = fetch_wayback_cme(args.refresh)
        n = 0
        for act, (ts, vals) in sorted(by_date.items(), key=lambda kv: kv[0]):
            if act < floor(COMEX_FLOOR):
                continue
            for s, v in vals.items():
                put(s, "short_tons", act, v)
                fetched.add(s)
            n += 1
        ds = sorted(by_date)
        print(f"[COMEX Wayback] 交易日 {len(by_date)} 個（CDX cache={'hit' if cdx_hit else 'miss'}）；"
              f"寫入候選 {n} 日；統計 {dict(wstats)}")
        if ds:
            print(f"[COMEX Wayback] 起訖 {ds[0]} ～ {ds[-1]}")
    except Exception as e:
        failures.append(f"COMEX Wayback: {e}")

    try:
        data, hit = fetch_cme(args.refresh)
        act, vals = parse_cme(data)
        if act >= floor(COMEX_FLOOR):
            for s, v in vals.items():
                put(s, "short_tons", act, v)
                fetched.add(s)
        print(f"[COMEX] Activity Date={act} reg={vals['comex_cu_stock_reg_d']:.0f} "
              f"elig={vals['comex_cu_stock_elig_d']:.0f} tot={vals['comex_cu_stock_tot_d']:.0f} "
              f"(cache={'hit' if hit else 'miss'})")
    except Exception as e:
        failures.append(f"COMEX: {e}")

    # 2) LME 庫存
    try:
        pairs = []
        for year in range(2015, TODAY.year + 1):
            html, hit = fetch_westmetall(year, args.refresh)
            rows = parse_westmetall(html)
            print(f"[LME] {year}: {len(rows)} rows (cache={'hit' if hit else 'miss'})")
            pairs.extend(rows)
        n = add("lme_cu_stock_d", "metric_tons", pairs, DEFAULT_START)
        print(f"[LME] 寫入候選 {n} 列")
    except Exception as e:
        failures.append(f"LME: {e}")

    # 3) SHFE 收盤價
    try:
        raw, hit = fetch_sina(args.refresh)
        n = add("shfe_cu_close_d", "CNY/t", parse_sina(raw), DEFAULT_START)
        print(f"[SHFE close] 寫入候選 {n} 列 (cache={'hit' if hit else 'miss'})")
    except Exception as e:
        failures.append(f"SHFE close: {e}")

    # 4) SHFE 倉單（東方財富，既有，代碼與數值不變）
    try:
        rows = fetch_eastmoney(args.refresh)
        pairs = []
        for r in rows:
            if r.get("SECURITY_CODE") != "CU" or r.get("ON_WARRANT_NUM") is None:
                continue
            pairs.append((dt.date.fromisoformat(r["TRADE_DATE"][:10]), float(r["ON_WARRANT_NUM"])))
        n = add("shfe_cu_warrant_d", "metric_tons", pairs, DEFAULT_START)
        print(f"[SHFE warrant] 寫入候選 {n} 列（API 共 {len(rows)} 列）")
    except Exception as e:
        failures.append(f"SHFE warrant: {e}")

    # 5) SHFE 倉單（99期货 / fx168，週頻長歷史，第三方轉載）
    try:
        rows, hit = fetch_99qh_cu(args.refresh)
        pairs = [(dt.date.fromisoformat(x[0]), float(x[2])) for x in rows if x[2] is not None]
        if len({d for d, _ in pairs}) != len(pairs):
            raise RuntimeError("99期货序列日期重複")
        n = add("shfe_cu_warrant_99qh_w", "metric_tons", pairs, QH99_FLOOR)
        print(f"[99期货] API 列數 {len(rows)}；寫入候選 {n} 列 (cache={'hit' if hit else 'miss'})")
    except Exception as e:
        failures.append(f"99期货: {e}")

    # 6) SHFE 官方逐倉庫明細，加總 WRTWEIGHT
    try:
        dates = fetch_shfe_dates(args.refresh)
        pairs, missing = [], []
        for d in dates:
            raw = fetch_shfe_stock_cu(d, args.refresh)
            if raw is None:
                missing.append(d)
                continue
            pairs.append((d, shfe_day_warrant(d, raw)))
        n = add("shfe_cu_warrant_official_d", "metric_tons", pairs, ANY_FLOOR)
        print(f"[SHFE official] 清單 {len(dates)} 日；有檔 {len(pairs)}；無檔（404）{[str(x) for x in missing]}；"
              f"寫入候選 {n} 列")
    except Exception as e:
        failures.append(f"SHFE official: {e}")

    # 7) Census：金額（既有，HS4 與 HS6）
    hs4_val = hs6_val = None
    for comm, lvl, series in [("7403", "HS4", "us_cu_imports_val_m"),
                              ("740311", "HS6", "us_cu_cathode_imports_val_m")]:
        try:
            raw, hit = fetch_census(comm, lvl, census_key, args.refresh)
            pairs = parse_census(raw)
            n = add(series, "USD", pairs, DEFAULT_START)
            if lvl == "HS4":
                hs4_val = dict(pairs)
            else:
                hs6_val = dict(pairs)
            print(f"[Census {lvl} {comm}] 寫入候選 {n} 列（cache={'hit' if hit else 'miss'}）")
        except Exception as e:
            failures.append(f"Census {comm}: {redact(e, census_key)}")

    # 8) Census：數量（HS10 子目逐一抓取後加總；HS4/HS6 的數量欄永遠遮罩，不直接使用）
    try:
        if hs4_val is None or hs6_val is None:
            raise RuntimeError("金額來源未取得，無法驗證子目加總")
        codes = fetch_hs10_codes(census_key, args.refresh)
        print(f"[Census HS10] 7403 子目聯集 {len(codes)} 個：{codes}")
        per_code = {}
        for code in codes:
            raw, _ = fetch_census(code, "HS10", census_key, args.refresh)
            per_code[code] = census_kg_by_month(raw)
        if HS10_CATHODE not in per_code:
            raise RuntimeError(f"找不到陰極子目 {HS10_CATHODE}")

        # 驗證 1：各子目金額月加總 = HS4 7403 金額（缺列視為 0）
        val_sum = collections.defaultdict(int)
        for code in codes:
            for d, (_kg, val) in per_code[code].items():
                val_sum[d] += val
        bad = sorted(d for d in set(hs4_val) | set(val_sum) if hs4_val.get(d) != val_sum.get(d, 0))
        if bad:
            raise RuntimeError(f"子目金額加總與 HS4 不一致 {len(bad)} 個月，例：{[str(x) for x in bad[:3]]}")
        # 驗證 2：陰極子目金額 = HS6 740311 金額
        cath = per_code[HS10_CATHODE]
        cath_val = {d: val for d, (_kg, val) in cath.items()}
        bad6 = sorted(d for d in set(hs6_val) | set(cath_val) if hs6_val.get(d) != cath_val.get(d))
        if bad6:
            raise RuntimeError(f"陰極子目金額與 HS6 不一致 {len(bad6)} 個月，例：{[str(x) for x in bad6[:3]]}")

        total_kg = collections.defaultdict(int)
        for code in codes:
            for d, (kg, _val) in per_code[code].items():
                total_kg[d] += kg
        n1 = add("us_cu_imports_qty_m", "metric_tons",
                 [(d, kg / 1000) for d, kg in sorted(total_kg.items())], DEFAULT_START)
        n2 = add("us_cu_cathode_imports_qty_m", "metric_tons",
                 [(d, kg / 1000) for d, (kg, _v) in sorted(cath.items())], DEFAULT_START)
        print(f"[Census qty] 總量寫入候選 {n1} 列；陰極寫入候選 {n2} 列；金額驗證通過（子目加總=HS4，陰極=HS6）")
    except Exception as e:
        failures.append(f"Census 數量: {redact(e, census_key)}")

    # 合併：只覆寫本次成功抓到的 (date, series)，其他既有列保留
    merged = dict(existing)
    merged.update(new)
    write_outputs(merged)

    print("\n== 數列摘要 ==")
    counts = {}
    for r in merged.values():
        counts.setdefault(r["series"], []).append(r["date"])
    for s in sorted(counts):
        ds = sorted(counts[s])
        print(f"{s}: rows={len(ds)} first={ds[0]} last={ds[-1]}")
    print(f"\nSERIES_CSV rows={len(merged)} -> {SERIES_CSV}")
    if failures:
        print("\n失敗的來源（其餘資料已寫入）：")
        for f_ in failures:
            print("  -", f_)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
