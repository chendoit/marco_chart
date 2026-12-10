# -*- coding: utf-8 -*-
"""r5 中國供給與宏觀缺口實測探針（只探測、不寫入 fetch.py / series_r5.csv / report.md）。

測試項目：
  A. 精煉銅產量（#18）
     A1. data.stats.gov.cn easyquery（A02091E）— curl_cffi chrome 指紋、session+首頁 cookie、Referer、http/英文路徑變體
     A2. TradingEconomics 公開頁（china/refined-copper-production）— 看 meta 描述是否含最新值
     A3. 東方財富 datacenter 是否有精煉銅/有色產量報表（搜尋 RPT_*，已知無）
  B. 中國 PMI 歷史（東方財富 RPT_ECONOMY_PMI，全期）與 固定資產投資（RPT_ECONOMY_ASSET_INVEST，全期）
  C. 房地產開發投資累計同比（#19）
     C1. 國家統計局 sj/zxfb 列表頁逐頁收集「房地產市場基本情況」發布頁，解析「全國房地產開發投資 X 億元，同比 ±Y%」
     C2. 東方財富若無房地產投資報表則記錄為缺

輸出：probe_china_out/ 下的 CSV（實測列）與 summary.json，probe_china_raw/ 為原始頁快取。
執行：set PYTHONUTF8=1 ; venv\\Scripts\\python.exe probe_china_macro.py [--skip-nbs-re]
"""
import argparse
import csv
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

from curl_cffi import requests as cr

HERE = Path(__file__).resolve().parent
OUT = HERE / "probe_china_out"
RAW = HERE / "probe_china_raw"
R5_CSV = HERE / "series_r5.csv"
GAP = 0.6
_last = [0.0]
SUMMARY = {}


def log(msg):
    print(msg, flush=True)


def get(url, **kw):
    gap = GAP - (time.time() - _last[0])
    if gap > 0:
        time.sleep(gap)
    try:
        r = cr.get(url, impersonate="chrome", timeout=40, **kw)
    finally:
        _last[0] = time.time()
    return r


def cached_text(name, url):
    RAW.mkdir(exist_ok=True)
    p = RAW / name
    if p.exists():
        return p.read_text(encoding="utf-8")
    r = get(url)
    if r.status_code != 200:
        return None
    p.write_text(r.text, encoding="utf-8")
    return r.text


