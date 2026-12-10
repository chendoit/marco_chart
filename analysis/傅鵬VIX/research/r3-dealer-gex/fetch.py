# -*- coding: utf-8 -*-
"""任務 r3：SPX 做市商 Gamma 敞口相關數列（只取得資料，不做分析）。

來源：
  A. SqueezeMetrics DIX.csv（公開，日頻，2011 起）-> sm_spx_gex、sm_spx_dix
  B. 本機唯讀 C:/code/2026-03-24-GEX-lieta/gex_analysis.db（ticker='spx'）-> lieta_spx_*（10 條）
  C. 本機唯讀 C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db
     表 gex_screener（ticker='SPX'）-> lieta_eod_spx_*（4 條）

用法：
  python fetch.py                    # 增量：讀 raw 快取，合併進 series_r3.csv
  python fetch.py --start 2024-01-01 # 只處理此日期（含）之後
  python fetch.py --refresh          # 忽略 raw/ 快取，重新下載 DIX.csv

規則：
  - DB 的 date 保留原始值，不做位移（位移規則寫在 report.md / series_catalog.csv）。
  - NULL 不補 0，直接跳過該點。
  - 合併寫入：不刪除既有列；同 (date, series) 以本次抓到的值覆蓋。
  - 只用標準函式庫；唯讀開啟 SQLite（mode=ro）。
"""
import argparse
import csv
import os
import sqlite3
import sys
import time
import urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(HERE, "raw")
SERIES_CSV = os.path.join(HERE, "series_r3.csv")
CATALOG_CSV = os.path.join(HERE, "series_catalog.csv")

DIX_URL = "https://squeezemetrics.com/monitor/static/DIX.csv"
DIX_RAW = os.path.join(RAW_DIR, "squeezemetrics_DIX.csv")

GEX_DB = "C:/code/2026-03-24-GEX-lieta/gex_analysis.db"
EOD_DB = "C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db"

HEADER = ["date", "series", "value", "unit"]
CATALOG_HEADER = ["series", "name_zh", "unit", "frequency", "source_org", "source_url",
                  "method", "first_date", "last_date", "publish_note"]

GEX_NOTE = ("DB 日期 = 列上的 date，本 CSV 不位移。依 04-負Gamma避險.md 驗證："
            "daily_levels／daily_gamma_summary 的第 D+1 列代表 D 日收盤後的狀態，"
            "與 D 日現貨對齊時需把日期往前移一個交易日。")
EOD_NOTE = ("goldmine gex_screener 的 date 已是 as-of（落地時已換成 as-of，原始快照日記在 src_date 欄，"
            "本 CSV 不另行位移）。現貨是 as-of 前一個 NYSE 交易日收盤。")


def log(msg):
    print(msg, flush=True)


