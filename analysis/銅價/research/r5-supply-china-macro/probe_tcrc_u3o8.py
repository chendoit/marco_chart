# -*- coding: utf-8 -*-
"""
r5 缺口探測（只讀、不改 fetch.py / series_r5.csv / report.md）。

探測兩個缺口：
  A. #17 銅精礦 TC/RC
     - 年度 Benchmark TC/RC（2015–2026）：每筆列出來源 URL，抓取原文後檢查數字是否出現（自動核對）。
     - SMM 季度／半年度／周度／月度 TC 列表頁：只能取得標題與日期，數值由 JS 載入（需驗證碼），本腳本不繞過。
  B. #20 U3O8 現貨價格
     - Cameco 月底均價（UxC + TradeTech 平均）：HTML 內嵌完整月度表（1988 起），解析後存成 CSV。
     - FRED PURANUSDM（IMF 鈾價，USD/lb，月）：CSV 端點，無 UA 可取得。
     - TradingEconomics 鈾頁：取 meta 摘要作交叉比對參考。
     - Cameco vs FRED 重疊月份的水準差與月報酬相關性。

用法（Windows，PYTHONUTF8=1）：
  set PYTHONUTF8=1
  venv\\Scripts\\python.exe analysis\\銅價\\research\\r5-supply-china-macro\\probe_tcrc_u3o8.py [--refresh]

輸出：
  probe_raw\\        原始回應快取（--refresh 會重抓）
  probe_out\\        cameco_uranium_monthly.csv、fred_puranusdm.csv、
                     tc_benchmark_annual.csv、smm_tc_list_titles.csv、summary.json
"""
import csv
import json
import re
import statistics
import subprocess
import sys
import html as htmllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "probe_raw"
OUT = HERE / "probe_out"
RAW.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
REFRESH = "--refresh" in sys.argv

FETCH_LOG = []


def fetch(url, name, use_ua=True):
    """用 curl 子程序抓取（FRED 帶自訂 UA 會卡住，故可關閉 UA）。回傳 bytes 或 None。"""
    p = RAW / name
    if p.exists() and p.stat().st_size > 0 and not REFRESH:
        FETCH_LOG.append({"url": url, "file": name, "http": "cache", "bytes": p.stat().st_size})
        return p.read_bytes()
    cmd = ["curl", "-sL", "--compressed", "-m", "40", "-o", str(p), "-w", "%{http_code}"]
    if use_ua:
        cmd += ["-A", UA]
    cmd.append(url)
    r = subprocess.run(cmd, capture_output=True, text=True)
    code = r.stdout.strip()
    size = p.stat().st_size if p.exists() else 0
    FETCH_LOG.append({"url": url, "file": name, "http": code, "bytes": size})
    if code != "200" or size == 0:
        return None
    return p.read_bytes()