def load_r5():
    rows = {}
    with open(R5_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[(r["series"], r["date"])] = float(r["value"])
    return rows


# ---------------- A1：data.stats.gov.cn ----------------
def probe_nbs_easyquery():
    q = urllib.parse.urlencode([
        ("m", "QueryData"), ("dbcode", "hgyd"), ("rowcode", "zb"), ("colcode", "sj"),
        ("wds", "[]"), ("dfwds", '[{"wdcode":"zb","valuecode":"A02091E"}]')])
    res = {}
    # 1. 直接請求
    r = get("https://data.stats.gov.cn/easyquery.htm?" + q)
    res["direct_chrome"] = r.status_code
    # 2. 先取首頁 cookie，再帶 Referer 請求
    s = cr.Session(impersonate="chrome")
    h = s.get("https://data.stats.gov.cn/", timeout=40)
    res["home"] = h.status_code
    r2 = s.get("https://data.stats.gov.cn/easyquery.htm?" + q,
               headers={"Referer": "https://data.stats.gov.cn/easyquery.htm?cn=A01"}, timeout=40)
    res["session_referer"] = r2.status_code
    # 3. http 與英文路徑
    res["http_scheme"] = get("http://data.stats.gov.cn/easyquery.htm?" + q).status_code
    res["english_path"] = get("https://data.stats.gov.cn/english/easyquery.htm?" + q).status_code
    # 4. 其他列表頁路徑（看 WAF 是否只擋 easyquery）
    res["gjsj_index"] = get("https://data.stats.gov.cn/gjsj/").status_code
    res["waf_body_sample"] = "" if r.status_code == 200 else re.sub(r"\s+", " ", r.text)[:120]
    log(f"[A1] easyquery: {res}")
    SUMMARY["A1_nbs_easyquery"] = res
    return res


# ---------------- A2：TradingEconomics 公開頁 ----------------
def probe_te():
    res = {}
    for key, url in [("copper_production", "https://tradingeconomics.com/china/refined-copper-production"),
                     ("real_estate_investment", "https://tradingeconomics.com/china/real-estate-investment")]:
        r = get(url)
        meta = re.search(r'<meta name="description" content="([^"]*)"', r.text)
        res[key] = {"status": r.status_code, "meta": meta.group(1)[:300] if meta else None}
    log(f"[A2] TE: {json.dumps(res, ensure_ascii=False)}")
    SUMMARY["A2_trading_economics"] = res
    return res


# ---------------- B：東方財富 datacenter ----------------
EM = "https://datacenter-web.eastmoney.com/api/data/v1/get"


def em_fetch_all(report, sort_col="REPORT_DATE"):
    rows, page, pages = [], 1, None
    while True:
        u = (f"{EM}?reportName={report}&columns=ALL&pageNumber={page}&pageSize=200"
             f"&sortColumns={sort_col}&sortTypes=-1")
        j = get(u).json()
        if not j.get("success"):
            raise RuntimeError(f"{report} fail: {ascii(j.get('message'))}")
        res = j["result"]
        pages = res["pages"]
        rows.extend(res["data"])
        if page >= pages:
            break
        page += 1
    return rows


def em_date(row):
    return row["REPORT_DATE"][:10]


def probe_pmi_and_fai(r5):
    out = {}
    # PMI 全期
    pmi = em_fetch_all("RPT_ECONOMY_PMI")
    pmi = sorted(pmi, key=em_date)
    OUT.mkdir(exist_ok=True)
    with open(OUT / "em_pmi_full.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "mfg_pmi", "nonmfg_pmi"])
        for r in pmi:
            w.writerow([em_date(r), r["MAKE_INDEX"], r["NMAKE_INDEX"]])
    d_first, d_last = em_date(pmi[0]), em_date(pmi[-1])
    # 與 series_r5 重疊比對
    cmp_rows = []
    for r in pmi:
        d = em_date(r)
        ref = r5.get(("cn_pmi_mfg_m", d))
        if ref is not None:
            cmp_rows.append((d, r["MAKE_INDEX"], ref, abs(r["MAKE_INDEX"] - ref) < 1e-9))
    out["pmi"] = {
        "rows": len(pmi), "first": d_first, "last": d_last,
        "unit": "index", "latest3": [(em_date(r), r["MAKE_INDEX"]) for r in pmi[-3:]],
        "overlap_n": len(cmp_rows), "overlap_match": sum(1 for x in cmp_rows if x[3]),
        "overlap_mismatch": [x for x in cmp_rows if not x[3]][:5],
        "overlap_range": (cmp_rows[0][0], cmp_rows[-1][0]) if cmp_rows else None,
    }
    log(f"[B] PMI: {out['pmi']}")

    # FAI（固定資產投資）全期
    fai = em_fetch_all("RPT_ECONOMY_ASSET_INVEST")
    fai = sorted(fai, key=em_date)
    with open(OUT / "em_fai_full.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "month_base_100m", "month_yoy_pct", "ytd_amount_100m"])
        for r in fai:
            w.writerow([em_date(r), r.get("BASE"), r.get("BASE_SAME"), r.get("BASE_ACCUMULATE")])
    amt = {em_date(r): r.get("BASE_ACCUMULATE") for r in fai}
    # 以累計額自算累計同比（僅供比對；NBS 採可比口徑，會有差）
    derived = {}
    for d, v in amt.items():
        y, m = int(d[:4]), int(d[5:7])
        prev = f"{y - 1:04d}-{m:02d}-01"
        if v and amt.get(prev):
            derived[d] = (v / amt[prev] - 1) * 100
    cmp_fai = []
    for d in sorted(derived):
        ref = r5.get(("cn_fai_ytd_yoy_m", d))
        if ref is not None:
            cmp_fai.append((d, round(derived[d], 2), ref))
    diffs = [abs(a - b) for _, a, b in cmp_fai]
    out["fai"] = {
        "rows": len(fai), "first": em_date(fai[0]), "last": em_date(fai[-1]),
        "unit": "亿元（累計額）；同比欄為單月/累計額比對用",
        "latest3_ytd_amount": [(em_date(r), r.get("BASE_ACCUMULATE")) for r in fai[-3:]],
        "cum_yoy_derived_vs_nbs_overlap": cmp_fai,
        "max_abs_diff_pp": round(max(diffs), 2) if diffs else None,
        "mean_abs_diff_pp": round(sum(diffs) / len(diffs), 2) if diffs else None,
        "note_missing_field": "東方財富未提供『年初至當月累計同比』欄，只能以累計額自算",
    }
    log(f"[B] FAI: rows={out['fai']['rows']} {out['fai']['first']}..{out['fai']['last']} "
        f"max_diff={out['fai']['max_abs_diff_pp']} pp  n_overlap={len(cmp_fai)}")
    return out


def probe_em_realestate():
    """C2：東方財富是否有房地產開發投資報表（已知 RPT_ECONOMY_HOUSE_PRICE 為 70 城房價，非投資）。"""
    found = {}
    for name in ["RPT_ECONOMY_HOUSE_PRICE", "RPT_ECONOMY_HOSE_INDEX", "RPT_ECONOMY_ASSET_INVEST"]:
        j = get(f"{EM}?reportName={name}&columns=ALL&pageNumber=1&pageSize=1").json()
        found[name] = {"ok": j.get("success"), "fields": list((j.get("result") or {}).get("data", [{}])[0].keys())[:12] if j.get("success") else None}
    log(f"[C2] 東方財富房地產相關報表: {json.dumps(found, ensure_ascii=False)[:400]}")
    SUMMARY["C2_em_realestate"] = found
    return found


# ---------------- C1：國家統計局房地產市場基本情況 ----------------
RE_TITLE = re.compile(r"房地產市場基本情況|房地产市场基本情况|房地產開發投資|房地产开发投资")
RE_INV_SIMPLE = re.compile(r"全国房地产开发投资([\d.,]+)亿元，(?:同比|比上年)(下降|增长)([\d.]+)%")


def collect_nbs_realestate_links(max_pages=90):
    base = "https://www.stats.gov.cn/sj/zxfb/"
    links = {}
    names = ["index.html"] + [f"index_{i}.html" for i in range(1, max_pages)]
    empty_run = 0
    for nm in names:
        t = cached_text("nbs_zxfb_" + nm, base + nm)
        if t is None:
            empty_run += 1
            if empty_run >= 2:
                break
            continue
        empty_run = 0
        for href, title in re.findall(r"href=\"([^\"]+)\"[^>]*title='([^']*)'", t):
            if RE_TITLE.search(title):
                url = urllib.parse.urljoin(base, href)
                m = re.search(r"/t(\d{8})_", url)
                links[url] = (title, m.group(1) if m else "")
    log(f"[C1] 房地產相關發布頁連結數: {len(links)}")
    return links


def parse_re_release(html_text):
    txt = re.sub(r"<[^>]+>", "", html_text)
    txt = txt.replace("&nbsp;", " ")
    m = RE_INV_SIMPLE.search(txt.replace("全國", "全国").replace("房地產", "房地产").replace("開發", "开发").replace("億元", "亿元"))
    if not m:
        return None
    txt = txt.replace("全國", "全国").replace("房地產", "房地产").replace("開發", "开发").replace("億元", "亿元")
    before = txt[max(0, m.start() - 40):m.start()]
    pm = list(re.finditer(r"(?:(\d{1,2})\s*[—\-–]\s*)?(\d{1,2})月份", before))
    if pm:
        month = int(pm[-1].group(2))
    elif "上半年" in before:
        month = 6
    elif re.search(r"\d{4}年[，,]$", before):
        month = 12  # 年度發布：「2025年，全國房地產開發投資…」
    else:
        return None
    amt = float(m.group(1).replace(",", ""))
    pct = float(m.group(3)) * (-1 if m.group(2) == "下降" else 1)
    return {"cum_month": month, "amount_100m": amt, "cum_yoy_pct": pct,
            "snippet": txt[m.start():m.start() + 60]}


def probe_nbs_realestate(skip):
    if skip:
        return {"skipped": True}
    links = collect_nbs_realestate_links()
    recs = []
    for url, (title, ds) in sorted(links.items(), key=lambda kv: kv[1][1]):
        name = "nbs_re_" + Path(urllib.parse.urlparse(url).path).name
        t = cached_text(name, url)
        if t is None:
            recs.append({"url": url, "title": title, "err": "fetch"})
            continue
        p = parse_re_release(t)
        if p is None:
            recs.append({"url": url, "title": title, "err": "parse"})
            continue
        y = None
        my = re.search(r"(\d{4})年", title)
        if my:
            y = int(my.group(1))
        else:
            y = int(ds[:4])
        recs.append({"url": url, "title": title, "release": ds, "year": y, **p})
    ok = [r for r in recs if "amount_100m" in r]
    fail = [r for r in recs if "amount_100m" not in r]
    OUT.mkdir(exist_ok=True)
    with open(OUT / "nbs_realestate_invest_ytd.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["release_date", "title", "year", "cum_month", "date_period_end", "amount_100m", "cum_yoy_pct", "url"])
        for r in sorted(ok, key=lambda x: (x["year"], x["cum_month"])):
            per = f"{r['year']}-{r['cum_month']:02d}-01"
            w.writerow([r["release"], r["title"], r["year"], r["cum_month"], per,
                        r["amount_100m"], r["cum_yoy_pct"], r["url"]])
    summ = {"parsed": len(ok), "failed": len(fail), "failed_examples": [(r["title"], r.get("err")) for r in fail[:8]]}
    if ok:
        pers = sorted(f"{r['year']}-{r['cum_month']:02d}" for r in ok)
        summ["first"], summ["last"] = pers[0], pers[-1]
    log(f"[C1] 房地產解析: {summ}")
    return summ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-nbs-re", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    r5 = load_r5()
    SUMMARY["A1_nbs_easyquery"] = probe_nbs_easyquery()
    SUMMARY["A2_trading_economics"] = probe_te()
    SUMMARY["B_em"] = probe_pmi_and_fai(r5)
    SUMMARY["C2_em_realestate"] = probe_em_realestate()
    SUMMARY["C1_nbs_realestate"] = probe_nbs_realestate(args.skip_nbs_re)
    (OUT / "summary.json").write_text(json.dumps(SUMMARY, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    log("SUMMARY written: " + str(OUT / "summary.json"))


if __name__ == "__main__":
    sys.exit(main())
