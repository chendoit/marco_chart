import re
import time
from pathlib import Path
import requests
from bs4 import BeautifulSoup
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
RAW_DIR.mkdir(exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}


def cached_get(url, cache_name, refresh=False, binary=False, timeout=60):
    path = RAW_DIR / cache_name
    if path.exists() and not refresh:
        return path.read_bytes() if binary else path.read_text(encoding="utf-8", errors="replace")
    time.sleep(0.5)
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    if binary:
        path.write_bytes(r.content)
        return r.content
    r.encoding = r.apparent_encoding or "utf-8"
    path.write_text(r.text, encoding="utf-8")
    return r.text


def roc_to_iso(y, m, d):
    return f"{int(y) + 1911:04d}-{int(m):02d}-{int(d):02d}"


def fetch_bot_loans(refresh=False):
    url = (
        "https://www.fsc.gov.tw/ch/home.jsp?id=134&parentpath=0,4"
        "&mcustomize=multimessage_view.jsp&dataserno=201202130001"
        "&aplistdn=ou=disclosure,ou=multisite,ou=chinese,ou=ap_root,o=fsc,c=tw"
        "&toolsflag=Y&dtable=Disclosure"
    )
    html = cached_get(url, "fsc_disclosure_list.html", refresh=refresh)
    soup = BeautifulSoup(html, "html.parser")

    month_files = {}
    for a in soup.select("a"):
        href = a.get("href", "")
        if "userfiles/file/" in href and ".xls" in href.lower():
            m = re.search(r"(\d{3})_(\d{2})", href)
            if m:
                roc_y, mm = int(m.group(1)), int(m.group(2))
                dt = f"{roc_y + 1911:04d}-{mm:02d}-01"
                month_files[dt] = href

    balances = {}
    for dt in sorted(month_files):
        furl = month_files[dt]
        ext = ".xlsx" if ".xlsx" in furl.lower() else ".xls"
        cname = f"fsc_npl_{dt}{ext}"
        cached_get(furl, cname, refresh=refresh, binary=True)
        fpath = RAW_DIR / cname
        try:
            df = pd.read_excel(fpath, sheet_name=0, header=None)
        except Exception as e:
            print(f"[WARN] Failed reading {cname}: {e}")
            continue

        # Find header row with 銀行別 and 放款總額
        loan_col = None
        bank_col = None
        for idx, row in df.iterrows():
            vals = [str(v).replace("\n", "").strip() for v in row.values]
            for c_idx, v in enumerate(vals):
                if "銀行別" in v:
                    bank_col = c_idx
                if "放款總額" in v and "逾期" not in v:
                    loan_col = c_idx
            if bank_col is not None and loan_col is not None:
                break

        if bank_col is None or loan_col is None:
            print(f"[WARN] Columns not found in {cname}")
            continue

        for _, row in df.iterrows():
            bname = str(row.iloc[bank_col]).replace(" ", "").strip()
            if bname == "臺灣銀行":
                val = pd.to_numeric(row.iloc[loan_col], errors="coerce")
                if pd.notna(val):
                    balances[dt] = float(val)
                break

    rows = []
    sorted_dts = sorted(balances)
    for i, dt in enumerate(sorted_dts):
        bal = balances[dt]
        rows.append((dt, "tw_bot_loans_balance_mn_twd", f"{bal:.0f}" if bal.is_integer() else f"{bal}", "百萬元"))
        if i > 0:
            prev_dt = sorted_dts[i - 1]
            y1, m1, _ = map(int, prev_dt.split("-"))
            y2, m2, _ = map(int, dt.split("-"))
            if (y2 - y1) * 12 + (m2 - m1) == 1:
                diff = bal - balances[prev_dt]
                rows.append((dt, "tw_bot_loans_mom_change_mn_twd", f"{diff:.0f}" if diff.is_integer() else f"{diff}", "百萬元"))
    return rows


def scan_cbc_list(lp_id, title_keywords, cache_prefix, min_year=2015, refresh=False):
    items = []
    seen_urls = set()
    page = 1
    while True:
        url = f"https://www.cbc.gov.tw/tw/lp-{lp_id}-1-{page}-20.html"
        html = cached_get(url, f"{cache_prefix}_list_p{page}.html", refresh=refresh)
        soup = BeautifulSoup(html, "html.parser")
        links = soup.select("a")
        page_years = []
        found_on_page = 0
        for a in links:
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if f"/tw/cp-{lp_id}-" not in href:
                continue
            found_on_page += 1
            ym = re.search(r"(\d{2,3})年", title)
            if ym:
                page_years.append(int(ym.group(1)) + 1911)
            if all(k in title.replace(" ", "") for k in title_keywords):
                full_url = "https://www.cbc.gov.tw" + href if href.startswith("/") else href
                if full_url not in seen_urls:
                    seen_urls.add(full_url)
                    items.append((title, full_url))
        if found_on_page == 0:
            break
        if page_years and max(page_years) < min_year:
            break
        if page >= 250:
            break
        page += 1
    return items