def strip_tags(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = htmllib.unescape(s)
    return re.sub(r"\s+", " ", s)


# ---------------------------------------------------------------- A1. 年度 Benchmark TC/RC
# 每筆：年度、TC(USD/t)、RC(c/lb)、來源 URL、核對用正則、來源類型
# 核對結果：verified = 抓到原文且正則命中；search_only = 只見於搜尋摘要，未能核對原文
BENCH = [
    {"year": 2015, "tc": 107.0, "rc_c": 10.7,
     "url": "https://www.fastmarkets.com/insights/comment-what-next-for-copper-tc-rc-benchmark-as-antofagasta-begins-breakaway/",
     "pat": r"107|10\.7 cents|\$107"},
    {"year": 2016, "tc": 97.35, "rc_c": 9.735,
     "url": "https://www.fastmarkets.com/insights/lme-week-2016-2017-copper-concs-tc-rcs-seen-rising-smelters-have-upper-hand/",
     "pat": r"\$97\.35"},
    {"year": 2017, "tc": 92.5, "rc_c": 9.25,
     "url": "https://news.metal.com/newscontent/100710736/Freeport-Settles-Copper-Concentrate-Term-TCs-at-925-per-tonne-for-Chinese-Buyers-in-2017-SMM-Reports",
     "pat": r"\$92\.5 per tonne"},
    {"year": 2018, "tc": 82.25, "rc_c": 8.225,
     "url": "https://news.metal.com/newscontent/100773578/Tongling-Freeport-set-2018-TCRCs-at-82258225-cents",
     "pat": r"\$82\.25/8\.225"},
    {"year": 2019, "tc": 80.8, "rc_c": 8.08,
     "url": "https://www.mining.com/web/copper-benchmark-deal-signals-shifting-supply-dynamics-2019-andy-home/",
     "pat": r"\$80\.80 per tonne"},
    {"year": 2020, "tc": 62.0, "rc_c": 6.2,
     "url": "https://www.engineeringnews.co.za/article/freeport-lower-2021-copper-charges-signal-sixth-drop-for-benchmark-2020-12-15",
     "pat": r"2020 benchmark of \$62 a tonne"},
    {"year": 2021, "tc": 59.5, "rc_c": 5.95,
     "url": "https://www.engineeringnews.co.za/article/freeport-lower-2021-copper-charges-signal-sixth-drop-for-benchmark-2020-12-15",
     "pat": r"\$59\.50 a tonne"},
    {"year": 2022, "tc": 65.0, "rc_c": 6.5,
     "url": "https://www.mining.com/web/freeport-settles-six-year-high-copper-charges-for-2023-with-chinese-smelters/",
     "pat": r"set at \$65 per tonne"},
    {"year": 2023, "tc": 88.0, "rc_c": 8.8,
     "url": "https://www.mining.com/web/freeport-settles-six-year-high-copper-charges-for-2023-with-chinese-smelters/",
     "pat": r"\$88 a tonne"},
    {"year": 2024, "tc": 80.0, "rc_c": 8.0,
     "url": "https://www.mining.com/web/antofagasta-agrees-lower-2024-copper-charges-with-chinese-smelter-at-80-per-ton-sources/",
     "pat": r"\$80 a metric ton"},
    {"year": 2025, "tc": 21.25, "rc_c": 2.125,
     "url": "https://www.kitco.com/news/off-the-wire/2025-12-19/antofagasta-agrees-zero-copper-processing-charges-2026-chinese-smelter",
     "pat": r"\$21\.25 a ton"},
    {"year": 2026, "tc": 0.0, "rc_c": 0.0,
     "url": "https://www.kitco.com/news/off-the-wire/2025-12-19/antofagasta-agrees-zero-copper-processing-charges-2026-chinese-smelter",
     "pat": r"\$0 per ton and 0 cents per pound"},
]


def check_bench():
    rows = []
    cache = {}
    for b in BENCH:
        u = b["url"]
        if u not in cache:
            name = "bench_" + re.sub(r"[^A-Za-z0-9]+", "_", u)[-60:] + ".html"
            cache[u] = fetch(u, name)
        raw = cache[u]
        status = "fetch_failed"
        snippet = ""
        if raw:
            txt = strip_tags(raw.decode("utf-8", "ignore"))
            m = re.search(b["pat"], txt)
            if m:
                status = "verified"
                s = max(0, m.start() - 80)
                snippet = txt[s:m.end() + 60]
            else:
                status = "pattern_not_found"
        rows.append({
            "year": b["year"], "tc_usd_t": b["tc"], "rc_c_lb": b["rc_c"],
            "source_url": u, "check": status, "snippet": snippet,
        })
    return rows


# ---------------------------------------------------------------- A1b. CSPT 季度現貨採購指導（已核對的項目）
# 只收有原文核對的項目；其餘（例如 2026 年 Platts 現貨 TC 評估）僅記錄在 probe_tcrc_u3o8.md
CSPT_Q = [
    {"period": "2025Q1", "tc_usd_t": 25.0, "rc_c_lb": 2.5,
     "url": "https://www.metal.com/en/newscontent/103110733",
     "pat": r"finalised at \$25/mt and 2\.5¢/lb"},
    {"period": "2025Q2", "tc_usd_t": None, "rc_c_lb": None,
     "url": "https://news.metal.com/newscontent/103255444-CSPT-Team-Skips-Second-Quarter-Copper-Concentrate-Spot-Purchase-Guidance",
     "pat": r"decide not to set a second quarter copper concentrate spot purchase guidance"},
]


def check_cspt_q():
    rows = []
    for q in CSPT_Q:
        name = "cspt_" + re.sub(r"[^A-Za-z0-9]+", "_", q["url"])[-60:] + ".html"
        raw = fetch(q["url"], name)
        status, snippet = "fetch_failed", ""
        if raw:
            txt = strip_tags(raw.decode("utf-8", "ignore"))
            m = re.search(q["pat"], txt)
            status = "verified" if m else "pattern_not_found"
            if m:
                snippet = txt[max(0, m.start() - 80):m.end() + 60]
        rows.append({"period": q["period"], "tc_usd_t": q["tc_usd_t"],
                     "rc_c_lb": q["rc_c_lb"], "source_url": q["url"],
                     "check": status, "snippet": snippet})
    return rows


# ---------------------------------------------------------------- A2. SMM 列表頁（只取標題與日期）
SMM_LISTS = {
    "194": "周度 進口銅精礦指數 TC",
    "212": "月度 進口銅精礦指數 TC",
    "216": "銅精礦長單 TC（半年度）",
    "218": "銅精礦採購指導加工費（季度）",
}


def smm_titles():
    rows = []
    for lid, label in SMM_LISTS.items():
        raw = fetch(f"https://hq.smm.cn/copper/list/{lid}", f"smm_list_{lid}.html")
        if not raw:
            rows.append({"list": lid, "label": label, "title": "FETCH_FAILED", "url": ""})
            continue
        t = raw.decode("utf-8", "ignore")
        for name, url in re.findall(
                r'"name":"([^"]*?)","url":"(https://hq\.smm\.cn/copper/content/[^"]+)"', t):
            rows.append({"list": lid, "label": label, "title": name, "url": url})
    return rows


# ---------------------------------------------------------------- B1. Cameco 月底均價（內嵌表）
def cameco():
    raw = fetch("https://www.cameco.com/invest/markets/uranium-price", "cameco_uranium_price.html")
    if not raw:
        return None, {"status": "fetch_failed"}
    t = raw.decode("utf-8", "ignore")
    rows = []
    seen = {}
    dup_same, dup_conflict = 0, 0
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        d = re.search(r"views-field-field-monthly-date\">\s*(\d{4})/(\d{2})/(\d{2})", tr)
        if not d:
            continue
        spot = re.search(r"views-field-field-spot-price\">\s*([0-9.]*)\s*<", tr)
        lt = re.search(r"views-field-field-long-term-price\">\s*([0-9.]*)\s*<", tr)
        rec = {
            "date": f"{d.group(1)}-{d.group(2)}-{d.group(3)}",
            "spot_usd_lb": float(spot.group(1)) if spot and spot.group(1) else None,
            "long_term_usd_lb": float(lt.group(1)) if lt and lt.group(1) else None,
        }
        # 來源表有重複月份列：同日同值記為重複並去除；同日不同值則保留兩筆並計數
        key = rec["date"]
        if key in seen:
            if seen[key] == rec:
                dup_same += 1
                continue
            dup_conflict += 1
        seen[key] = rec
        rows.append(rec)
    with open(OUT / "cameco_uranium_monthly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "spot_usd_lb", "long_term_usd_lb"])
        w.writeheader()
        w.writerows(rows)
    info = {
        "status": "ok", "rows": len(rows),
        "first": rows[0]["date"] if rows else None,
        "last": rows[-1]["date"] if rows else None,
        "last_spot_rows": [r for r in rows if r["spot_usd_lb"] is not None][-3:],
        "has_csv_link": bool(re.search(r"\.csv", t)),
        "dup_identical_removed": dup_same,
        "dup_conflicting_kept": dup_conflict,
    }
    return rows, info


# ---------------------------------------------------------------- B2. FRED PURANUSDM
def fred():
    raw = fetch("https://fred.stlouisfed.org/graph/fredgraph.csv?id=PURANUSDM",
                "fred_PURANUSDM.csv", use_ua=False)
    if not raw:
        return None, {"status": "fetch_failed"}
    rows = []
    for r in csv.DictReader(raw.decode("utf-8", "ignore").splitlines()):
        v = r.get("PURANUSDM", "").strip()
        rows.append({"date": r["observation_date"],
                     "usd_lb": float(v) if v not in ("", ".") else None})
    with open(OUT / "fred_puranusdm.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "usd_lb"])
        w.writeheader()
        w.writerows(rows)
    info = {"status": "ok", "rows": len(rows), "first": rows[0]["date"],
            "last": rows[-1]["date"], "last_rows": rows[-3:]}
    return rows, info


# ---------------------------------------------------------------- B3. TradingEconomics 摘要
def tradingeconomics():
    raw = fetch("https://tradingeconomics.com/commodity/uranium", "te_uranium.html")
    if not raw:
        return {"status": "fetch_failed"}
    t = raw.decode("utf-8", "ignore")
    desc = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', t)
    return {"status": "ok", "bytes": len(raw),
            "meta_description": htmllib.unescape(desc.group(1)) if desc else None}


# ---------------------------------------------------------------- 比對 Cameco vs FRED
def compare(cam_rows, fred_rows):
    cam = {r["date"][:7]: r["spot_usd_lb"] for r in cam_rows if r["spot_usd_lb"] is not None}
    fr = {r["date"][:7]: r["usd_lb"] for r in fred_rows if r["usd_lb"] is not None}
    common = sorted(set(cam) & set(fr))
    if not common:
        return {"overlap": 0}
    lvl = [(c, cam[c], fr[c]) for c in common]
    rel = [abs(a - b) / a for _, a, b in lvl]
    # 月報酬相關性（需相鄰月）
    ra, rb = [], []
    for i in range(1, len(common)):
        p, c = common[i - 1], common[i]
        if p in cam and c in cam and p in fr and c in fr:
            ra.append(cam[c] / cam[p] - 1)
            rb.append(fr[c] / fr[p] - 1)
    corr = statistics.correlation(ra, rb) if len(ra) > 2 else None
    return {
        "overlap": len(common),
        "first": common[0], "last": common[-1],
        "mean_abs_pct_diff": round(statistics.mean(rel) * 100, 2),
        "max_abs_pct_diff": round(max(rel) * 100, 2),
        "mom_return_corr": round(corr, 4) if corr is not None else None,
        "sample_last6": [{"month": c, "cameco": a, "fred": b} for c, a, b in lvl[-6:]],
    }


def main():
    summary = {}
    bench = check_bench()
    with open(OUT / "tc_benchmark_annual.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(bench[0].keys()))
        w.writeheader()
        w.writerows(bench)
    summary["tc_benchmark"] = [{k: r[k] for k in ("year", "tc_usd_t", "rc_c_lb", "check")} for r in bench]

    cspt = check_cspt_q()
    with open(OUT / "tc_cspt_quarterly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cspt[0].keys()))
        w.writeheader()
        w.writerows(cspt)
    summary["cspt_quarterly"] = [{k: r[k] for k in ("period", "tc_usd_t", "rc_c_lb", "check")} for r in cspt]

    titles = smm_titles()
    with open(OUT / "smm_tc_list_titles.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["list", "label", "title", "url"])
        w.writeheader()
        w.writerows(titles)
    summary["smm_title_counts"] = {lid: sum(1 for t in titles if t["list"] == lid) for lid in SMM_LISTS}

    cam_rows, cam_info = cameco()
    summary["cameco"] = cam_info
    fred_rows, fred_info = fred()
    summary["fred"] = fred_info
    summary["tradingeconomics"] = tradingeconomics()
    if cam_rows and fred_rows:
        summary["cameco_vs_fred"] = compare(cam_rows, fred_rows)

    summary["fetch_log"] = FETCH_LOG
    with open(OUT / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    print(json.dumps({k: v for k, v in summary.items() if k != "fetch_log"},
                     ensure_ascii=False, indent=2, default=str))
    print("fetch_log 筆數:", len(FETCH_LOG))


if __name__ == "__main__":
    main()
