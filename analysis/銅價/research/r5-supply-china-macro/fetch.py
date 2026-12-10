# -*- coding: utf-8 -*-
"""r5：全球銅供給、中國需求與電力配置代理 — 數列抓取（可重跑、可增量、合併寫入）。

來源：
  - FRED PCOPPUSDM（IMF 全球銅價月均，USD/t）
  - 中國國家統計局 NBS：
      * 歷史（DBnomics 鏡像，滾動近 13 個月）：NBS/M_A0B01/A0B0101、NBS/M_A0401/A040102、NBS/M_A02091E/A02091E02
      * 較新月份（www.stats.gov.cn 發布頁正文）：PMI 月報、1—M 月固定資產投資基本情況
        （data.stats.gov.cn 有 WAF 封鎖 403，故不使用）
  - Yahoo Finance URA（日頻收盤價與調整收盤價，USD）
  - 東方財富 datacenter（歷史補齊）：
      * RPT_ECONOMY_PMI：製造業 PMI 2008-01 起（與 NBS 發布頁逐月核對，2025-04 為 49.0）
      * RPT_ECONOMY_ASSET_INVEST：FAI 年初至當月累計額（億元，BASE_ACCUMULATE）
  - www.stats.gov.cn 發布頁正文：房地產開發投資 1—M 月累計同比（2021-12 起）
  - Cameco 官網 uranium-price 內嵌月度表：U3O8 現貨與長期合約月底均價（USD/lb）
  - 事件表（人工核對原文）：銅精礦 TC/RC 年度 Benchmark 2016–2026、CSPT 季度指導 2025Q1–Q2

用法：
  venv\\Scripts\\python.exe fetch.py              # 增量（預設讀 raw/ 快取）
  venv\\Scripts\\python.exe fetch.py --refresh    # 忽略快取重抓
  venv\\Scripts\\python.exe fetch.py --start 2026-01-01   # 只新增此日期（含）之後的列
"""
import argparse
import csv
import datetime as dt
import html
import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE / "series_r5.csv"
CAT = HERE / "series_catalog.csv"
EVENTS_OUT = HERE / "events_r5.csv"

UA = "Mozilla/5.0 Chrome/120.0 Safari/537.36"
TIMEOUT = 60
MIN_GAP = 0.5
_last_req = [0.0]

NBS_BASE = "https://www.stats.gov.cn/sj/zxfb/"
DBN_BASE = "https://api.db.nomics.world/v22/series/NBS/"
DBN_CODES = {
    "pmi": "M_A0B01/A0B0101",
    "fai": "M_A0401/A040102",
    "cu": "M_A02091E/A02091E02",
}
NBS_LISTING_PAGES = ["index.html", "index_1.html", "index_2.html", "index_3.html", "index_4.html",
                     "index_5.html", "index_6.html", "index_7.html", "index_8.html", "index_9.html",
                     "index_10.html", "index_11.html"]


def log(msg):
    print(msg, flush=True)


def http_get(url, tries=3):
    """以 curl 取得（本機 Python urllib 對部分主機會卡住）。失敗時重試（退避 5、10 秒）。"""
    last = None
    for i in range(tries):
        gap = MIN_GAP - (time.time() - _last_req[0])
        if gap > 0:
            time.sleep(gap)
        cmd = ["curl.exe", "-sS", "-L", "-f", "-m", str(TIMEOUT), "-H", "Accept: */*"]
        # FRED 帶自訂 User-Agent 時會卡住（實測），故只對其他主機帶 UA（Yahoo 無 UA 會 429）
        if "fred.stlouisfed.org" not in url:
            cmd += ["-A", UA]
        cmd.append(url)
        proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL)
        _last_req[0] = time.time()
        if proc.returncode == 0:
            return proc.stdout
        last = proc.stderr.decode("utf-8", errors="ignore").strip() or f"curl exit {proc.returncode}"
        if proc.returncode == 22:  # HTTP >= 400，不重試
            break
        if i < tries - 1:
            log(f"  重試 ({i + 1}/{tries - 1})：{url[:70]} → {last}")
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"抓取失敗 {url[:90]} → {last}")


