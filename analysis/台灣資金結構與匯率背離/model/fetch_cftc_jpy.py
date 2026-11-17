"""抓 CFTC Legacy Futures-Only 日圓（JPY）期貨 COT 週資料。

來源：CFTC Public Reporting（Socrata）資料集 6dca-aqww（Legacy Futures Only）。
用法：
    venv\\Scripts\\python.exe fetch_cftc_jpy.py [--start 1986-01-01]

輸出：
    cftc_jpy_cot.csv        長表，主鍵 (contract, date)
    raw/097741_legacy.json  來源原始回應快取（每次執行覆寫）
"""
import argparse
import csv
import json
import os
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = os.path.join(HERE, "cftc_jpy_cot.csv")
BASE = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
UA = "research-fetch/1.0"
TIMEOUT = 60
LIMIT = 50000

CONTRACT = "JPY"
CODE = "097741"

# 輸出欄位 -> 來源欄位（注意 CFTC Legacy 原欄名即拼作 noncomm_postions_spread_all）
FIELD_MAP = {
    "open_interest": "open_interest_all",
    "noncomm_long": "noncomm_positions_long_all",
    "noncomm_short": "noncomm_positions_short_all",
    "noncomm_spread": "noncomm_postions_spread_all",
}
OUT_COLS = [
    "date",
    "contract",
    "open_interest",
    "noncomm_long",
    "noncomm_short",
    "noncomm_spread",
]


def get_json(params, retries=3):
    url = BASE + "?" + urllib.parse.urlencode(params, safe="$'=,")
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.read().decode("utf-8")
        except Exception as e:  # noqa: BLE001 - 重試後再拋出
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"請求失敗：{url}：{last}")


def fetch_jpy(start):
    params = {
        "$where": (
            f"cftc_contract_market_code='{CODE}' AND futonly_or_combined='FutOnly' "
            f"AND report_date_as_yyyy_mm_dd >= '{start}T00:00:00.000'"
        ),
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": str(LIMIT),
    }
    text = get_json(params)
    os.makedirs(RAW, exist_ok=True)
    raw_path = os.path.join(RAW, f"{CODE}_legacy.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        f.write(text)
    recs = json.loads(text)
    if len(recs) >= LIMIT:
        raise RuntimeError(f"回傳筆數達上限 {LIMIT}，資料可能被截斷，需改為分頁抓取")
    return recs


def to_int(v):
    if v is None or v == "":
        return None
    return int(round(float(v)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="1986-01-01", help="報告日下限（含）")
    args = ap.parse_args()

    recs = fetch_jpy(args.start)
    if not recs:
        raise RuntimeError(f"{CONTRACT}（{CODE}）無資料")

    names = {r.get("contract_market_name") for r in recs}
    print(
        f"{CONTRACT} ({CODE}): {len(recs)} 筆，商品名稱 {sorted(names)}，"
        f"{recs[0]['report_date_as_yyyy_mm_dd'][:10]} ~ "
        f"{recs[-1]['report_date_as_yyyy_mm_dd'][:10]}"
    )

    rows = []
    for r in recs:
        if r.get("futonly_or_combined") != "FutOnly":
            raise RuntimeError(f"出現非 FutOnly 列：{r.get('futonly_or_combined')}")
        rec = {
            "date": r["report_date_as_yyyy_mm_dd"][:10],
            "contract": CONTRACT,
        }
        for out_col, src_col in FIELD_MAP.items():
            rec[out_col] = to_int(r.get(src_col))
        rows.append(rec)

    rows.sort(key=lambda x: (x["contract"], x["date"]))
    keys = [(x["contract"], x["date"]) for x in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError("主鍵 (contract, date) 重複")

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(OUT_COLS)
        for x in rows:
            w.writerow(["" if x[c] is None else x[c] for c in OUT_COLS])
    print(f"寫入 {OUT}：{len(rows)} 列")


if __name__ == "__main__":
    main()
