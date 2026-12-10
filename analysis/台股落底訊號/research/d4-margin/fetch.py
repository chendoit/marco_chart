"""d4：全市場融資融券（上市 TWSE、上櫃 TPEx）日頻抓取。

來源：
- 上市 TWSE：https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date=YYYYMMDD&selectType=MS&response=json
  （市場總計表：融資/融券 張數與融資金額；2001-01-01 起）
- 上櫃 TPEx：https://www.tpex.org.tw/www/zh-tw/margin/balance?date=YYYY/MM/DD&id=&response=json
  （個股明細表的 summary 欄位：合計(張) 與 融資金(仟元)；約 2007 起有資料）
- 交易日曆：TWSE 每月成交資訊 https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=YYYYMM01&response=json

用法：
  python fetch.py            # 抓全部歷史（增量：已有 raw 快取者不重抓）
  python fetch.py --start 2024-01-01
輸出：margin.csv（同目錄）；原始回應存 raw/（可重跑）。
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) research-d4/1.0"
TIMEOUT = 30
SLEEP = 0.5          # 每次成功請求後的間隔（秒）
WORKERS = 2
TWSE_START = dt.date(2001, 1, 1)

HEADER = [
    "date", "market",
    "margin_buy", "margin_sell", "margin_repay", "margin_prev_balance", "margin_balance",
    "short_sell", "short_cover", "short_repay", "short_prev_balance", "short_balance",
    "margin_buy_value", "margin_sell_value", "margin_repay_value",
    "margin_prev_balance_value", "margin_balance_value",
]


def http_get(url: str, cache_path: str, force: bool = False) -> str:
    """回傳文字內容；有快取就讀快取。"""
    if not force and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return f.read()
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    last_err = None
    for attempt in range(8):  # 來源偶發 307/5xx/逾時，退避重試
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                text = r.read().decode("utf-8")
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(min(60, 5 * 2 ** attempt))  # 退避：5,10,20,40,60s
    else:
        raise RuntimeError(f"GET 失敗 {url}: {last_err!r}")
    with open(cache_path, "w", encoding="utf-8") as f:
        f.write(text)
    time.sleep(SLEEP)
    return text


def num(s):
    """去掉千分位，保留為字串數字；空白或 '-' 留空。"""
    if s is None:
        return ""
    s = str(s).strip().replace(",", "")
    if s in ("", "-", "--"):
        return ""
    return s


# ---------- 交易日曆（TWSE 月成交資訊） ----------
def roc_to_date(s: str) -> dt.date:
    y, m, d = s.strip().split("/")
    return dt.date(int(y) + 1911, int(m), int(d))


def trading_calendar(start: dt.date, end: dt.date) -> list[dt.date]:
    days: set[dt.date] = set()
    y, m = start.year, start.month
    months = []
    while (y, m) <= (end.year, end.month):
        months.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1

    def one(ym):
        y, m = ym
        url = ("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?"
               + urllib.parse.urlencode({"date": f"{y:04d}{m:02d}01", "response": "json"}))
        txt = http_get(url, os.path.join(RAW, "calendar", f"{y:04d}{m:02d}.json"))
        return ym, json.loads(txt)

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for (y, m), js in ex.map(one, months):
            if js.get("stat") != "OK":
                continue
            for row in js.get("data", []):
                d = roc_to_date(row[0])
                if start <= d <= end:
                    days.add(d)
    return sorted(days)


# ---------- TWSE 上市 ----------
def twse_day(d: dt.date) -> list[dict]:
    ds = d.strftime("%Y%m%d")
    url = ("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?"
           + urllib.parse.urlencode({"date": ds, "selectType": "MS", "response": "json"}))
    txt = http_get(url, os.path.join(RAW, "twse", f"{ds}.json"))
    js = json.loads(txt)
    if js.get("stat") != "OK" or not js.get("tables"):
        raise RuntimeError(f"TWSE {ds} stat={js.get('stat')!r}")
    rows = {r[0]: r for r in js["tables"][0]["data"]}
    mg = rows.get("融資(交易單位)")
    sh = rows.get("融券(交易單位)")
    mv = rows.get("融資金額(仟元)")
    if mg is None or sh is None:
        return []
    out = {
        "date": d.isoformat(), "market": "上市",
        "margin_buy": num(mg[1]), "margin_sell": num(mg[2]), "margin_repay": num(mg[3]),
        "margin_prev_balance": num(mg[4]), "margin_balance": num(mg[5]),
        # 融券：買進 = 買券還券（回補），賣出 = 融券賣出
        "short_sell": num(sh[2]), "short_cover": num(sh[1]), "short_repay": num(sh[3]),
        "short_prev_balance": num(sh[4]), "short_balance": num(sh[5]),
        "margin_buy_value": "", "margin_sell_value": "", "margin_repay_value": "",
        "margin_prev_balance_value": "", "margin_balance_value": "",
    }
    if mv is not None:
        out.update({
            "margin_buy_value": num(mv[1]), "margin_sell_value": num(mv[2]),
            "margin_repay_value": num(mv[3]),
            "margin_prev_balance_value": num(mv[4]), "margin_balance_value": num(mv[5]),
        })
    return [out]


# ---------- TPEx 上櫃 ----------
def tpex_day(d: dt.date) -> list[dict]:
    ds_slash = d.strftime("%Y/%m/%d")
    ds = d.strftime("%Y%m%d")
    url = ("https://www.tpex.org.tw/www/zh-tw/margin/balance?"
           + urllib.parse.urlencode({"date": ds_slash, "id": "", "response": "json"}))
    txt = http_get(url, os.path.join(RAW, "tpex", f"{ds}.json"))
    js = json.loads(txt)
    tables = js.get("tables") or []
    if not tables:
        return []
    summ = tables[0].get("summary") or []
    if len(summ) < 2:
        return []  # 早期無資料（totalCount=0）
    sh, mv = summ[0], summ[1]          # 合計(張)、融資金(仟元)
    if sh[1] != "合計(張)" or mv[1] != "融資金(仟元)":
        raise RuntimeError(f"TPEx {ds} summary 結構改變: {sh[1]!r} {mv[1]!r}")
    out = {
        "date": d.isoformat(), "market": "上櫃",
        "margin_buy": num(sh[3]), "margin_sell": num(sh[4]), "margin_repay": num(sh[5]),
        "margin_prev_balance": num(sh[2]), "margin_balance": num(sh[6]),
        # 券：券賣 = 融券賣出，券買 = 買券還券（回補）
        "short_sell": num(sh[11]), "short_cover": num(sh[12]), "short_repay": num(sh[13]),
        "short_prev_balance": num(sh[10]), "short_balance": num(sh[14]),
        "margin_buy_value": num(mv[3]), "margin_sell_value": num(mv[4]),
        "margin_repay_value": num(mv[5]),
        "margin_prev_balance_value": num(mv[2]), "margin_balance_value": num(mv[6]),
    }
    return [out]


# ---------- 大盤融資維持率（無每日官方表格；只收官方公布過的數字） ----------
# 證交所沒有每日公布的維持率表格。下列為證交所以新聞稿形式公布、經媒體轉載的數字，
# 口徑是「全市場信用交易整戶擔保維持率」（融資＋融券合併計算，上市＋上櫃）。
# 民間或平台數字（財經M平方、CMoney）因無法取得原始資料或已停更，不收錄。
MAINTENANCE_HEADER = ["date", "market", "maintenance_ratio", "source"]
MAINTENANCE_ROWS = [
    {
        "date": "2022-09-28", "market": "全市場", "maintenance_ratio": "157",
        "source": "TWSE新聞稿｜整戶擔保維持率｜當日「平均值」｜來源：中央社經 TechNews 轉載 https://finance.technews.tw/2022/09/29/taiwan-stock-guarantee-maintenance-rate/",
    },
    {
        "date": "2026-07-27", "market": "全市場", "maintenance_ratio": "175",
        "source": "TWSE新聞稿｜整戶擔保維持率｜統計至當日｜來源：工商時報 https://www.ctee.com.tw/news/20260729700106-439901 、經濟日報 https://money.udn.com/money/amp/story/5607/9656675",
    },
]


def write_maintenance(path: str):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MAINTENANCE_HEADER)
        w.writeheader()
        for r in sorted(MAINTENANCE_ROWS, key=lambda r: (r["date"], r["market"], r["source"])):
            w.writerow(r)
    print(f"寫入 {path}：{len(MAINTENANCE_ROWS)} 列", flush=True)


def run_day(args):
    d, kind = args
    try:
        return kind, d, (twse_day(d) if kind == "上市" else tpex_day(d)), None
    except Exception as e:  # 記錄錯誤，不中斷整批
        return kind, d, [], repr(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=None, help="起始日 YYYY-MM-DD，預設 2001-01-01")
    ap.add_argument("--end", default=None, help="結束日 YYYY-MM-DD，預設今天")
    a = ap.parse_args()
    start = dt.date.fromisoformat(a.start) if a.start else TWSE_START
    end = dt.date.fromisoformat(a.end) if a.end else dt.date.today()

    days = trading_calendar(start, end)
    print(f"交易日 {len(days)} 天：{days[0]} ~ {days[-1]}", flush=True)

    jobs = [(d, k) for d in days for k in ("上市", "上櫃")]
    errors = []
    results: dict[tuple[str, str], dict] = {}
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for kind, d, rows, err in ex.map(run_day, jobs):
            done += 1
            if err:
                errors.append((d.isoformat(), kind, err))
            for r in rows:
                results[(r["date"], r["market"])] = r
            if done % 500 == 0:
                print(f"進度 {done}/{len(jobs)}", flush=True)

    # 輸出（主鍵 date,market 不重複；依日期、市場排序）
    out_rows = [results[k] for k in sorted(results, key=lambda k: (k[0], k[1]))]
    keys = [(r["date"], r["market"]) for r in out_rows]
    assert len(keys) == len(set(keys)), "主鍵重複"
    path = os.path.join(HERE, "margin.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        for r in out_rows:
            w.writerow(r)
    print(f"寫入 {path}：{len(out_rows)} 列", flush=True)
    write_maintenance(os.path.join(HERE, "margin_maintenance.csv"))
    if errors:
        print(f"錯誤 {len(errors)} 筆（前 20）：", flush=True)
        for e in errors[:20]:
            print("  ", e, flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    sys.exit(main())
