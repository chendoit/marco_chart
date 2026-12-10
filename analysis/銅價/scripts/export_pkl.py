"""把銅價研究的長格式 CSV 匯出成 data/<series>.pkl，供 flask_highcharts 的「銅價」route 使用。

來源：analysis/銅價/research/r*/series_r*.csv（欄位：date, series, value, unit）
名稱：各 r*/series_catalog.csv 的 name_zh
輸出格式與既有 data/*.pkl 相同：{"title": str, "data": [[date_str, value], ...]}

用法（專案根目錄，務必設 PYTHONUTF8=1）：
    venv\\Scripts\\python.exe analysis\\銅價\\scripts\\export_pkl.py
"""
import csv
import glob
import os
import pickle

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
RESEARCH = os.path.join(ROOT, "analysis", "銅價", "research")
DATA_DIR = os.path.join(ROOT, "data")


def load_titles():
    titles = {}
    for path in glob.glob(os.path.join(RESEARCH, "*", "series_catalog.csv")):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                titles[row["series"]] = row.get("name_zh") or row["series"]
    return titles


def main():
    titles = load_titles()
    series = {}
    for path in glob.glob(os.path.join(RESEARCH, "*", "series_r*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row["series"] == "series":
                    continue
                series.setdefault(row["series"], []).append([row["date"], float(row["value"])])

    for name, rows in sorted(series.items()):
        rows.sort(key=lambda r: r[0])
        out = os.path.join(DATA_DIR, f"{name}.pkl")
        with open(out, "wb") as f:
            pickle.dump({"title": titles.get(name, name), "data": rows}, f)
        print(f"{name}: {len(rows)} rows -> {out}")
    print(f"done: {len(series)} series")


if __name__ == "__main__":
    main()
