# -*- coding: utf-8 -*-
"""探測（probe）：美國精煉銅進口「數量」可得性。

只做調查與實測，不寫入 series_r2.csv / fetch.py / report.md。
用法（設 PYTHONUTF8=1）：
    venv\\Scripts\\python.exe probe_imports_qty.py [census|comtrade|usgs|all]

- Census 金鑰從 .env 讀取，只在記憶體中使用，絕不列印或寫檔。
- 所有回應原文存到 probe_raw/（不含金鑰；金鑰只在 URL 參數中，存檔前遮掉）。
"""
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
RAW = HERE / "probe_raw"
RAW.mkdir(exist_ok=True)
ENV_FILE = Path("C:/code/2025-12-05-MacroMicro-Data/.env")
SERIES_CSV = HERE / "series_r2.csv"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TIMEOUT = 90
CENSUS_URL = "https://api.census.gov/data/timeseries/intltrade/imports/hs"
COMTRADE_URL = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"


def load_census_key():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("US_CENSUS_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("US_CENSUS_API_KEY 不在 .env 內")


def redact(s, secret):
    return str(s).replace(secret, "***") if secret else str(s)


def save_raw(name, text, secret=None):
    (RAW / name).write_text(redact(text, secret), encoding="utf-8")


def load_series_amounts():
    """讀 series_r2.csv 的金額（USD），回傳 {series: {YYYY-MM: value}}。"""
    out = {}
    with SERIES_CSV.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["series"] in ("us_cu_imports_val_m", "us_cu_cathode_imports_val_m"):
                out.setdefault(row["series"], {})[row["date"][:7]] = float(row["value"])
    return out


# ---------------- Census ----------------

def census_get(key, params, tag):
    p = {"key": key, **params}
    r = requests.get(CENSUS_URL, params=p, timeout=TIMEOUT, headers={"User-Agent": UA})
    save_raw(f"census_{tag}.txt", r.text, key)
    return r.status_code, r.text


def census_rows(text):
    try:
        data = json.loads(text)
    except Exception:
        return None, text[:300]
    return data[0], data[1:]


def census_probe(key):
    print("\n=== Census：數量欄位與層級探測 ===")
    fields = ("CTY_CODE,CTY_NAME,I_COMMODITY,GEN_VAL_MO,GEN_QY1_MO,GEN_QY2_MO,"
              "CON_QY1_MO,CON_QY2_MO,UNIT_QY1,UNIT_QY2,GEN_QY1_MO_FLAG,GEN_QY2_MO_FLAG")
    results = {}
    # 1) HS4 7403 / HS6 740311，從 2015-01 起，全部國家合計（CTY_CODE=-）
    for lvl, comm in [("HS4", "7403"), ("HS6", "740311")]:
        status, text = census_get(key, {"get": fields, "COMM_LVL": lvl, "I_COMMODITY": comm,
                                        "CTY_CODE": "-", "time": "from 2015-01"},
                                  f"{lvl}_{comm}_qty")
        head, rows = census_rows(text)
        print(f"[{lvl} {comm}] HTTP {status}")
        if head is None:
            print("  非 JSON：", rows)
            continue
        idx = {h: i for i, h in enumerate(head)}
        nonzero = [r for r in rows if r[idx["GEN_QY1_MO"]] not in ("0", "")]
        units = sorted({r[idx["UNIT_QY1"]] for r in rows})
        flags = sorted({r[idx["GEN_QY1_MO_FLAG"]] for r in rows})
        print(f"  列數 {len(rows)}；GEN_QY1_MO 非零列 {len(nonzero)}；UNIT_QY1 {units}；FLAG {flags}")
        results[f"{lvl}_{comm}"] = (head, rows)

    # 2) HS10 子目：先列出 7403 底下的 HS10 代碼（以 2025-01 為基準月）
    status, text = census_get(key, {"get": "I_COMMODITY,I_COMMODITY_SDESC,I_COMMODITY_LDESC",
                                    "COMM_LVL": "HS10", "time": "2025-01"}, "hs10_codes_2025_01")
    head, rows = census_rows(text)
    hs10 = []
    if head is not None:
        hs10 = [r for r in rows if r[0].startswith("7403")]
    print(f"\n[HS10 代碼清單] HTTP {status}；7403 底下 HS10 子目數：{len(hs10)}")
    for r in hs10:
        print("  ", r[0], "|", r[1])

    # 3) 對每個 HS10 查數量欄位（從 2024-01 起，足以看是否有數值）
    for r in hs10:
        code = r[0]
        status, text = census_get(key, {"get": fields, "COMM_LVL": "HS10", "I_COMMODITY": code,
                                        "CTY_CODE": "-", "time": "from 2024-01"},
                                  f"HS10_{code}_qty")
        head2, rows2 = census_rows(text)
        if head2 is None:
            print(f"  {code}: 非 JSON {rows2[:120]}")
            continue
        idx = {h: i for i, h in enumerate(head2)}
        g = [x[idx["GEN_QY1_MO"]] for x in rows2]
        u = sorted({x[idx["UNIT_QY1"]] for x in rows2})
        fl = sorted({x[idx["GEN_QY1_MO_FLAG"]] for x in rows2})
        nz = sum(1 for x in g if x not in ("0", ""))
        print(f"  {code}: 列 {len(rows2)}；GEN_QY1_MO 非零 {nz}；UNIT_QY1 {u}；FLAG {fl}；"
              f"樣本 {g[-3:]}")
        results[f"HS10_{code}"] = (head2, rows2)
    return results


def census_summary(results, amounts):
    print("\n=== Census 數量與金額交叉核對 ===")
    for key_name, (head, rows) in results.items():
        idx = {h: i for i, h in enumerate(head)}
        whole = [r for r in rows if r[idx["CTY_CODE"]] == "-"]
        if not whole:
            continue
        months = [r[idx["time"]] for r in whole] if "time" in idx else []
        print(f"\n[{key_name}] 全球合計列數 {len(whole)}；起訖 "
              f"{months[0] if months else '-'} ～ {months[-1] if months else '-'}")
        for r in whole[-3:]:
            print("  ", r[idx["time"]], "GEN_QY1_MO=", r[idx["GEN_QY1_MO"]],
                  "GEN_QY2_MO=", r[idx["GEN_QY2_MO"]], "CON_QY1_MO=", r[idx["CON_QY1_MO"]],
                  "CON_QY2_MO=", r[idx["CON_QY2_MO"]], "UNIT1=", r[idx["UNIT_QY1"]],
                  "UNIT2=", r[idx["UNIT_QY2"]], "VAL=", r[idx["GEN_VAL_MO"]])


def census_full_history(key):
    """2015-01 起的完整歷史：HS4 7403、HS6 740311，以及 7403 底下所有 HS10 子目。

    HS10 子目代碼以 2015-01、2018-01、2022-01、2026-01 四個基準月的清單取聯集，
    避免只用單一年份漏掉代碼改版前後的子目。
    """
    print("\n=== Census 完整歷史（2015-01 起）===")
    fields = ("CTY_CODE,I_COMMODITY,GEN_VAL_MO,GEN_QY1_MO,GEN_QY2_MO,CON_QY1_MO,"
              "UNIT_QY1,UNIT_QY2,GEN_QY1_MO_FLAG")
    codes = set()
    for base in ["2015-01", "2018-01", "2022-01", "2026-01"]:
        status, text = census_get(key, {"get": "I_COMMODITY,I_COMMODITY_SDESC",
                                        "COMM_LVL": "HS10", "time": base},
                                  f"hs10_codes_{base}")
        head, rows = census_rows(text)
        if head is None:
            print(f"  基準月 {base} 非 JSON")
            continue
        found = {r[0] for r in rows if r[0].startswith("7403")}
        print(f"  基準月 {base}：7403 HS10 子目 {len(found)} 個")
        codes |= found
    codes = sorted(codes)
    print("  聯集 HS10 代碼：", codes)

    series = {}
    for lvl, comm in [("HS4", "7403"), ("HS6", "740311")] + [("HS10", c) for c in codes]:
        status, text = census_get(key, {"get": fields, "COMM_LVL": lvl, "I_COMMODITY": comm,
                                        "CTY_CODE": "-", "time": "from 2015-01"},
                                  f"full_{lvl}_{comm}")
        head, rows = census_rows(text)
        if head is None:
            print(f"  [{lvl} {comm}] 非 JSON")
            continue
        idx = {h: i for i, h in enumerate(head)}
        per = {}
        for r in rows:
            if r[idx["CTY_CODE"]] != "-":
                continue
            per[r[idx["time"]]] = {
                "val": int(r[idx["GEN_VAL_MO"]]),
                "qty": r[idx["GEN_QY1_MO"]],
                "unit": r[idx["UNIT_QY1"]],
                "flag": r[idx["GEN_QY1_MO_FLAG"]],
                "qty2": r[idx["GEN_QY2_MO"]],
                "unit2": r[idx["UNIT_QY2"]],
                "con_qty": r[idx["CON_QY1_MO"]],
            }
        series[(lvl, comm)] = per
        units = sorted({v["unit"] for v in per.values()})
        nz = sum(1 for v in per.values() if v["qty"] not in ("0", ""))
        print(f"  [{lvl} {comm}] 月數 {len(per)}；起 {min(per)} 訖 {max(per)}；"
              f"數量非零 {nz}；UNIT {units}；FLAG {sorted({v['flag'] for v in per.values()})}")
    return series, codes


def cross_check(series, codes, amounts):
    print("\n=== 交叉核對 ===")
    hs4 = series.get(("HS4", "7403"), {})
    hs6 = series.get(("HS6", "740311"), {})
    months = sorted(hs4)
    # (a) HS4 金額 = 底下 HS10 子目金額加總？
    diffs = []
    for m in months:
        s = sum(series[("HS10", c)][m]["val"] for c in codes
                if ("HS10", c) in series and m in series[("HS10", c)])
        diffs.append((m, hs4[m]["val"] - s))
    nz = [(m, d) for m, d in diffs if d != 0]
    print(f"(a) HS4 7403 金額 − Σ HS10 子目金額：非零月數 {len(nz)} / {len(months)}；"
          f"前 5 個非零 {nz[:5]}")
    # (b) HS6 740311 金額 = HS10 7403110000 金額？
    c_cath = series.get(("HS10", "7403110000"), {})
    eq = sum(1 for m in months if m in hs6 and m in c_cath and hs6[m]["val"] == c_cath[m]["val"])
    print(f"(b) HS6 740311 金額 = HS10 7403110000 金額：一致月數 {eq} / {len(months)}")
    # (c) series_r2.csv 的金額 vs Census GEN_VAL_MO
    for name, lvl_comm in [("us_cu_imports_val_m", ("HS4", "7403")),
                           ("us_cu_cathode_imports_val_m", ("HS6", "740311"))]:
        src = series.get(lvl_comm, {})
        csv_m = amounts.get(name, {})
        mism = [m for m in csv_m if m in src and int(csv_m[m]) != src[m]["val"]]
        print(f"(c) {name} vs Census {lvl_comm[1]}：CSV 月數 {len(csv_m)}，"
              f"Census 月數 {len(src)}，不一致月數 {len(mism)}，共同月數 "
              f"{len([m for m in csv_m if m in src])}")
    # (d) 隱含單價（USD/t）= 金額 / (kg/1000)，以 HS10 7403110000 為陰極
    print("(d) 隱含單價 USD/t（陰極 7403110000 = 金額 / 噸）")
    prices = []
    for m in months:
        if m in c_cath and c_cath[m]["unit"] == "KG" and c_cath[m]["qty"] not in ("0", ""):
            tons = int(c_cath[m]["qty"]) / 1000
            prices.append((m, c_cath[m]["val"] / tons, tons))
    if prices:
        vals = [p for _, p, _ in prices]
        out_of_band = [(m, round(p)) for m, p, _ in prices if not (8000 <= p <= 15000)]
        print(f"    可計算月數 {len(prices)}；最小 {min(vals):,.0f}；最大 {max(vals):,.0f}；"
              f"超出 8,000–15,000 的月數 {len(out_of_band)}：{out_of_band[:12]}")
        for m, p, t in prices[-6:]:
            print(f"    {m}: {t:,.1f} t；{p:,.0f} USD/t")
        yrs = {}
        for m, p, _ in prices:
            yrs.setdefault(m[:4], []).append(p)
        print("    年度中位數 USD/t（月度陣列）：")
        for y in sorted(yrs):
            vs = sorted(yrs[y])
            print(f"      {y}: 中位 {vs[len(vs)//2]:,.0f}；最小 {vs[0]:,.0f}；最大 {vs[-1]:,.0f}；月 {len(vs)}")
    # (e) 外部對照：Kitco 2026-09-04 報導「2026 年 7 月美國進口精煉銅及銅合金 225,094 公噸」
    #     （來源 Census）。以 HS10 八碼加總 2026-07 的 KG 換算公噸比對。
    if "2026-07" in series.get(("HS10", "7403110000"), {}):
        tot = 0
        for c in codes:
            rec = series.get(("HS10", c), {}).get("2026-07")
            if rec and rec["qty"] not in ("0", ""):
                tot += int(rec["qty"])
        print(f"(e) 2026-07 全 7403 HS10 加總 = {tot/1000:,.1f} 公噸（Kitco 報導 225,094 公噸）")
    return months, prices


# ---------------- UN Comtrade（公開預覽端點，無金鑰）----------------

def months_between(start, end):
    y, m = start
    out = []
    while (y, m) <= end:
        out.append(f"{y}{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def comtrade_get(cmd, period):
    """單一 (cmd, period) 請求；有快取就讀快取；429 時退避重試。"""
    path = RAW / f"comtrade_{cmd}_{period}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")), True
    import time
    params = {"reporterCode": 842, "partnerCode": 0, "flowCode": "M",
              "cmdCode": cmd, "period": period}
    for attempt in range(8):
        r = requests.get(COMTRADE_URL, params=params, timeout=TIMEOUT,
                         headers={"User-Agent": UA, "Accept": "application/json"})
        if r.status_code == 429:
            time.sleep(4 + attempt * 2)
            continue
        if r.status_code != 200:
            return {"_http": r.status_code, "_text": r.text[:300]}, False
        data = r.json()
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        time.sleep(1.5)
        return data, False
    return {"_http": 429, "_text": "retries exhausted"}, False