def cached(name, url, refresh):
    """依 raw/ 快取取得回應；refresh=True 時重抓並覆寫快取。"""
    RAW.mkdir(exist_ok=True)
    p = RAW / name
    if p.exists() and not refresh:
        return p.read_bytes()
    data = http_get(url)
    p.write_bytes(data)
    return data


def strip_tags(s):
    s = re.sub(r"(?is)<(script|style).*?</\1>", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("　", " ").replace("\xa0", " ")
    return re.sub(r"\s+", "", s)  # 去掉所有空白，方便用連續字串比對


# ---------------------------------------------------------------- FRED
def fetch_fred(refresh):
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=PCOPPUSDM"
    raw = cached("fred_PCOPPUSDM.csv", url, refresh).decode("utf-8-sig")
    rows = []
    reader = csv.reader(raw.splitlines())
    next(reader)  # header
    for rec in reader:
        if len(rec) < 2 or rec[1].strip() in ("", "."):
            continue
        d = dt.date.fromisoformat(rec[0].strip())
        rows.append((d.replace(day=1).isoformat(), "imf_cu_price_m", rec[1].strip(), "USD/t"))
    return rows


# ---------------------------------------------------------------- Yahoo URA
def fetch_uranium(refresh):
    p1 = int(dt.datetime(2015, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    p2 = int(time.time())
    q = urllib.parse.urlencode({"period1": p1, "period2": p2, "interval": "1d", "events": "div,splits"})
    raw = None
    last_err = None
    for host in ("query2.finance.yahoo.com", "query1.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/URA?{q}"
        try:
            raw = cached("yahoo_URA.json", url, refresh)
            break
        except RuntimeError as e:
            last_err = e
            log(f"  Yahoo {host} 失敗：{e}")
            (RAW / "yahoo_URA.json").unlink(missing_ok=True)
    if raw is None:
        raise RuntimeError(f"Yahoo URA 抓取失敗：{last_err}")
    res = json.loads(raw)["chart"]["result"][0]
    ts = res["timestamp"]
    q_ = res["indicators"]["quote"][0]["close"]
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    rows = []
    for t, c, a in zip(ts, q_, adj):
        d = dt.datetime.fromtimestamp(t, tz=dt.timezone.utc).date().isoformat()
        if c is not None:
            rows.append((d, "uranium_etf_d", repr(round(c, 4)), "USD"))
        if a is not None:
            rows.append((d, "uranium_etf_adjclose_d", repr(round(a, 4)), "USD"))
    return rows


# ---------------------------------------------------------------- DBnomics NBS
def fetch_dbnomics(key, refresh):
    code = DBN_CODES[key]
    url = f"{DBN_BASE}{code}?observations=1&format=json"
    raw = cached(f"dbnomics_NBS_{code.replace('/', '_')}.json", url, refresh)
    doc = json.loads(raw)["series"]["docs"][0]
    out = []
    for per, val in zip(doc["period"], doc["value"]):
        if val in (None, "NA", ""):
            continue
        out.append((per, float(val)))
    return out, doc.get("series_name", "")


def dbn_rows(key, series, unit, refresh):
    obs, _ = fetch_dbnomics(key, refresh)
    return [(f"{per}-01", series, repr(v), unit) for per, v in obs]


# ---------------------------------------------------------------- NBS www 發布頁
def crawl_nbs_listing(refresh):
    """回傳 [(url, title)]，只保留 t\\d{8}_ 開頭的發布頁連結。"""
    seen = {}
    for page in NBS_LISTING_PAGES:
        try:
            raw = cached(f"nbs_list_{page.replace('.html', '')}.html", NBS_BASE + page, refresh)
        except RuntimeError as e:
            log(f"  列表頁 {page} 失敗：{e}")
            continue
        text = raw.decode("utf-8", errors="ignore")
        for m in re.finditer(r'<a[^>]*href="([^"]*t\d{8}_\d+\.html)"[^>]*>(.*?)</a>', text, re.S):
            url = urllib.parse.urljoin(NBS_BASE, m.group(1))
            title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
            if title and url not in seen:
                seen[url] = title
    return list(seen.items())


def fetch_release_text(url, refresh):
    name = "nbs_release_" + url.rsplit("/", 1)[-1]
    raw = cached(name, url, refresh).decode("utf-8", errors="ignore")
    return strip_tags(raw)


PMI_TITLE = re.compile(r"(\d{4})年(\d{1,2})月中国采购经理指数运行情况")
PMI_BODY = re.compile(r"(\d{1,2})月份，制造业采购经理指数（PMI）为([\d.]+)%")
FAI_TITLE = re.compile(r"(\d{4})年1[—-](\d{1,2})月份?全国固定资产投资")
FAI_BODY = re.compile(r"1[—-](\d{1,2})月份，全国固定资产投资（不含农户）[^。]*?同比(增长|下降)([\d.]+)%")


def fetch_nbs_recent(refresh):
    """從 www.stats.gov.cn 發布頁正文取得 PMI 與 FAI 累計年增（較新月份）。"""
    rows, pmi_map, fai_map = [], {}, {}
    listing = crawl_nbs_listing(refresh)
    log(f"  NBS 列表頁發布項目數：{len(listing)}")
    for url, title in listing:
        m = PMI_TITLE.search(title)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            text = fetch_release_text(url, refresh)
            b = PMI_BODY.search(text)
            if not b:
                log(f"  [警告] PMI 正文解析失敗：{title} {url}")
                continue
            if int(b.group(1)) != mo:
                log(f"  [警告] PMI 月份不一致：{title} 正文={b.group(1)}月")
                continue
            d = f"{y}-{mo:02d}-01"
            pmi_map[d] = b.group(2)
            continue
        m = FAI_TITLE.search(title)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            text = fetch_release_text(url, refresh)
            b = FAI_BODY.search(text)
            if not b:
                log(f"  [警告] FAI 正文解析失敗：{title} {url}")
                continue
            if int(b.group(1)) != mo:
                log(f"  [警告] FAI 累計月份不一致：{title} 正文=1—{b.group(1)}月")
                continue
            val = float(b.group(3)) * (1 if b.group(2) == "增长" else -1)
            d = f"{y}-{mo:02d}-01"
            fai_map[d] = (val, title, url)
    for d, v in sorted(pmi_map.items()):
        rows.append((d, "cn_pmi_mfg_m", v, "index"))
    for d, (v, title, url) in sorted(fai_map.items()):
        rows.append((d, "cn_fai_ytd_yoy_m", repr(v), "percent"))
    log(f"  NBS 正文：PMI {len(pmi_map)} 筆（{min(pmi_map) if pmi_map else '-'} ~ {max(pmi_map) if pmi_map else '-'}），"
        f"FAI 累計 {len(fai_map)} 筆（{min(fai_map) if fai_map else '-'} ~ {max(fai_map) if fai_map else '-'}）")
    return rows, pmi_map, {d: v[0] for d, v in fai_map.items()}


# ---------------------------------------------------------------- 東方財富 datacenter
EM = "https://datacenter-web.eastmoney.com/api/data/v1/get"


def _month_key(rd):
    """東方財富 REPORT_DATE（如 '2026-10-31 00:00:00'）→ 該月第一天。"""
    return rd[:7] + "-01"


def _num(v):
    f = float(v)
    return str(int(f)) if f.is_integer() else repr(f)


def em_fetch_all(report, refresh):
    """東方財富報表全部分頁（每頁快取於 raw/）。"""
    rows, page = [], 1
    while True:
        url = (f"{EM}?reportName={report}&columns=ALL&pageNumber={page}&pageSize=200"
               f"&sortColumns=REPORT_DATE&sortTypes=-1")
        j = json.loads(cached(f"em_{report}_p{page}.json", url, refresh))
        if not j.get("success"):
            raise RuntimeError(f"東方財富 {report} 失敗：{ascii(j.get('message'))}")
        res = j["result"]
        rows.extend(res["data"])
        if page >= res["pages"]:
            break
        page += 1
    return rows


def fetch_em_pmi(refresh, dbn_map):
    """製造業 PMI 2008-01 起（東方財富）。與 DBnomics 重疊月份不一致時以本來源（NBS 公布值）為準。"""
    out = {}
    for r in em_fetch_all("RPT_ECONOMY_PMI", refresh):
        if r.get("MAKE_INDEX") is None:
            continue
        out[_month_key(r["REPORT_DATE"])] = r["MAKE_INDEX"]
    for d, v in sorted(out.items()):
        if d in dbn_map and abs(float(dbn_map[d]) - float(v)) > 1e-9:
            log(f"  [修正] PMI {d}：DBnomics={dbn_map[d]} → 東方財富/NBS 公布值 {v}")
    rows = [(d, "cn_pmi_mfg_m", repr(float(v)), "index") for d, v in sorted(out.items())]
    log(f"  東方財富 PMI：{len(rows)} 筆（{rows[0][0]} ~ {rows[-1][0]}）")
    return rows


def fetch_em_fai(refresh):
    """FAI 年初至當月累計額（億元），東方財富 BASE_ACCUMULATE。累計同比仍以 NBS 的 cn_fai_ytd_yoy_m 為準。"""
    out = {}
    for r in em_fetch_all("RPT_ECONOMY_ASSET_INVEST", refresh):
        if r.get("BASE_ACCUMULATE") is None:
            continue
        out[_month_key(r["REPORT_DATE"])] = r["BASE_ACCUMULATE"]
    rows = [(d, "cn_fai_ytd_amt_m", _num(v), "100m_cny") for d, v in sorted(out.items())]
    log(f"  東方財富 FAI 累計額：{len(rows)} 筆（{rows[0][0]} ~ {rows[-1][0]}）")
    return rows


# ---------------------------------------------------------------- NBS 房地產開發投資累計同比
NBS_RE_TITLE = re.compile(r"房地產市場基本情況|房地产市场基本情况|房地產開發投資|房地产开发投资")
NBS_LINK = re.compile(r"href=\"([^\"]+)\"[^>]*title='([^']*)'")
RE_INV = re.compile(r"全国房地产开发投资([\d.,]+)亿元，(?:同比|比上年)(下降|增长)([\d.]+)%")


def crawl_nbs_re_links(refresh):
    """逐頁掃描 sj/zxfb 列表，收集房地產相關發布頁。連續兩頁失敗即停止（列表止於 index_66 左右）。"""
    links, fails = {}, 0
    for i in range(0, 90):
        page = "index.html" if i == 0 else f"index_{i}.html"
        try:
            raw = cached(f"nbs_list_{page.replace('.html', '')}.html", NBS_BASE + page, refresh)
        except RuntimeError:
            fails += 1
            if fails >= 2:
                break
            continue
        fails = 0
        for href, title in NBS_LINK.findall(raw.decode("utf-8", errors="ignore")):
            if NBS_RE_TITLE.search(title):
                links[urllib.parse.urljoin(NBS_BASE, href)] = title
    log(f"  NBS 房地產發布頁連結：{len(links)} 筆")
    return links


def parse_re_body(text):
    """回傳 (累計期間末月, 同比%)；無法判定時回傳 None。text 為去除空白後的正文。"""
    t = text.replace("全國", "全国").replace("房地產", "房地产").replace("開發", "开发").replace("億元", "亿元")
    m = RE_INV.search(t)
    if not m:
        return None
    before = t[max(0, m.start() - 40):m.start()]
    pm = list(re.finditer(r"(?:(\d{1,2})[—\-–])?(\d{1,2})月份", before))
    if pm:
        month = int(pm[-1].group(2))
    elif "上半年" in before:
        month = 6
    elif re.search(r"\d{4}年[，,]$", before):
        month = 12  # 年度發布：「2025年，全國房地產開發投資…」
    else:
        return None
    pct = float(m.group(3)) * (-1 if m.group(2) == "下降" else 1)
    return month, pct


def fetch_nbs_realestate(refresh):
    """全國房地產開發投資年初至當月累計同比（%），期間末月第一天；1—2 月合併發布的月份（如 2023-01）無獨立值。"""
    out, bad = {}, []
    for url, title in sorted(crawl_nbs_re_links(refresh).items()):
        p = parse_re_body(fetch_release_text(url, refresh))
        my = re.search(r"(\d{4})年", title)
        if p is None or my is None:
            bad.append(title)
            continue
        month, pct = p
        d = f"{int(my.group(1))}-{month:02d}-01"
        if d in out and out[d] != pct:
            log(f"  [警告] 房地產 {d} 有不同值：{out[d]} vs {pct}（{title}）")
        out[d] = pct
    if bad:
        log(f"  [警告] 房地產正文解析失敗 {len(bad)} 筆：{bad[:3]}")
    rows = [(d, "cn_re_invest_ytd_yoy_m", repr(v), "percent") for d, v in sorted(out.items())]
    log(f"  房地產累計同比：{len(rows)} 筆（{rows[0][0]} ~ {rows[-1][0]}）" if rows else "  房地產累計同比：0 筆")
    return rows


# ---------------------------------------------------------------- Cameco U3O8 月價
CAMECO_URL = "https://www.cameco.com/invest/markets/uranium-price"


def fetch_cameco(refresh):
    """Cameco 頁面內嵌的 Drupal 月度表（UxC＋TradeTech 月底價平均）。原表日期為月底（1988 年為月初），統一改為該月第一天。"""
    t = cached("cameco_uranium_price.html", CAMECO_URL, refresh).decode("utf-8", errors="ignore")
    by_day = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        d = re.search(r'views-field-field-monthly-date">\s*(\d{4})/(\d{2})/(\d{2})', tr)
        if not d:
            continue
        s = re.search(r'views-field-field-spot-price">\s*([0-9.]*)\s*<', tr)
        lt = re.search(r'views-field-field-long-term-price">\s*([0-9.]*)\s*<', tr)
        full = f"{d.group(1)}-{d.group(2)}-{d.group(3)}"
        rec = (s.group(1) if s else "", lt.group(1) if lt else "")
        if full in by_day and by_day[full] != rec:
            log(f"  [警告] Cameco 同日不同值：{full} {by_day[full]} vs {rec}")
        by_day.setdefault(full, rec)  # 同日完全相同的重複列只留一筆
    monthly = {}
    for full in sorted(by_day):
        m = full[:7] + "-01"
        if m in monthly and monthly[m] != by_day[full]:
            log(f"  [警告] Cameco 同月不同值：{m} {monthly[m]} vs {full} {by_day[full]}")
        monthly.setdefault(m, by_day[full])
    spot, lt = [], []
    for m, (s, l) in sorted(monthly.items()):
        if s:
            spot.append((m, "u3o8_spot_cameco_m", repr(float(s)), "USD/lb"))
        if l:
            lt.append((m, "u3o8_lt_cameco_m", repr(float(l)), "USD/lb"))
    log(f"  Cameco U3O8：現貨 {len(spot)} 筆、長約 {len(lt)} 筆（{min(monthly)} ~ {max(monthly)}）")
    return spot + lt


# ---------------------------------------------------------------- 事件表（人工核對原文，見 report.md）
_BENCH = [
    (2016, "97.35", "9.735", "https://www.fastmarkets.com/insights/lme-week-2016-2017-copper-concs-tc-rcs-seen-rising-smelters-have-upper-hand/",
     "settled at $97.35/9.735 cents between Jiangxi Copper and Antofagasta"),
    (2017, "92.5", "9.25", "https://news.metal.com/newscontent/100710736/Freeport-Settles-Copper-Concentrate-Term-TCs-at-925-per-tonne-for-Chinese-Buyers-in-2017-SMM-Reports",
     "set TCs at $92.5 per tonne for Chinese buyers in 2017"),
    (2018, "82.25", "8.225", "https://news.metal.com/newscontent/100773578/Tongling-Freeport-set-2018-TCRCs-at-82258225-cents",
     "$82.25/8.225 cents"),
    (2019, "80.8", "8.08", "https://www.mining.com/web/copper-benchmark-deal-signals-shifting-supply-dynamics-2019-andy-home/",
     "$80.80 per tonne"),
    (2020, "62", "6.2", "https://www.engineeringnews.co.za/article/freeport-lower-2021-copper-charges-signal-sixth-drop-for-benchmark-2020-12-15",
     "2020 benchmark of $62 a tonne"),
    (2021, "59.5", "5.95", "https://www.engineeringnews.co.za/article/freeport-lower-2021-copper-charges-signal-sixth-drop-for-benchmark-2020-12-15",
     "$59.50 a tonne and 5.95 cents"),
    (2022, "65", "6.5", "https://www.mining.com/web/freeport-settles-six-year-high-copper-charges-for-2023-with-chinese-smelters/",
     "the benchmark was set at $65 per tonne"),
    (2023, "88", "8.8", "https://www.mining.com/web/freeport-settles-six-year-high-copper-charges-for-2023-with-chinese-smelters/",
     "$88 a tonne"),
    (2024, "80", "8.0", "https://www.mining.com/web/antofagasta-agrees-lower-2024-copper-charges-with-chinese-smelter-at-80-per-ton-sources/",
     "$80 a metric ton"),
    (2025, "21.25", "2.125", "https://www.kitco.com/news/off-the-wire/2025-12-19/antofagasta-agrees-zero-copper-processing-charges-2026-chinese-smelter",
     "$21.25 a ton"),
    (2026, "0", "0", "https://www.kitco.com/news/off-the-wire/2025-12-19/antofagasta-agrees-zero-copper-processing-charges-2026-chinese-smelter",
     "$0 per ton and 0 cents per pound（Antofagasta 與中國冶煉廠之交易，非 CSPT 公告）"),
]
EVENT_ROWS = [
    (f"{y}-01-01", "銅精礦 TC/RC 年度 Benchmark",
     f"基準年度 {y}：TC US${tc}/t、RC {rc}¢/lb（原文：{q}）", url)
    for y, tc, rc, url, q in _BENCH
] + [
    ("2025-01-01", "CSPT 2025Q1 現貨採購指導加工費",
     "TC US$25/t、RC 2.5¢/lb（原文：finalised at $25/mt and 2.5¢/lb）",
     "https://www.metal.com/en/newscontent/103110733"),
    ("2025-03-31", "CSPT 2025Q2 現貨採購指導",
     "不設指導（2025-03-31 會議決議；原文：decide not to set a second quarter copper concentrate spot purchase guidance）",
     "https://news.metal.com/newscontent/103255444-CSPT-Team-Skips-Second-Quarter-Copper-Concentrate-Spot-Purchase-Guidance"),
]


def write_events(rows):
    """events_r5.csv：以 (date, event) 為鍵合併既有列，不刪除既有列。"""
    merged = {}
    if EVENTS_OUT.exists():
        with EVENTS_OUT.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                merged[(r["date"], r["event"])] = (r["date"], r["event"], r["detail"], r["source_url"])
    for e in rows:
        merged[(e[0], e[1])] = e
    out = sorted(merged.values(), key=lambda r: (r[0], r[1]))
    with EVENTS_OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "event", "detail", "source_url"])
        w.writerows(out)
    log(f"events_r5.csv：{len(out)} 筆")


# ---------------------------------------------------------------- 合併與寫出
def load_existing():
    if not OUT.exists():
        return {}
    d = {}
    with OUT.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            d[(r["date"], r["series"])] = (r["date"], r["series"], r["value"], r["unit"])
    return d


SERIES_META = {
    "imf_cu_price_m": ("全球銅價月均（IMF，經 FRED PCOPPUSDM）", "USD/t", "M", "IMF（經 FRED）",
                       "https://fred.stlouisfed.org/series/PCOPPUSDM", "OpenData CSV（FRED fredgraph）",
                       "依 FRED 更新，以實際 last_date 為準；日期為該月第一天"),
    "cn_pmi_mfg_m": ("中國製造業 PMI（經季節調整）", "index", "M", "國家統計局（NBS）",
                     "https://www.stats.gov.cn/sj/zxfb/", "東方財富 datacenter（RPT_ECONOMY_PMI）＋網頁正文解析（www.stats.gov.cn）＋DBnomics NBS 鏡像",
                     "NBS 每月月底發布當月 PMI；2026-11 於 2026-11-30 發布；2008-01～2025-01 來自東方財富（與 NBS 核對一致）；2025-04 以公布值 49.0 為準"),
    "cn_fai_ytd_yoy_m": ("全國固定資產投資（不含農戶）年初至當月累計同比", "percent", "M（累計）", "國家統計局（NBS）",
                         "https://www.stats.gov.cn/sj/zxfb/", "網頁正文解析（www.stats.gov.cn）＋DBnomics NBS 鏡像",
                         "date 為累計期間末月；NBS 約於次月中旬（15–20 日前後）發布；2026 年起正文標示為可比口徑"),
    "cn_cu_refined_ytd_m": ("規模以上工業精煉銅產量年初至當月累計", "10k_tons", "M（累計）", "國家統計局（NBS）",
                            "https://api.db.nomics.world/v22/series/NBS/M_A02091E/A02091E02",
                            "DBnomics API（NBS 鏡像，滾動近 13 個月）",
                            "date 為累計期間末月；DBnomics 只保留滾動 13 個月；www 發布頁與附件未見精煉銅單列"),
    "uranium_etf_d": ("Global X Uranium ETF（URA）收盤價", "USD", "D", "Yahoo Finance",
                      "https://finance.yahoo.com/quote/URA/", "JSON API（Yahoo chart，query2）",
                      "美股交易日收盤後更新；價格未做股息調整"),
    "uranium_etf_adjclose_d": ("Global X Uranium ETF（URA）調整後收盤價", "USD", "D", "Yahoo Finance",
                               "https://finance.yahoo.com/quote/URA/", "JSON API（Yahoo chart，query2）",
                               "美股交易日收盤後更新；含股息與拆股調整"),
    "cn_re_invest_ytd_yoy_m": ("全國房地產開發投資年初至當月累計同比（可比口徑）", "percent", "M（累計）", "國家統計局（NBS）",
                               "https://www.stats.gov.cn/sj/zxfb/", "網頁正文解析（www.stats.gov.cn 發布頁）",
                               "date 為累計期間末月；NBS 約於次月中旬發布；2023-01、2024-01、2025-01、2026-01 無獨立值（1—2 月合併發布）；2020 年以前發布頁不在列表內，未取得"),
    "cn_fai_ytd_amt_m": ("全國固定資產投資（不含農戶）年初至當月累計額", "100m_cny", "M（累計）", "國家統計局（NBS）經東方財富",
                         "https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_ECONOMY_ASSET_INVEST",
                         "JSON API（東方財富 datacenter，BASE_ACCUMULATE）",
                         "date 為累計期間末月；水準值（億元）；東方財富未提供累計同比，同比以 cn_fai_ytd_yoy_m 為準"),
    "u3o8_spot_cameco_m": ("U3O8 現貨月底均價（Cameco 表，UxC＋TradeTech 月底價平均）", "USD/lb", "M", "Cameco（來源 UxC、TradeTech）",
                           CAMECO_URL, "網頁內嵌表格解析（Drupal 表，非 JS）",
                           "date 統一為該月第一天（原表為月底，1988 年為月初）；Cameco 使用條款未檢查"),
    "u3o8_lt_cameco_m": ("U3O8 長期合約月底均價（Cameco 表）", "USD/lb", "M", "Cameco（來源 UxC、TradeTech）",
                         CAMECO_URL, "網頁內嵌表格解析（Drupal 表，非 JS）",
                         "date 統一為該月第一天；2004 年 5 月前長期價格只來自 TradeTech（依 Cameco 頁面說明）；Cameco 使用條款未檢查"),
}


def write_outputs(final_rows):
    rows = sorted(final_rows.values(), key=lambda r: (r[1], r[0]))
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        w.writerows(rows)

    by = {}
    for d, s, v, u in rows:
        by.setdefault(s, []).append(d)
    with CAT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "name_zh", "unit", "frequency", "source_org", "source_url", "method",
                    "first_date", "last_date", "publish_note"])
        for s, (name, unit, freq, org, url, method, note) in SERIES_META.items():
            ds = sorted(by.get(s, []))
            w.writerow([s, name, unit, freq, org, url, method,
                        ds[0] if ds else "", ds[-1] if ds else "", note])
    return by


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=None, help="只新增此日期（含）之後的列，既有列保留")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取重抓")
    args = ap.parse_args()
    start = args.start

    new = []
    log("[1/4] FRED IMF 銅價")
    new += fetch_fred(args.refresh)

    log("[2/4] Yahoo URA")
    new += fetch_uranium(args.refresh)

    log("[3/4] DBnomics NBS（歷史鏡像）")
    pmi_db = dbn_rows("pmi", "cn_pmi_mfg_m", "index", args.refresh)
    fai_db = dbn_rows("fai", "cn_fai_ytd_yoy_m", "percent", args.refresh)
    cu_db = dbn_rows("cu", "cn_cu_refined_ytd_m", "10k_tons", args.refresh)
    new += pmi_db + fai_db + cu_db

    log("[3b] 東方財富 datacenter（PMI 歷史 2008 起、FAI 累計額）")
    new += fetch_em_pmi(args.refresh, {d: v for d, s, v, u in pmi_db})  # 晚於 DBnomics，同月份覆寫
    new += fetch_em_fai(args.refresh)

    log("[4/4] NBS www 發布頁（較新月份，覆寫 DBnomics 同月份）")
    nbs_rows, pmi_nbs, fai_nbs = fetch_nbs_recent(args.refresh)
    # 交叉核對：兩個來源重疊月份應該一致
    db_pmi = {d: v for d, s, v, u in pmi_db}
    for d, v in pmi_nbs.items():
        if d in db_pmi and abs(float(db_pmi[d]) - float(v)) > 1e-9:
            log(f"  [警告] PMI {d} DBnomics={db_pmi[d]} 與 NBS 正文={v} 不一致")
    db_fai = {d: v for d, s, v, u in fai_db}
    for d, v in fai_nbs.items():
        if d in db_fai and abs(float(db_fai[d]) - v) > 1e-9:
            log(f"  [警告] FAI {d} DBnomics={db_fai[d]} 與 NBS 正文={v} 不一致")
    new += nbs_rows

    log("[5] 房地產開發投資累計同比（NBS 發布頁）、Cameco U3O8 月價")
    new += fetch_nbs_realestate(args.refresh)
    new += fetch_cameco(args.refresh)

    existing = load_existing()
    merged = dict(existing)
    added = 0
    for d, s, v, u in new:
        if start and d < start:
            continue
        merged[(d, s)] = (d, s, v, u)
        added += 1
    log(f"新抓到 {added} 列（含覆寫），合併後總列數 {len(merged)}")

    by = write_outputs(merged)
    write_events(EVENT_ROWS)
    log("")
    log("數列摘要（列數 / 最早 / 最新）：")
    for s in SERIES_META:
        ds = sorted(by.get(s, []))
        if ds:
            log(f"  {s}: {len(ds)} 列  {ds[0]} ~ {ds[-1]}")
        else:
            log(f"  {s}: 0 列")
    return 0


if __name__ == "__main__":
    sys.exit(main())