def fetch_gov10y_auctions(refresh=False):
    items = scan_cbc_list("302", ["10年期", "開標結果"], "cbc_gov10y", min_year=2015, refresh=refresh)
    rows = []
    for title, url in items:
        cid = re.search(r"cp-302-(\d+)", url).group(1)
        html = cached_get(url, f"cbc_gov10y_{cid}.html", refresh=refresh)
        soup = BeautifulSoup(html, "html.parser")
        cp = soup.select_one(".cp")
        if not cp:
            continue
        txt = cp.get_text("\n", strip=True)

        m_dt = re.search(r"於\s*(\d{2,3})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*標售", txt)
        if not m_dt:
            continue
        dt = roc_to_iso(m_dt.group(1), m_dt.group(2), m_dt.group(3))
        if dt < "2015-01-01":
            continue

        m_amt = re.search(r"實際發行額[：:]\s*新臺幣\s*([\d,\.]+)\s*億元", txt)
        m_cpn = re.search(r"票面利率[：:].*?年息百分之\s*([\d\.]+)", txt, re.S)
        m_bc = re.search(r"投標倍數[：:]\s*([\d\.]+)", txt)
        m_high = re.search(r"最高得標利率[：:]\s*年息百分之\s*([\d\.]+)", txt)
        m_wavg = re.search(r"得標加權平均利率[：:]\s*年息百分之\s*([\d\.]+)", txt)

        if m_high:
            rows.append((dt, "tw_gov10y_auction_high_yield_pct", m_high.group(1), "%"))
        if m_wavg:
            rows.append((dt, "tw_gov10y_auction_wavg_yield_pct", m_wavg.group(1), "%"))
        if m_cpn:
            rows.append((dt, "tw_gov10y_auction_coupon_pct", m_cpn.group(1), "%"))
        if m_bc:
            rows.append((dt, "tw_gov10y_auction_bid_cover", m_bc.group(1), "倍"))
        if m_amt:
            rows.append((dt, "tw_gov10y_auction_amount_bn", m_amt.group(1).replace(",", ""), "億元"))
    return rows


def fetch_ncd1y_auctions(refresh=False):
    items = scan_cbc_list("1163", ["364天期", "開標結果"], "cbc_ncd1y", min_year=2015, refresh=refresh)
    rows = []
    for title, url in items:
        cid = re.search(r"cp-1163-(\d+)", url).group(1)
        html = cached_get(url, f"cbc_ncd1y_{cid}.html", refresh=refresh)
        soup = BeautifulSoup(html, "html.parser")
        cp = soup.select_one(".cp")
        if not cp:
            continue
        txt = cp.get_text("\n", strip=True)

        m_dt = re.search(r"於(?:民國)?\s*(\d{2,3})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*開標", txt)
        if not m_dt:
            continue
        dt = roc_to_iso(m_dt.group(1), m_dt.group(2), m_dt.group(3))
        if dt < "2015-01-01":
            continue

        # Parse table inside .cp
        for tr in cp.select("tr"):
            cells = [td.get_text(strip=True).replace(",", "").replace("%", "").strip() for td in tr.select("td, th")]
            if cells and "364" in cells[0]:
                # Typical columns: 期別, 發行總額, 投標總額, 得標總額, 投標倍數, 得標比率, 得標加權平均利率
                if len(cells) >= 7:
                    amt = cells[1]
                    bc = cells[4]
                    wavg = cells[6]
                    if re.match(r"^\d+(\.\d+)?$", amt):
                        rows.append((dt, "tw_ncd1y_auction_amount_bn", amt, "億元"))
                    if re.match(r"^\d+(\.\d+)?$", bc):
                        rows.append((dt, "tw_ncd1y_auction_bid_cover", bc, "倍"))
                    if re.match(r"^\d+(\.\d+)?$", wavg):
                        rows.append((dt, "tw_ncd1y_auction_wavg_pct", wavg, "%"))
                break
    return rows


if __name__ == "__main__":
    print("Testing fetch_bot_loans...")
    b_rows = fetch_bot_loans()
    print("BOT rows:", len(b_rows), b_rows[:2], b_rows[-2:])

    print("Testing fetch_gov10y_auctions...")
    g_rows = fetch_gov10y_auctions()
    print("Gov10Y rows:", len(g_rows), g_rows[:2], g_rows[-2:])

    print("Testing fetch_ncd1y_auctions...")
    n_rows = fetch_ncd1y_auctions()
    print("NCD1Y rows:", len(n_rows), n_rows[:2], n_rows[-2:])
