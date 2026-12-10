"""銅價：庫存、持倉、跨資產與中國需求。
資料：analysis/銅價/scripts/export_pkl.py 匯出的 data/<series>.pkl（來源見 analysis/銅價/指標清單.md）。
注意單位：LME 庫存為公噸、COMEX 庫存為短噸、SHFE 倉單為噸，跨市場比較時請留意。
"""
from app.utils import ChartModule

_module = ChartModule(
    filename='銅價',
    charts=[
        {
            "title": "全球銅庫存：LME / COMEX / SHFE 倉單",
            "ids": ["lme_cu_stock_d", "comex_cu_stock_tot_d", "shfe_cu_warrant_99qh_w"],
            "axis": [0, 1, 2],
            "summary": "堰塞湖論點的核心：COMEX 庫存是否持續堆高，LME 是否因此被抽乾。"
                       "COMEX 為 CME 公布的總庫存（短噸），SHFE 為 99 期貨週倉單序列。",
        },
        {
            "title": "COMEX 銅價 vs CFTC 非商業淨持倉（合約數）",
            "ids": ["comex_cu_front_d", "cftc_cu_leg_noncomm_net_w"],
            "axis": [0, 1],
            "summary": "投機資金方向與價格的對照。淨持倉由正轉弱、價格同步回落，代表宏觀基金減碼。",
        },
        {
            "title": "CFTC 非商業多頭 vs 空頭（合約數）",
            "ids": ["cftc_cu_leg_noncomm_long_w", "cftc_cu_leg_noncomm_short_w"],
            "axis": [0, 0],
            "summary": "非商業多空分開看：多頭減倉與空頭增倉是觀察重點。",
        },
        {
            "title": "LME 銅 vs 費城半導體 vs 金銀比（倒軸）",
            "ids": ["lme_cu_cash_d", "sox_d", "gold_silver_ratio_d"],
            "axis": [0, 1, 2],
            "reverse_ids": ["gold_silver_ratio_d"],
            "summary": "AI 資本支出週期的跨資產共振：銅與 SOX 同步轉弱即為共振；金銀比倒軸，"
                       "數值往下代表白銀相對黃金走強、工業需求訊號偏多。",
        },
        {
            "title": "COMEX–LME 價差與 COMEX 近遠月價差",
            "ids": ["comex_lme_spread_d", "comex_cu_term_spread_d"],
            "axis": [0, 1],
            "summary": "價差收斂或轉負代表美國堰塞湖壓力相對海外減弱；近遠月價差由 Backwardation 轉 Contango 是囤貨邏輯瓦解的訊號。",
        },
        {
            "title": "COMEX 銅價 vs 美國 10 年期公債殖利率",
            "ids": ["comex_cu_front_d", "us_10y_yield_d"],
            "axis": [0, 1],
            "summary": "高利率壓抑風險資產與 AI 敘事，觀察殖利率是否維持在 5% 以上。",
        },
        {
            "title": "美國精煉銅進口量（公噸）",
            "ids": ["us_cu_imports_qty_m", "us_cu_cathode_imports_qty_m"],
            "axis": [0, 0],
            "summary": "美國進口是否在 2024 年後大量集中、以及是否開始回落。陰極銅為其中的子集。",
        },
        {
            "title": "中國製造業 PMI vs 房地產開發投資累計同比",
            "ids": ["cn_pmi_mfg_m", "cn_re_invest_ytd_yoy_m"],
            "axis": [0, 1],
            "summary": "中國傳統銅需求的兩個觀察點：PMI 與地產投資。地產投資仍為負值，是拖累需求的主因之一。",
        },
    ],
)

CHART_IDS = _module.CHART_IDS
SUMMARY_LIST = _module.SUMMARY_LIST
generate_chart_data = _module.generate_chart_data
get_chart_config = _module.get_chart_config