def comtrade_probe(start=(2015, 1), end=(2026, 9), cmds=("740311", "7403")):
    print("\n=== UN Comtrade 公開預覽：美國（842）進口，全球（0），月度 ===")
    periods = months_between(start, end)
    out = {}
    for cmd in cmds:
        rows, errs, cached_n = {}, [], 0
        for p in periods:
            data, hit = comtrade_get(cmd, p)
            cached_n += hit
            if "_http" in data:
                errs.append((p, data["_http"]))
                continue
            recs = data.get("data") or []
            if not recs:
                errs.append((p, "empty"))
                continue
            # 同一 (cmd, period) 可能多筆（不同 customs/mot），取 partner=0 的合計列
            agg = [x for x in recs if x.get("customsCode") == "C00" and x.get("motCode") == 0]
            rec = (agg or recs)[0]
            # 有效重量（kg）：netWgt > 0 用 netWgt；否則若 altQty 單位為 kg（8）則用 altQty
            kg = rec.get("netWgt") or None
            if not kg and rec.get("altQtyUnitCode") == 8 and rec.get("altQty"):
                kg = rec.get("altQty")
            rows[p] = {
                "netWgt": kg, "raw_netWgt": rec.get("netWgt"), "qty": rec.get("qty"),
                "altQty": rec.get("altQty"), "altQtyUnitCode": rec.get("altQtyUnitCode"),
                "qtyUnitCode_raw": rec.get("qtyUnitCode"),
                "qtyUnitCode": rec.get("qtyUnitCode"), "cif": rec.get("cifvalue"),
                "fob": rec.get("fobvalue"), "primary": rec.get("primaryValue"),
                "isReported": rec.get("isReported"), "isAggregate": rec.get("isAggregate"),
                "n_records": len(recs), "customs": rec.get("customsCode"),
            }
        out[cmd] = rows
        ok = sorted(rows)
        print(f"[cmd {cmd}] 請求 {len(periods)}；成功 {len(ok)}；快取命中 {cached_n}；"
              f"錯誤/空 {len(errs)}：{errs[:6]}")
        if ok:
            print(f"    期間 {ok[0]} ～ {ok[-1]}；qtyUnitCode {sorted({rows[p]['qtyUnitCode'] for p in ok})}；"
                  f"isReported {sorted({rows[p]['isReported'] for p in ok}, key=str)}；"
                  f"isAggregate {sorted({rows[p]['isAggregate'] for p in ok}, key=str)}；"
                  f"netWgt 為 0 或空 {sum(1 for p in ok if not rows[p]['netWgt'])} 月")
            for p in ok[-3:]:
                r = rows[p]
                wgt = r['netWgt'] or 0
                print(f"    {p}: 有效kg={wgt:,.0f}；cif={r['cif']:,.0f}；fob={r['fob']:,.0f}；"
                      f"n_records={r['n_records']}")
    return out


