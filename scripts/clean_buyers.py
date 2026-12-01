"""2일차: buyers 시트 정제 — workbench/day2/rules/정제규칙.md 1~7칸을 코드로 옮긴 것.

실행: uv run python scripts/clean_buyers.py
입력(읽기만): data/checkpoints/d2_start.xlsx (buyers, fx_at_ref), data/checkpoints/fx_krw_daily.csv
출력: workbench/day2/outputs/d2_buyers_clean.csv, workbench/day2/outputs/dq_report.md
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC_XLSX = ROOT / "data/checkpoints/d2_start.xlsx"
SRC_FX = ROOT / "data/checkpoints/fx_krw_daily.csv"
OUT_DIR = ROOT / "workbench/day2/outputs"
OUT_CSV = OUT_DIR / "d2_buyers_clean.csv"
OUT_MD = OUT_DIR / "dq_report.md"

REF_DATE = pd.Timestamp("2026-08-31")

# 1. 통화 — map_ccy 시트가 비어 있어 규칙 문서의 매핑을 그대로 씀
CCY_MAP = {
    "USD": "USD", "US$": "USD", "usd": "USD",
    "EUR": "EUR", "euro": "EUR",
    "JPY": "JPY", "yen": "JPY",
    "CNY": "CNY", "RMB": "CNY",
}
# fx_at_ref 의 ccy 표기 / fx_krw_daily.csv 의 열 이름, 환율 1단위당 통화 수
FX_KEY = {"USD": "USD", "EUR": "EUR", "CNY": "CNY", "JPY": "JPY100"}
FX_COL = {"USD": "usd_krw", "EUR": "eur_krw", "CNY": "cny_krw", "JPY": "jpy100_krw"}
FX_UNIT = {"USD": 1, "EUR": 1, "CNY": 1, "JPY": 100}

AMT_COLS = ["ar_balance", "ar_current", "ar_1_30"]
BUCKETS = ["ar_current", "ar_1_30", "ar_31_60", "ar_61_90", "ar_91p"]
FIN_KEY = ["current_assets", "current_liabilities", "total_liabilities", "equity", "revenue"]
RATIOS = ["current_ratio", "debt_to_equity", "dso_buyer", "op_margin"]

OUT_COLS = [
    "buyer_id", "payment_method", "ccy_clean", "amt_num", "ar_balance_usd",
    "pct_current", "pct_ar_31p", "pct_91plus", "max_dpd", "avg_days_late",
    "late_ratio", "dpd_trend", "dispute_ratio",
    "current_ratio", "debt_to_equity", "dso_buyer", "op_margin",
    "fin_missing", "neg_equity", "country_risk", "crc_unclassified", "unit_flag",
    "fx_chg_30d", "fx_chg_30d_lag30", "late_30d",
]


# ---------- 2. 숫자 변환 ----------
def to_number(v, ccy: str) -> float:
    """공백·콤마·통화문자 제거, 끝의 k는 ×1,000. 바꿀 수 없으면 멈춘다."""
    if isinstance(v, (int, float, np.integer, np.floating)) and not pd.isna(v):
        return float(v)
    s = str(v).strip()
    letters = re.findall(r"[A-Za-z]{3}", s)
    for code in letters:  # 금액 안의 통화문자는 currency 와 대조
        if CCY_MAP.get(code, code) != ccy:
            raise ValueError(f"금액 통화문자 {code!r} ≠ currency {ccy!r}: {v!r}")
        s = s.replace(code, "")
    mult = 1.0
    s = s.replace(",", "").strip()
    if s.lower().endswith("k"):
        mult, s = 1000.0, s[:-1]
    try:
        return float(s) * mult
    except ValueError as e:
        raise ValueError(f"숫자로 바꿀 수 없음: {v!r}") from e


def safe_div(a: pd.Series, b: pd.Series) -> pd.Series:
    out = a / b
    return out.replace([np.inf, -np.inf], np.nan)


def profile(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for c in df.columns:
        s = df[c]
        types = s.dropna().map(lambda v: type(v).__name__).value_counts()
        rows.append({
            "열": c,
            "타입 구성": " / ".join(f"{k} {v}" for k, v in types.items()) or "-",
            "결측": int(s.isna().sum()),
            "고유값": int(s.nunique()),
        })
    return pd.DataFrame(rows)


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(r[c]) else str(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def main() -> None:
    raw = pd.read_excel(SRC_XLSX, sheet_name="buyers")
    fx_ref = pd.read_excel(SRC_XLSX, sheet_name="fx_at_ref")
    fx_day = pd.read_csv(SRC_FX, encoding="utf-8-sig", parse_dates=["date"])
    df = raw.copy()
    log: list[str] = []

    # ---------- 1. 통화 ----------
    unknown = set(df["currency"]) - set(CCY_MAP)
    if unknown:
        raise ValueError(f"매핑 없는 통화 표기: {unknown}")
    df["ccy_clean"] = df["currency"].map(CCY_MAP)
    log.append(f"1. 통화: 표기 {raw['currency'].nunique()}종 → {df['ccy_clean'].nunique()}종, "
               f"바뀐 행 {(raw['currency'] != df['ccy_clean']).sum()}건")

    # ---------- 2. 숫자 변환 ----------
    n_text = 0
    for c in AMT_COLS:
        n_text += int(raw[c].map(lambda v: isinstance(v, str)).sum())
        df[c] = [to_number(v, k) for v, k in zip(raw[c], df["ccy_clean"])]
    log.append(f"2. 숫자 변환: 문자 금액 {n_text}건 → 숫자 (ar_balance·ar_current·ar_1_30)")
    df["amt_num"] = df["ar_balance"]

    # ---------- 7. 환율 (단위 의심 판정에 먼저 필요) ----------
    ref = fx_ref[pd.to_datetime(fx_ref["ref_date"]) == REF_DATE].set_index("ccy")
    krw = {k: ref.loc[FX_KEY[k], "krw_close"] for k in FX_KEY}
    usd_per = {k: krw[k] / FX_UNIT[k] / krw["USD"] for k in krw}  # 1통화 = ? USD
    df["usd_rate"] = df["ccy_clean"].map(usd_per)

    # ---------- 4. 단위 의심 ----------
    bal_usd = df["amt_num"] * df["usd_rate"]
    df["unit_flag"] = (bal_usd > df["credit_limit_usd"] * 10).astype(int)
    df.loc[df["unit_flag"] == 1, "amt_num"] = df["amt_num"] / 1000
    df["ar_balance_usd"] = (df["amt_num"] * df["usd_rate"]).round(2)
    flagged = df.loc[df["unit_flag"] == 1, "buyer_id"].tolist()
    log.append(f"4. 단위 의심: unit_flag=1 {len(flagged)}건 {flagged} → ar_balance ÷1,000")

    # ---------- 매출채권 구성비 (분모 = 연령 구간 합) ----------
    bsum = df[BUCKETS].sum(axis=1)
    over31 = df[["ar_31_60", "ar_61_90", "ar_91p"]].sum(axis=1)
    df["pct_current"] = safe_div(df["ar_current"], bsum).fillna(0)
    df["pct_ar_31p"] = safe_div(over31, bsum).fillna(0)
    df["pct_91plus"] = safe_div(df["ar_91p"], bsum).fillna(0)
    gap = df.loc[(bsum - df["amt_num"]).abs() > 0.01, ["buyer_id", "amt_num"]].assign(bucket_sum=bsum)

    # ---------- 거래 행태 ----------
    df["avg_days_late"] = df["avg_days_late_12m"]
    df["late_ratio"] = safe_div(df["late_invoices_12m"], df["invoices_12m"])
    df["dispute_ratio"] = safe_div(df["dispute_cnt_12m"], df["invoices_12m"])
    df["dpd_trend"] = df["avg_dpd_last3m"] - df["avg_dpd_prev3m"]

    # ---------- 5. 자본잠식 ----------
    df["neg_equity"] = (df["equity"] <= 0).astype(int)  # 빈칸이면 False → 0
    log.append(f"5. 자본잠식: neg_equity=1 {df['neg_equity'].sum()}건 "
               f"{df.loc[df['neg_equity'] == 1, 'buyer_id'].tolist()}")

    # ---------- 3. 결측 ----------
    df["fin_missing"] = df[FIN_KEY].isna().any(axis=1).astype(int)
    df["current_ratio"] = safe_div(df["current_assets"], df["current_liabilities"])
    df["debt_to_equity"] = safe_div(df["total_liabilities"], df["equity"])
    df.loc[df["neg_equity"] == 1, "debt_to_equity"] = np.nan
    df["dso_buyer"] = safe_div(df["accounts_receivable"], df["revenue"]) * 365
    df["op_margin"] = safe_div(df["operating_income"], df["revenue"])
    imp_rows = []
    for c in RATIOS:
        med = df[c].median()  # 대체 전 150행 그 열의 중위수(NaN 제외)
        fill_mask = df[c].isna()
        if c == "debt_to_equity":
            fill_mask &= df["neg_equity"] == 0  # 자본잠식 빈칸은 그대로
        imp_rows.append({"열": c, "대체 전 결측": int(df[c].isna().sum()),
                         "채운 수": int(fill_mask.sum()), "중위수": round(med, 4)})
        df.loc[fill_mask, c] = med
    log.append(f"3. 결측: fin_missing=1 {df['fin_missing'].sum()}건, 비율 4열 중위수 대체")

    # ---------- 6. 국가위험 ----------
    crc = raw["oecd_crc"]
    uncls = crc.isna() | (crc.astype(str).str.strip() == "-")
    df["crc_unclassified"] = uncls.astype(int)
    df["country_risk"] = pd.to_numeric(crc.where(~uncls, 0)).astype(int)
    log.append(f"6. 국가위험: '-'/빈칸 {uncls.sum()}건 → country_risk=0, crc_unclassified=1")

    # ---------- 7. 환율 변화 ----------
    chg = {k: ref.loc[FX_KEY[k], "chg_30d"] for k in FX_KEY}
    df["fx_chg_30d"] = df["ccy_clean"].map(chg)
    s = fx_day.set_index("date").sort_index()

    def asof(d: pd.Timestamp) -> tuple[pd.Timestamp, pd.Series]:
        sub = s.loc[:d]  # 그날 값이 없으면 직전 영업일
        return sub.index[-1], sub.iloc[-1]

    d30, r30 = asof(REF_DATE - pd.Timedelta(days=30))
    d60, r60 = asof(REF_DATE - pd.Timedelta(days=60))
    lag = {k: r30[FX_COL[k]] / r60[FX_COL[k]] - 1 for k in FX_COL}
    df["fx_chg_30d_lag30"] = df["ccy_clean"].map(lag).round(4)
    log.append(f"7. 환율: 기준일 {REF_DATE.date()} 환산, lag30 = {d30.date()} ÷ {d60.date()} − 1")

    out = df[OUT_COLS].copy()
    assert len(out) == 150 and out["buyer_id"].is_unique
    assert list(out.columns)[0] == "buyer_id" and list(out.columns)[-1] == "late_30d"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    # ---------- dq_report.md ----------
    before = profile(raw)
    after = profile(out)
    fx_tbl = pd.DataFrame({
        "통화": list(FX_KEY),
        "1통화당 USD": [round(usd_per[k], 6) for k in FX_KEY],
        "fx_chg_30d": [chg[k] for k in FX_KEY],
        "fx_chg_30d_lag30": [round(lag[k], 4) for k in FX_KEY],
        "행 수": [int((out["ccy_clean"] == k).sum()) for k in FX_KEY],
    })
    left_na = after[after["결측"] > 0][["열", "결측"]]
    flag_tbl = pd.DataFrame([{"플래그": c, "1인 행": int(out[c].sum())}
                             for c in ["fin_missing", "neg_equity", "crc_unclassified", "unit_flag"]])
    md = [
        "# buyers 정제 전·후 비교 (dq_report)",
        "",
        f"- 입력: `data/checkpoints/d2_start.xlsx` › buyers ({raw.shape[0]}행 × {raw.shape[1]}열), 읽기만 함",
        f"- 출력: `workbench/day2/outputs/d2_buyers_clean.csv` ({out.shape[0]}행 × {out.shape[1]}열)",
        "- 규칙: `workbench/day2/rules/정제규칙.md` 1~7칸 · 코드: `scripts/clean_buyers.py`",
        "",
        "## 1. 규칙별 처리 결과",
        "",
        *[f"- {x}" for x in log],
        "",
        "## 2. 플래그",
        "",
        md_table(flag_tbl),
        "",
        "## 3. 결측 대체 (비율 4열)",
        "",
        md_table(pd.DataFrame(imp_rows)),
        "",
        "## 4. 환율",
        "",
        md_table(fx_tbl),
        "",
        "## 5. 정제 후 남은 결측",
        "",
        md_table(left_na) if len(left_na) else "없음",
        "",
        "## 6. 잔액과 연령 구간 합 불일치 (정제 후)",
        "",
        md_table(gap.round(2)) if len(gap) else "없음",
        "",
        "## 7. 정제 전 프로파일 (buyers 원본)",
        "",
        md_table(before),
        "",
        "## 8. 정제 후 프로파일 (d2_buyers_clean.csv)",
        "",
        md_table(after),
        "",
        "## 9. 규칙 문서에 없어 코드에서 정한 정의 (확인 필요)",
        "",
        "| 열 | 정의 |",
        "|---|---|",
        "| amt_num | 정제·단위 보정 후 ar_balance(청구 통화) |",
        "| pct_current · pct_ar_31p · pct_91plus | 각각 ar_current, ar_31_60+ar_61_90+ar_91p, ar_91p를 연령 구간 5개 합으로 나눔. 잔액 0이면 0 |",
        "| avg_days_late | avg_days_late_12m 그대로 |",
        "| late_ratio · dispute_ratio | late_invoices_12m · dispute_cnt_12m ÷ invoices_12m. 건수 0이면 빈칸 |",
        "| dpd_trend | avg_dpd_last3m − avg_dpd_prev3m(양수 = 악화). 둘 중 하나라도 빈칸이면 빈칸 |",
        "",
    ]
    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(log))
    print(f"저장: {OUT_CSV.relative_to(ROOT)} {out.shape}, {OUT_MD.relative_to(ROOT)}")
    print("남은 결측:", dict(zip(left_na["열"], left_na["결측"])))


if __name__ == "__main__":
    main()