def _to_float(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return f


def _fmt(v):
    return repr(float(v)) if v is not None else ""


# ---------------------------------------------------------------- A. SqueezeMetrics
def fetch_dix(refresh=False):
    os.makedirs(RAW_DIR, exist_ok=True)
    if refresh or not os.path.exists(DIX_RAW):
        log(f"下載 {DIX_URL}")
        req = urllib.request.Request(DIX_URL, headers={"User-Agent": "research-fetch/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
        with open(DIX_RAW, "wb") as f:
            f.write(body)
        time.sleep(0.5)
    else:
        log(f"使用快取 {DIX_RAW}")
    rows = []
    with open(DIX_RAW, "r", encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            d = rec.get("date")
            if not d:
                continue
            rows.append((d, _to_float(rec.get("gex")), _to_float(rec.get("dix"))))
    out = []
    for d, gex, dix in rows:
        if gex is not None:
            out.append((d, "sm_spx_gex", gex, "usd"))
        if dix is not None:
            out.append((d, "sm_spx_dix", dix, "ratio"))
    return out


# ---------------------------------------------------------------- B. lieta gex_analysis.db
def _ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _dump_raw(name, cols, rows):
    os.makedirs(RAW_DIR, exist_ok=True)
    p = os.path.join(RAW_DIR, name)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    return p


def fetch_gex_db():
    conn = _ro(GEX_DB)
    out = []
    raw_all = []

    def emit(series, unit, sql, scale=None):
        rows = conn.execute(sql).fetchall()
        raw_all.append((series, len(rows)))
        for d, v in rows:
            fv = _to_float(v)
            if fv is None:
                continue
            if scale:
                fv = fv / scale
            out.append((d, series, fv, unit))

    B = 1e9
    emit("lieta_spx_net_gamma", "usd_billion",
         "SELECT date, net_gamma FROM daily_gamma_summary WHERE ticker='spx' ORDER BY date", B)
    emit("lieta_spx_call_gamma", "usd_billion",
         "SELECT date, call_gamma FROM daily_gamma_summary WHERE ticker='spx' ORDER BY date", B)
    emit("lieta_spx_put_gamma", "usd_billion",
         "SELECT date, put_gamma FROM daily_gamma_summary WHERE ticker='spx' ORDER BY date", B)
    emit("lieta_spx_gamma_0dte", "usd_billion",
         "SELECT date, SUM(net_gamma) FROM daily_gamma_by_expiry "
         "WHERE ticker='spx' AND dte = 0 AND net_gamma IS NOT NULL GROUP BY date ORDER BY date", B)
    emit("lieta_spx_gamma_non0dte", "usd_billion",
         "SELECT date, SUM(net_gamma) FROM daily_gamma_by_expiry "
         "WHERE ticker='spx' AND dte != 0 AND net_gamma IS NOT NULL GROUP BY date ORDER BY date", B)
    emit("lieta_spx_gamma_flip_ce", "index_pts",
         "SELECT date, gamma_flip_ce FROM daily_levels WHERE ticker='spx' ORDER BY date")
    emit("lieta_spx_call_wall_ce", "index_pts",
         "SELECT date, call_wall_ce FROM daily_levels WHERE ticker='spx' ORDER BY date")
    emit("lieta_spx_put_wall_ce", "index_pts",
         "SELECT date, put_wall_ce FROM daily_levels WHERE ticker='spx' ORDER BY date")

    conn.close()
    # 原始查詢結果快照（供核對）
    _dump_raw("gex_analysis_spx_daily_gamma_summary.csv", ["date", "net_gamma", "call_gamma", "put_gamma"],
              _ro(GEX_DB).execute("SELECT date, net_gamma, call_gamma, put_gamma FROM daily_gamma_summary "
                                  "WHERE ticker='spx' ORDER BY date").fetchall())
    _dump_raw("gex_analysis_spx_daily_levels.csv",
              ["date", "gamma_flip_ce", "call_wall_ce", "put_wall_ce"],
              _ro(GEX_DB).execute("SELECT date, gamma_flip_ce, call_wall_ce, put_wall_ce FROM daily_levels "
                                  "WHERE ticker='spx' ORDER BY date").fetchall())
    return out


# ---------------------------------------------------------------- C. goldmine eod_metrics.db
def fetch_eod_db():
    conn = _ro(EOD_DB)
    rows = conn.execute(
        "SELECT date, net_gex, gamma_flip, flip_distance_pct, regime_raw, src_date, is_stale "
        "FROM gex_screener WHERE ticker='SPX' ORDER BY date"
    ).fetchall()
    conn.close()
    _dump_raw("eod_metrics_gex_screener_SPX.csv",
              ["date", "net_gex", "gamma_flip", "flip_distance_pct", "regime_raw", "src_date", "is_stale"],
              rows)
    out = []
    for d, net, flip, dist, regime, _src, _stale in rows:
        n = _to_float(net)
        if n is not None:
            out.append((d, "lieta_eod_spx_net_gex", n, "usd"))
        f = _to_float(flip)
        if f is not None:
            out.append((d, "lieta_eod_spx_gamma_flip", f, "index_pts"))
        p = _to_float(dist)
        if p is not None:
            out.append((d, "lieta_eod_spx_flip_dist_pct", p, "pct"))
        if regime not in (None, ""):
            # 文字標籤原樣保留（-GEX / NEUTRAL / +GEX 等），不轉數值
            out.append((d, "lieta_eod_spx_regime", str(regime).strip(), "category_label"))
    return out


# ---------------------------------------------------------------- merge & write
def load_existing():
    rows = {}
    if not os.path.exists(SERIES_CSV):
        return rows
    with open(SERIES_CSV, "r", newline="", encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            rows[(rec["date"], rec["series"])] = (rec["value"], rec["unit"])
    return rows


def write_series(rows):
    with open(SERIES_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for (d, s) in sorted(rows, key=lambda k: (k[1], k[0])):
            v, u = rows[(d, s)]
            w.writerow([d, s, v, u])


CATALOG = [
    ("sm_spx_gex", "SqueezeMetrics SPX GEX（替代 SpotGamma SPX GEX）", "usd", "daily",
     "SqueezeMetrics", DIX_URL, "CSV 下載（gex 欄）", "2011-05-02",
     "SqueezeMetrics 免費 DIX 頁，日頻；口徑與 SpotGamma 不同（僅假設 dealer 長 call、短 put），金額不可互換。"),
    ("sm_spx_dix", "SqueezeMetrics SPX DIX（暗池指數）", "ratio", "daily",
     "SqueezeMetrics", DIX_URL, "CSV 下載（dix 欄）", "2011-05-02",
     "同上，日頻；公布延遲依 SqueezeMetrics 頁面更新節奏（未實測）。"),
    ("lieta_spx_net_gamma", "SPX 淨 Gamma（lieta）", "usd_billion", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_gamma_summary.net_gamma / 1e9）", "2024-08-01", GEX_NOTE + " 單位為 lieta 原值 /1e9，實際口徑（$/pt 或 $/1%）未確認。"),
    ("lieta_spx_call_gamma", "SPX Call Gamma（lieta）", "usd_billion", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_gamma_summary.call_gamma / 1e9）", "2024-08-01", GEX_NOTE),
    ("lieta_spx_put_gamma", "SPX Put Gamma（lieta）", "usd_billion", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_gamma_summary.put_gamma / 1e9）", "2024-08-01", GEX_NOTE),
    ("lieta_spx_gamma_0dte", "SPX 0DTE 淨 Gamma（lieta）", "usd_billion", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_gamma_by_expiry 中 dte=0 的 net_gamma 加總 / 1e9）", "2024-08-01",
     GEX_NOTE + " 當日無 dte=0 列則不輸出該日。"),
    ("lieta_spx_gamma_non0dte", "SPX 非 0DTE 淨 Gamma（lieta）", "usd_billion", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_gamma_by_expiry 中 dte!=0 的 net_gamma 加總 / 1e9）", "2024-08-01",
     GEX_NOTE + " dte 為 NULL 的列不計入（SQL 條件排除）。"),
    ("lieta_spx_gamma_flip_ce", "SPX Gamma Flip（CE 口徑，lieta）", "index_pts", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_levels.gamma_flip_ce）", "2024-08-01", GEX_NOTE),
    ("lieta_spx_call_wall_ce", "SPX Call Wall（CE 口徑，lieta）", "index_pts", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_levels.call_wall_ce）", "2024-08-01", GEX_NOTE),
    ("lieta_spx_put_wall_ce", "SPX Put Wall（CE 口徑，lieta）", "index_pts", "daily",
     "Lieta（本機 gex_analysis.db）", "C:/code/2026-03-24-GEX-lieta/gex_analysis.db",
     "SQLite 唯讀（daily_levels.put_wall_ce）", "2024-08-01", GEX_NOTE),
    ("lieta_eod_spx_net_gex", "SPX 淨 GEX（lieta goldmine gex_screener）", "usd", "daily",
     "Lieta goldmine（本機 eod_metrics.db）", "C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db",
     "SQLite 唯讀（gex_screener.net_gex, ticker='SPX'）", "2026-07-16", EOD_NOTE +
     " 單位依 goldmine 文件標為美元，基準（每 1 點或每 1%）未確認。"),
    ("lieta_eod_spx_gamma_flip", "SPX Gamma Flip（lieta goldmine gex_screener）", "index_pts", "daily",
     "Lieta goldmine（本機 eod_metrics.db）", "C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db",
     "SQLite 唯讀（gex_screener.gamma_flip）", "2026-07-16", EOD_NOTE),
    ("lieta_eod_spx_flip_dist_pct", "SPX 現貨距 Gamma Flip %（lieta goldmine）", "pct", "daily",
     "Lieta goldmine（本機 eod_metrics.db）", "C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db",
     "SQLite 唯讀（gex_screener.flip_distance_pct）", "2026-07-16", EOD_NOTE + " 正負號依來源欄位原值。"),
    ("lieta_eod_spx_regime", "SPX Gamma 環境標籤（lieta goldmine）", "category_label", "daily",
     "Lieta goldmine（本機 eod_metrics.db）", "C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db",
     "SQLite 唯讀（gex_screener.regime_raw，原樣保留文字）", "2026-07-16",
     EOD_NOTE + " 此為文字標籤，不是數值；後續若要數值化需另訂規則。"),
]


def write_catalog(rows):
    stats = defaultdict(lambda: [None, None])
    for (d, s) in rows:
        st = stats[s]
        if st[0] is None or d < st[0]:
            st[0] = d
        if st[1] is None or d > st[1]:
            st[1] = d
    with open(CATALOG_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CATALOG_HEADER)
        for (s, name, unit, freq, org, url, method, _first_src, note) in CATALOG:
            first, last = stats[s] if s in stats else (None, None)
            w.writerow([s, name, unit, freq, org, url, method,
                        first or "", last or "", note])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=None, help="只保留此日期（含）之後的列，YYYY-MM-DD")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取重新下載 DIX.csv")
    args = ap.parse_args()

    new_rows = []
    new_rows += fetch_dix(refresh=args.refresh)
    new_rows += fetch_gex_db()
    new_rows += fetch_eod_db()

    if args.start:
        new_rows = [r for r in new_rows if r[0] >= args.start]

    merged = load_existing()
    for d, s, v, u in new_rows:
        merged[(d, s)] = (_fmt(v) if isinstance(v, float) else str(v), u)
    write_series(merged)
    write_catalog(merged)

    counts = defaultdict(int)
    latest = {}
    for (d, s) in merged:
        counts[s] += 1
        if s not in latest or d > latest[s]:
            latest[s] = d
    log(f"寫入 {SERIES_CSV}，總列數 {len(merged)}")
    for s in sorted(counts):
        log(f"  {s}: {counts[s]} 列，最新 {latest[s]}")


if __name__ == "__main__":
    sys.exit(main())