def comtrade_vs_census(ct):
    """Comtrade 月度 netWgt（kg）與 Census 金額、隱含單價的交叉核對。"""
    print("\n=== Comtrade vs Census 交叉核對 ===")
    def load_census(name):
        p = RAW / f"census_full_{name}.txt"
        if not p.exists():
            return {}
        head, rows = census_rows(p.read_text(encoding="utf-8"))
        idx = {h: i for i, h in enumerate(head)}
        return {r[idx["time"]].replace("-", ""): int(r[idx["GEN_VAL_MO"]])
                for r in rows if r[idx["CTY_CODE"]] == "-"}
    cen6 = load_census("HS6_740311")
    cen4 = load_census("HS4_7403")
    if not cen6:
        print("  找不到 Census 快取（full_HS6_740311.txt）")
        return
    if "740311" in ct:
        rows = ct["740311"]
        common = [p for p in rows if p in cen6]
        ratio_fob = [rows[p]["fob"] / cen6[p] for p in common if cen6[p] and rows[p]["fob"]]
        ratio_cif = [rows[p]["cif"] / cen6[p] for p in common if cen6[p] and rows[p]["cif"]]
        print(f"  740311：Comtrade 與 Census 共同月數 {len(common)}；"
              f"fob/Census 比值 範圍 {min(ratio_fob):.4f}～{max(ratio_fob):.4f}；"
              f"cif/Census 範圍 {min(ratio_cif):.4f}～{max(ratio_cif):.4f}")
        # 與 Census HS10 7403110000 的 KG（GEN_QY1_MO）逐月比對
        cen_kg = {}
        pk = RAW / "census_full_HS10_7403110000.txt"
        if pk.exists():
            hh, rr = census_rows(pk.read_text(encoding="utf-8"))
            ii = {h: i for i, h in enumerate(hh)}
            cen_kg = {r[ii["time"]].replace("-", ""): int(r[ii["GEN_QY1_MO"]])
                      for r in rr if r[ii["CTY_CODE"]] == "-"}
        kg_common = [p for p in rows if p in cen_kg and rows[p]["netWgt"]]
        same = [p for p in kg_common if abs(rows[p]["netWgt"] - cen_kg[p]) < 1]
        close = [p for p in kg_common if abs(rows[p]["netWgt"] - cen_kg[p]) / max(cen_kg[p], 1) < 0.01]
        print(f"  740311 重量：Comtrade 有效 kg 與 Census 7403110000 kg 比對，共同 {len(kg_common)} 月；"
              f"完全相同 {len(same)}；相差 <1% {len(close)}")
        diff = [(p, rows[p]["netWgt"], cen_kg[p]) for p in kg_common if p not in close][:5]
        if diff:
            print("    相差 ≥1% 的前 5 筆 (月, Comtrade kg, Census kg)：", diff)
        no_kg = [p for p in rows if not rows[p]["netWgt"]]
        print(f"  740311 Comtrade 無有效 kg 的月數：{len(no_kg)}（{no_kg[:3]}…{no_kg[-3:]}）")
        wgt_p = [(p, rows[p]["netWgt"]) for p in common]
        last = [p for p in common][-3:]
        print("  最後 3 個共同月：", [(p, f"{rows[p]['netWgt']:,.0f} kg",
                                      f"Census {cen6[p]:,}") for p in last])
        # 隱含單價（以 Census 金額 / Comtrade 重量）
        prices = [(p, cen6[p] / (rows[p]["netWgt"] / 1000)) for p in common if rows[p]["netWgt"] and cen6[p]]
        yrs = {}
        for p, v in prices:
            yrs.setdefault(p[:4], []).append(v)
        print("  年度隱含單價中位數 USD/t（Census 金額 ÷ Comtrade 公噸）：")
        for y in sorted(yrs):
            vs = sorted(yrs[y])
            print(f"    {y}: 中位 {vs[len(vs)//2]:,.0f}；最小 {vs[0]:,.0f}；最大 {vs[-1]:,.0f}；月數 {len(vs)}")
    if "7403" in ct and cen4:
        rows = ct["7403"]
        common = [p for p in rows if p in cen4]
        rr = [rows[p]["fob"] / cen4[p] for p in common if cen4[p] and rows[p]["fob"]]
        if rr:
            print(f"  7403：fob/Census 比值 範圍 {min(rr):.4f}～{max(rr):.4f}（共 {len(common)} 月）")


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("comtrade", "all"):
        ct = comtrade_probe()
        comtrade_vs_census(ct)
    if which in ("census", "all"):
        key = load_census_key()
        res = census_probe(key)
        census_summary(res, load_series_amounts())
    if which in ("census_full", "all"):
        key = load_census_key()
        series, codes = census_full_history(key)
        cross_check(series, codes, load_series_amounts())


if __name__ == "__main__":
    main()
