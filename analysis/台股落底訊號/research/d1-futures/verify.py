# -*- coding: utf-8 -*-
"""d1-futures 驗收：主鍵、週末、最新日期、TAIFEX vs FinMind 重疊期全面比對、隨機 3 日交叉核對（市場未平倉另端點比對）。
輸出寫到 raw/verify_output.txt 並印出。"""
import csv
import datetime as dt
import io
import json
import os
import random
import sys
import zipfile
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
out_lines = []


def out(s=""):
    print(s, flush=True)
    out_lines.append(str(s))


def read_csv(name):
    with open(os.path.join(HERE, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def fnum(x):
    return None if x in (None, "") else int(x)


# ------------------------------------------------ 1. 結構檢查
inst = read_csv("institutional_futures.csv")
mkt = read_csv("market_oi.csv")
bym = read_csv("market_oi_by_month.csv")
out("== 結構檢查")
for name, rows, key in [("institutional_futures.csv", inst, ("date", "contract", "institution")),
                        ("market_oi.csv", mkt, ("date", "contract")),
                        ("market_oi_by_month.csv", bym, ("date", "contract", "delivery_month"))]:
    keys = [tuple(r[k] for k in key) for r in rows]
    dup = len(keys) - len(set(keys))
    dates = sorted({r["date"] for r in rows})
    weekend = [d for d in dates if dt.date.fromisoformat(d).weekday() >= 5]
    out(f"{name}: {len(rows)} 列；主鍵重複 {dup}；週末日期 {len(weekend)}；起 {dates[0]} 迄 {dates[-1]}；不同日期數 {len(dates)}")
    if weekend:
        out(f"  週末日期範例：{weekend[:5]}")
out(f"最新日期：三大法人 {max(r['date'] for r in inst)}；全市場 {max(r['date'] for r in mkt)}")

# 來源分布
from collections import Counter
out(f"三大法人來源分布：{dict(Counter(r['source'] for r in inst))}")
out(f"三大法人分類名稱：{sorted(set(r['institution'] for r in inst))}")
out(f"三大法人商品：{sorted(set(r['contract'] for r in inst))}")

# ------------------------------------------------ 2. FinMind 全面比對（重疊期 TAIFEX vs FinMind）
out("\n== TAIFEX vs FinMind 全重疊期比對")
qs = urllib.parse.urlencode({"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": "TX",
                             "start_date": "2018-06-05", "end_date": dt.date.today().isoformat()})
fm_all = {}
codes = {"TX": "臺股期貨", "MTX": "小型臺指期貨", "TMF": "微型臺指期貨"}
INST_MAP = {"自營商": "自營商", "投信": "投信", "外資": "外資及陸資", "外資及陸資": "外資及陸資"}
for code, cname in codes.items():
    q = urllib.parse.urlencode({"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": code,
                                "start_date": "2018-06-05", "end_date": dt.date.today().isoformat()})
    req = urllib.request.Request(f"https://api.finmindtrade.com/api/v4/data?{q}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        j = json.loads(r.read().decode("utf-8"))
    for r in j["data"]:
        fm_all[(r["date"], cname, INST_MAP[r["institutional_investors"]])] = r

taifex_rows = [r for r in inst if r["source"] == "TAIFEX"]
compared = 0
miss_fm = 0
mismatch = Counter()
mismatch_dates = set()
examples = []
fields = [("long_oi", "long_open_interest_balance_volume"), ("short_oi", "short_open_interest_balance_volume"),
          ("long_oi_value", "long_open_interest_balance_amount"), ("short_oi_value", "short_open_interest_balance_amount"),
          ("long_trade", "long_deal_volume"), ("short_trade", "short_deal_volume"),
          ("long_trade_value", "long_deal_amount"), ("short_trade_value", "short_deal_amount")]
for r in taifex_rows:
    k = (r["date"], r["contract"], r["institution"])
    fm = fm_all.get(k)
    if fm is None:
        miss_fm += 1
        continue
    compared += 1
    for tf, ff in fields:
        if fnum(r[tf]) != fm[ff]:
            mismatch[tf] += 1
            mismatch_dates.add(r["date"])
            if len(examples) < 8:
                examples.append((k, tf, r[tf], fm[ff]))
    # 淨額欄位（TAIFEX 官方值）是否等於 FinMind long-short
    if fnum(r["net_oi"]) != fm["long_open_interest_balance_volume"] - fm["short_open_interest_balance_volume"]:
        mismatch["net_oi"] += 1
out(f"TAIFEX 列數 {len(taifex_rows)}；有對應 FinMind 列 {compared}；FinMind 缺列 {miss_fm}")

out(f"欄位不一致次數：{dict(mismatch) if mismatch else '無'}；不一致日期：{sorted(mismatch_dates)}")
for e in examples:
    out(f"  不一致範例：{e}")

# FinMind 在視窗內但 TAIFEX 缺列的情況（反向檢查）
tx_keys = {(r["date"], r["contract"], r["institution"]) for r in taifex_rows}
window_start = (dt.date.today().replace(year=dt.date.today().year - 3)).isoformat()
rev_missing = [k for k in fm_all if k[0] >= window_start and k not in tx_keys]
out(f"FinMind 在 TAIFEX 視窗內但 TAIFEX 無列：{len(rev_missing)} 筆 {rev_missing[:5]}")

# ------------------------------------------------ 3. 隨機 3 日：三大法人 CSV vs FinMind（另一來源）
random.seed(20261105)
pool = sorted({r["date"] for r in taifex_rows})
sample_days = random.sample(pool, 3)
out(f"\n== 隨機抽 3 日（視窗內）：{sample_days}")
for d in sample_days:
    for cname in codes.values():
        for inst_name in ["自營商", "投信", "外資及陸資"]:
            cand = [x for x in taifex_rows if x["date"] == d and x["contract"] == cname and x["institution"] == inst_name]
            if not cand:
                out(f"  {d} {cname} {inst_name}: 當日此商品無資料（例如微台 2024-07-29 前未上市），略過")
                continue
            r = cand[0]
            fm = fm_all[(d, cname, inst_name)]
            ok = (fnum(r["long_oi"]) == fm["long_open_interest_balance_volume"]
                  and fnum(r["short_oi"]) == fm["short_open_interest_balance_volume"]
                  and fnum(r["long_oi_value"]) == fm["long_open_interest_balance_amount"]
                  and fnum(r["short_oi_value"]) == fm["short_open_interest_balance_amount"])
            out(f"  {d} {cname} {inst_name}: TAIFEX 多方OI={r['long_oi']} 空方OI={r['short_oi']} 淨OI={r['net_oi']} | FinMind 多={fm['long_open_interest_balance_volume']} 空={fm['short_open_interest_balance_volume']} -> {'一致' if ok else '不一致'}")

# ------------------------------------------------ 4. 隨機 3 日：全市場未平倉 zip 來源 vs 逐月 CSV 端點
out("\n== 全市場未平倉：年度 zip 來源 vs 逐月 CSV 端點（隨機 3 個已結束年度日期）")
import calendar  # noqa: E402
random.seed(7)
mk_pool = sorted({r["date"] for r in mkt if int(r["date"][:4]) <= 2025})
mk_days = random.sample(mk_pool, 3)
for d in mk_days:
    y, m = int(d[:4]), int(d[5:7])
    first = dt.date(y, m, 1)
    last = dt.date(y, m, calendar.monthrange(y, m)[1])
    cache = {}
    for code in ["TX", "MTX", "TMF"]:
        body = urllib.parse.urlencode({"down_type": "1", "queryStartDate": first.strftime("%Y/%m/%d"),
                                       "queryEndDate": last.strftime("%Y/%m/%d"), "commodity_id": code}).encode()
        req = urllib.request.Request("https://www.taifex.com.tw/cht/3/futDataDown", data=body,
                                     headers={"User-Agent": UA, "Referer": "https://www.taifex.com.tw/cht/3/dlFutDailyMarketView"})
        with urllib.request.urlopen(req, timeout=120) as r:
            cache[code] = r.read().decode("cp950")
    for code, cname in [("TX", "臺股期貨"), ("MTX", "小型臺指期貨"), ("TMF", "微型臺指期貨")]:
        oi_sum = 0
        vol_sum = 0
        for row in csv.DictReader(io.StringIO(cache[code])):
            row = {(k or "").strip(): (v or "") for k, v in row.items()}
            if row["交易日期"].strip() != d.replace("-", "/"):
                continue
            if "/" in row["到期月份(週別)"]:
                continue
            if row.get("交易時段", "一般").strip() == "一般":
                oi_sum += int(row["未沖銷契約數"]) if row["未沖銷契約數"].strip() not in ("", "-") else 0
            vol_sum += int(row["成交量"]) if row["成交量"].strip() not in ("", "-") else 0
        cand = [x for x in mkt if x["date"] == d and x["contract"] == cname]
        if not cand:
            out(f"  {d} {cname}: 當日此商品無市場未平倉列，略過")
            continue
        mine = cand[0]
        same_oi = int(mine["total_oi"]) == oi_sum
        out(f"  {d} {cname}: 本 CSV total_oi={mine['total_oi']}；逐月端點加總 OI={oi_sum} -> {'一致' if same_oi else '不一致'}；"
            f"total_volume={mine['total_volume']} vs 逐月端點 {vol_sum + 0}（含盤後）")

with open(os.path.join(RAW, "verify_output.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out_lines) + "\n")
out("\nVERIFY DONE")
