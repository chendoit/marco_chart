"""Fetch Taiwan financial & FII monthly long series from CBC, Banking Bureau, and SFB.

Outputs:
    analysis/台灣資金結構與匯率背離/model/data/series_supplement_fin.csv
    Columns: date, series, value, unit
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin

import pandas as pd
import pypdf
import requests
from bs4 import BeautifulSoup

OUT_DIR = Path(__file__).resolve().parent / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_PATH = OUT_DIR / "series_supplement_fin.csv"

HEADERS = {"User-Agent": "Mozilla/5.0"}


def _to_float(val: object) -> Optional[float]:
    s = str(val).strip()
    if s in ("", "-", "...", "nan", "None"):
        return None
    s = s.replace(",", "")
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return None


def _ym_to_date(ym: str) -> Optional[str]:
    if "M" not in ym:
        return None
    y, m = ym.split("M", 1)
    return f"{int(y):04d}-{int(m):02d}-01"


# ---------------------------------------------------------------------------
# 1. CBC DataAPI (EF17M01, EF15M01, EGA7M01)
# ---------------------------------------------------------------------------
def fetch_cbc_dataapi() -> List[dict]:
    rows: List[dict] = []
    # Table column layouts verified against data.structure.Table1 x Table2 (原始值, 年增率)
    specs = [
        (
            "EF17M01",
            [
                (15, "cbc_fx_deposits_eom_twd_m", "新臺幣百萬元"),
                (27, "cbc_m1b_eom_twd_m", "新臺幣百萬元"),
                (29, "cbc_m2_eom_twd_m", "新臺幣百萬元"),
            ],
        ),
        (
            "EF15M01",
            [
                (15, "cbc_fx_deposits_avg_twd_m", "新臺幣百萬元"),
                (27, "cbc_m1b_avg_twd_m", "新臺幣百萬元"),
                (29, "cbc_m2_avg_twd_m", "新臺幣百萬元"),
            ],
        ),
        (
            "EGA7M01",
            [
                (19, "cbc_obu_nonfin_dep_usd_m", "百萬美元"),
            ],
        ),
    ]
    for fn, cols in specs:
        url = f"https://cpx.cbc.gov.tw/api/DataAPI/Get?FileName={fn}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        ds = r.json()["data"]["dataSets"]
        for rec in ds:
            dt = _ym_to_date(str(rec[0]))
            if not dt:
                continue
            for idx, series_name, unit in cols:
                v = _to_float(rec[idx])
                if v is not None:
                    rows.append({"date": dt, "series": series_name, "value": v, "unit": unit})
    return rows


# ---------------------------------------------------------------------------
# 2. CBC 證券劃撥存款 XLS (https://www.cbc.gov.tw/tw/np-974-1.html)
# ---------------------------------------------------------------------------
def fetch_cbc_sec_deposits() -> List[dict]:
    entry_url = "https://www.cbc.gov.tw/tw/np-974-1.html"
    r = requests.get(entry_url, headers=HEADERS, timeout=20)
    r.raise_for_status()
    m_redir = re.search(r"location\.href=['\"]([^'\"]+)['\"]", r.text)
    page_url = urljoin(entry_url, m_redir.group(1)) if m_redir else entry_url

    r2 = requests.get(page_url, headers=HEADERS, timeout=20)
    r2.raise_for_status()
    soup = BeautifulSoup(r2.text, "html.parser")
    xls_url = None
    for a in soup.find_all("a", href=True):
        if a.get_text(strip=True).upper() == "XLS" or "xls" in a.get_text(strip=True).lower():
            xls_url = urljoin(page_url, a["href"])
            break
    if not xls_url:
        raise RuntimeError(f"Could not find XLS link on {page_url}")

    r3 = requests.get(xls_url, headers=HEADERS, timeout=30)
    r3.raise_for_status()
    df = pd.read_excel(io.BytesIO(r3.content), sheet_name=0, header=None)

    rows: List[dict] = []
    for _, row in df.iterrows():
        ym = str(row.iloc[0]).strip()
        m_ym = re.match(r"^(\d{2,3})/(\d{1,2})$", ym)
        if not m_ym:
            continue
        ad_y = int(m_ym.group(1)) + 1911
        mo = int(m_ym.group(2))
        dt = f"{ad_y:04d}-{mo:02d}-01"
        v_eom = _to_float(row.iloc[1])
        v_avg = _to_float(row.iloc[3])
        if v_eom is not None:
            rows.append({"date": dt, "series": "cbc_sec_settlement_dep_eom_twd_100m", "value": v_eom, "unit": "新臺幣億元"})
        if v_avg is not None:
            rows.append({"date": dt, "series": "cbc_sec_settlement_dep_avg_twd_100m", "value": v_avg, "unit": "新臺幣億元"})
    return rows


# ---------------------------------------------------------------------------
# 3. Banking Bureau (survey.banking.gov.tw) Domestic Banks FX Deposits
# ---------------------------------------------------------------------------
def fetch_banking_fx_deposits() -> List[dict]:
    base = "https://survey.banking.gov.tw/statis/"
    r_ym = requests.get(base + "webMain.aspx?sys=1910&x=3798&type=100001", headers=HEADERS, timeout=20)
    r_ym.raise_for_status()
    latest_ym = r_ym.text.strip()
    if not re.match(r"^\d{4,5}$", latest_ym):
        latest_ym = "11508"

    r_i01 = requests.get(base + "webMain.aspx?sys=210&x=2098&kind=21&type=1&funid=i01&go=center", headers=HEADERS, timeout=20)
    r_i01.raise_for_status()
    flds = re.findall(r"name=fldchk[^>]*value='([^']+)'", r_i01.text)
    cods = re.findall(r"name=codchk0[^>]*value='([^']+)'", r_i01.text)

    fx_idx = next(i for i, f in enumerate(flds) if f.startswith("226217010:3/"))
    db_idx = next(i for i, c in enumerate(cods) if c == "320011000:20000")

    query_url = (
        f"{base}webMain.aspx?sys=220&kind=21&type=1&funid=i01&outmode=0"
        f"&ym=9501&ymt={latest_ym}&cycle=1&fldspc={fx_idx},3,&codspc0={db_idx},1,&compmode=00&outkind=0"
    )
    r_res = requests.get(query_url, headers=HEADERS, timeout=30)
    r_res.raise_for_status()
    soup = BeautifulSoup(r_res.text, "html.parser")

    rows: List[dict] = []
    for tr in soup.find_all("tr"):
        cells = [td.get_text(strip=True) for td in tr.find_all(["th", "td"])]
        if len(cells) < 4:
            continue
        m_dt = re.match(r"^(\d{2,3})年\s*(\d{1,2})月$", cells[0])
        if not m_dt:
            continue
        ad_y = int(m_dt.group(1)) + 1911
        mo = int(m_dt.group(2))
        dt = f"{ad_y:04d}-{mo:02d}-01"
        for col_idx, sname in [
            (1, "banking_db_fx_deposits_twd_m"),
            (2, "banking_db_fx_demand_dep_twd_m"),
            (3, "banking_db_fx_time_dep_twd_m"),
        ]:
            v = _to_float(cells[col_idx])
            if v is not None:
                rows.append({"date": dt, "series": sname, "value": v, "unit": "新臺幣百萬元"})
    return rows


# ---------------------------------------------------------------------------
# 4. SFB (www.sfb.gov.tw) FII Cumulative & Monthly Net Inflow
# ---------------------------------------------------------------------------
def _parse_odt(content: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        root = ET.fromstring(z.read("content.xml"))
    return "\n".join(
        "".join(el.itertext())
        for el in root.iter()
        if el.tag.endswith("}p") or el.tag.endswith("}table-row")
    )


def _parse_pdf(content: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(content))
    return "\n".join(p.extract_text() or "" for p in reader.pages)


def _parse_doc(content: bytes) -> str:
    """Extract readable CJK/ASCII text from legacy Word .doc (UTF-16LE runs)."""
    txt_u16 = content.decode("utf-16le", errors="ignore")
    runs = re.findall(r"[\u4e00-\u9fff0-9A-Za-z（()）.,、：:\-\s]{4,}", txt_u16)
    return "\n".join(runs)


def _prev_month(dt: str) -> str:
    y, m, _ = map(int, dt.split("-"))
    if m == 1:
        return f"{y - 1:04d}-12-01"
    return f"{y:04d}-{m - 1:02d}-01"


def _extract_fii_pair(txt: str, title: str) -> Optional[Tuple[str, float, Optional[float]]]:
    """Return (date, cum_inflow, prev_month_cum_inflow) in 億美元."""
    t = re.sub(r"[ \t\u3000\r\n]+", " ", txt)
    m_ym = re.search(r"截至\s*(\d{2,3})\s*年\s*(\d{1,2})\s*月(?:底|31日|30日|28日|29日)", t)
    if not m_ym:
        m_ym = re.search(r"(\d{2,3})\s*年\s*(\d{1,2})\s*月(?:份|底)", title + " " + t[:500])
    if not m_ym:
        return None
    ad_y = int(m_ym.group(1)) + 1911
    mo = int(m_ym.group(2))
    dt = f"{ad_y:04d}-{mo:02d}-01"

    # Focus on the cumulative net inflow section (table or section (三)/(四))
    sec = t.find("累計淨匯(出)入情形")
    if sec == -1:
        sec = t.find("（三）")
    if sec == -1:
        sec = t.find("資金匯出入")
    sub = t[sec:] if sec != -1 else t

    cum_val: Optional[float] = None
    prev_val: Optional[float] = None

    # 1. Table style (PDF / ODT / DOC): 合計 <curr> <prev> <diff>
    m_tbl = re.search(r"合計\s+([\d,]+(?:\.\d+)?)\s+([\d,]+(?:\.\d+)?)\s+(\(?[\d,]+(?:\.\d+)?\)?)", sub)
    if m_tbl:
        c = _to_float(m_tbl.group(1))
        p = _to_float(m_tbl.group(2))
        if c is not None and 1000 <= c <= 10000:
            cum_val = c
            if p is not None and 1000 <= p <= 10000:
                prev_val = p

    # 2. Prose style (HTML): 截至...止...累計淨匯入約 X 億美元，較...累計淨匯入 Y 億美元
    if cum_val is None:
        m_fii = re.search(
            r"截至\s*\d{2,3}\s*年\s*\d{1,2}\s*月(?:底|31日|30日|28日|29日)止[^。]{0,80}?(?:累計|累積)(?:淨匯入|匯入淨額)[^0-9]{0,12}([\d,]+(?:\.\d+)?)\s*億美元",
            sub,
        )
        if not m_fii:
            m_fii = re.search(
                r"(?:累計|累積)(?:淨匯入|匯入淨額)[^0-9]{0,12}([\d,]+(?:\.\d+)?)\s*億美元",
                sub,
            )
        if m_fii:
            c = _to_float(m_fii.group(1))
            if c is not None and 1000 <= c <= 10000:
                # Check if 陸資 is reported separately in the same paragraph
                m_china = re.search(
                    r"陸資截至\s*\d{2,3}\s*年\s*\d{1,2}\s*月(?:底|31日|30日|28日|29日)止[^。]{0,40}?(?:累計|累積)(?:淨匯入|匯入淨額)[^0-9]{0,12}([\d,]+(?:\.\d+)?)\s*億美元",
                    sub,
                )
                china_c = _to_float(m_china.group(1)) if m_china else 0.0
                if china_c is None or china_c >= 100:
                    china_c = 0.0
                cum_val = c + china_c

        m_prev = re.search(
            r"較\s*\d{2,3}\s*年\s*\d{1,2}\s*月(?:底|31日|30日|28日|29日)[^。]{0,40}?(?:累計|累積)(?:淨匯入|匯入淨額)[^0-9]{0,12}([\d,]+(?:\.\d+)?)\s*億美元",
            sub,
        )
        if m_prev:
            p = _to_float(m_prev.group(1))
            if p is not None and 1000 <= p <= 10000:
                m_china_p = re.search(
                    r"陸資[^。]{0,120}?較\s*\d{2,3}\s*年\s*\d{1,2}\s*月底[^0-9]{0,30}([\d,]+(?:\.\d+)?)\s*億美元",
                    sub,
                )
                china_p = _to_float(m_china_p.group(1)) if m_china_p else 0.0
                if china_p is None or china_p >= 100:
                    china_p = 0.0
                prev_val = p + china_p

    if cum_val is None or not (1000 <= cum_val <= 10000):
        return None
    return (dt, cum_val, prev_val)


def fetch_sfb_fii() -> List[dict]:
    s = requests.Session()
    s.get("https://www.sfb.gov.tw/ch/home.jsp?id=95&parentpath=0,2", headers=HEADERS, timeout=20)
    items: List[Tuple[str, str]] = []
    seen = set()
    for pg in range(1, 22):
        r = s.post(
            "https://www.sfb.gov.tw/ch/home.jsp",
            data={
                "id": "95",
                "contentid": "95",
                "parentpath": "0,2",
                "mcustomize": "news_list.jsp",
                "keyword": "外資",
                "page": str(pg),
            },
            headers=HEADERS,
            timeout=20,
        )
        soup = BeautifulSoup(r.text, "html.parser")
        found = 0
        for a in soup.find_all("a", href=True):
            href = a["href"]
            txt = a.get_text(strip=True)
            if ("news_view.jsp" in href or "uploaddowndoc" in href) and (
                "外資新聞稿" in txt or "外資及陸資投資國內證券" in txt or "外資投資國內證券" in txt
            ):
                if href not in seen:
                    seen.add(href)
                    items.append((txt, href))
                found += 1
        if found == 0:
            break

    def _worker(it: Tuple[str, str]) -> Optional[Tuple[str, float, Optional[float]]]:
        title, href = it
        if "uploaddowndoc" in href:
            url = urljoin("https://www.sfb.gov.tw", href)
            r = requests.get(url, headers=HEADERS, timeout=25)
            if ".pdf" in href.lower():
                txt = _parse_pdf(r.content)
            elif ".doc" in href.lower():
                txt = _parse_doc(r.content)
            else:
                return None
            return _extract_fii_pair(txt, title)

        url = urljoin("https://www.sfb.gov.tw/ch/", href.lstrip("/"))
        r = requests.get(url, headers=HEADERS, timeout=25)
        soup = BeautifulSoup(r.text, "html.parser")
        odt_href = next(
            (a["href"] for a in soup.find_all("a", href=True) if ".odt" in a["href"].lower() and "uploaddowndoc" in a["href"]),
            None,
        )
        if odt_href:
            r2 = requests.get(urljoin("https://www.sfb.gov.tw", odt_href), headers=HEADERS, timeout=25)
            return _extract_fii_pair(_parse_odt(r2.content), title)
        return _extract_fii_pair(soup.get_text("\n", strip=True), title)

    cum_map: Dict[str, float] = {}
    prev_map: Dict[str, float] = {}
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(_worker, it) for it in items]
        for fut in as_completed(futs):
            res = fut.result()
            if res is None:
                continue
            dt, cum_v, prev_v = res
            cum_map[dt] = cum_v
            if prev_v is not None:
                prev_map[_prev_month(dt)] = prev_v

    # Backfill any missing months using next month's official prior-month figure
    for dt, val in prev_map.items():
        if dt not in cum_map:
            cum_map[dt] = val

    dates = sorted(cum_map.keys())
    rows: List[dict] = []
    for i, dt in enumerate(dates):
        cum_v = cum_map[dt]
        rows.append({
            "date": dt,
            "series": "sfb_fii_cum_net_inflow_usd_100m",
            "value": round(cum_v, 2),
            "unit": "億美元",
        })
        if i > 0:
            prev_dt = dates[i - 1]
            # Only compute monthly change if consecutive month
            y1, m1, _ = map(int, prev_dt.split("-"))
            y2, m2, _ = map(int, dt.split("-"))
            if (y2 - y1) * 12 + (m2 - m1) == 1:
                diff = round(cum_v - cum_map[prev_dt], 2)
                rows.append({
                    "date": dt,
                    "series": "sfb_fii_net_inflow_usd_100m",
                    "value": diff,
                    "unit": "億美元",
                })
    return rows


def main() -> None:
    all_rows: List[dict] = []
    print("Fetching CBC DataAPI...")
    all_rows.extend(fetch_cbc_dataapi())
    print("Fetching CBC Securities Settlement Deposits...")
    all_rows.extend(fetch_cbc_sec_deposits())
    print("Fetching Banking Bureau FX Deposits...")
    all_rows.extend(fetch_banking_fx_deposits())
    print("Fetching SFB FII Net Inflow/Outflow...")
    all_rows.extend(fetch_sfb_fii())

    df = pd.DataFrame(all_rows)
    df = df.drop_duplicates(subset=["date", "series"], keep="last")
    df = df.sort_values(["series", "date"]).reset_index(drop=True)
    df.to_csv(OUT_PATH, index=False, encoding="utf-8-sig")

    print(f"\nSaved {len(df)} total rows to {OUT_PATH}\n")
    summary = df.groupby("series").agg(
        count=("value", "count"),
        start=("date", "min"),
        end=("date", "max"),
        latest=("value", "last"),
        unit=("unit", "first"),
    )
    print(summary.to_string())


if __name__ == "__main__":
    main()
