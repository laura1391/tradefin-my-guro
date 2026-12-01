"""1일차: d1_buyers_raw.xlsx 품질 진단(읽기 전용, 수정·정제 없음).

실행: uv run python scripts/d1_quality_check.py
출력: 표준 출력에 진단 수치를 찍는다. 보고서(workbench/day1/outputs/d1_quality_report.md)의 숫자 근거.
"""
import re
from collections import Counter

import pandas as pd

SRC = "data/day1/d1_buyers_raw.xlsx"
df = pd.read_excel(SRC, sheet_name="buyers", dtype=object)  # 원본 그대로 읽기
df.insert(0, "xlrow", df.index + 2)  # 엑셀 행 번호(1행 = 머리글)
cols = [c for c in df.columns if c != "xlrow"]

print("행 · 열:", df.shape[0], len(cols))

# 1) 열별 파이썬 자료형 · 결측(빈칸)
print("\n## 열별 자료형 · 빈칸")
for c in cols:
    types = Counter(type(v).__name__ for v in df[c] if not pd.isna(v))
    print(c, "| 빈칸", int(df[c].isna().sum()), "| 고유", df[c].nunique(), "|", dict(types))

# 2) 앞뒤 공백
print("\n## 앞뒤 공백이 있는 글자 값")
for c in cols:
    s = df[c].dropna()
    s = s[s.map(lambda v: isinstance(v, str) and v != v.strip())]
    if len(s):
        print(c, len(s), [repr(v) for v in s.unique()[:5]])

# 3) 중복
print("\n## 중복")
full = df[df.duplicated(subset=cols, keep=False)]
print("완전 중복(모든 열 동일):", full[["xlrow", "buyer_id"]].values.tolist())
dup_id = df[df.buyer_id.duplicated(keep=False)]
print("buyer_id 중복:", dup_id[["xlrow", "buyer_id", "buyer_name"]].values.tolist())
for bid, g in dup_id.groupby("buyer_id"):
    diff = [c for c in cols if g[c].astype(str).nunique() > 1]
    print(" ", bid, "다른 열:", diff)
norm = df.buyer_name.str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
print("이름 정규화 후 중복:", df[norm.duplicated(keep=False)][["xlrow", "buyer_id", "buyer_name"]].values.tolist())

# 4) 숫자 열에 들어간 글자
print("\n## 숫자 열의 글자 값")
num_cols = ["ar_balance", "max_dpd_days", "overdue_amount", "pay_score", "oecd_crc",
            "revenue_usd_fy2025", "current_ratio_fy2025", "debt_to_equity_fy2025",
            "dso_fy2025", "op_margin_fy2025"]
for c in num_cols:
    s = df[df[c].map(lambda v: isinstance(v, str))]
    if len(s):
        print(c, len(s), s[["xlrow", "buyer_id", c]].values.tolist())

# 5) 날짜 형식
print("\n## since_date 형식")
PATTERNS = [
    ("YYYY-MM-DD", r"^\d{4}-\d{2}-\d{2}$"),
    ("YYYY.M.D", r"^\d{4}\.\d{1,2}\.\d{1,2}$"),
    ("DD/MM/YYYY 또는 MM/DD/YYYY", r"^\d{2}/\d{2}/\d{4}$"),
    ("Mon D YYYY", r"^[A-Z][a-z]{2} \d{1,2} \d{4}$"),
]
def fmt(v):
    for name, p in PATTERNS:
        if re.match(p, str(v)):
            return name
    return "기타:" + str(v)
f = df.since_date.map(fmt)
print(f.value_counts().to_dict())
for name in f.unique():
    print(" ", name, df.since_date[f == name].head(3).tolist())
sl = df.since_date[f.str.startswith("DD/MM")]
parts = sl.str.split("/", expand=True).astype(int)
print("슬래시형: 앞자리>12", int((parts[0] > 12).sum()), "| 뒷자리>12", int((parts[1] > 12).sum()),
      "| 둘 다 ≤12(일·월 모호)", int(((parts[0] <= 12) & (parts[1] <= 12)).sum()))
print("  둘 다 ≤12 예:", sl[(parts[0] <= 12) & (parts[1] <= 12)].head(5).tolist())

# 6) 범주 열 표기
print("\n## 범주 열 값")
for c in ["country", "ar_currency", "oecd_crc", "ksure_insured", "segment", "buyer_type", "industry", "region"]:
    print(c, df[c].astype(str).value_counts().to_dict())
print("country ↔ country_code:", df.groupby("country_code").country.unique().map(list).to_dict())
print("country_code ↔ oecd_crc:", df.groupby("country_code").oecd_crc.unique().map(list).to_dict())
print("industry 빈칸:", df[df.industry.isna()][["xlrow", "buyer_id", "segment", "buyer_type"]].values.tolist())
print("payment_terms_raw 고유 표기 수:", df.payment_terms_raw.nunique(),
      "| 대소문자·공백 정리 후:", df.payment_terms_raw.str.strip().str.lower().nunique())

# 7) 열 사이 논리 점검(숫자로 바뀌는 값만)
print("\n## 열 사이 논리 점검")
n = {c: pd.to_numeric(df[c], errors="coerce") for c in num_cols}
print("overdue > ar_balance:", df[n["overdue_amount"] > n["ar_balance"]][["xlrow", "buyer_id", "ar_balance", "overdue_amount"]].values.tolist())
print("dpd>0 & overdue=0:", df[(n["max_dpd_days"] > 0) & (n["overdue_amount"] == 0)][["xlrow", "buyer_id"]].values.tolist())
print("dpd=0 & overdue>0:", df[(n["max_dpd_days"] == 0) & (n["overdue_amount"] > 0)][["xlrow", "buyer_id"]].values.tolist())
print("ar_balance 빈칸 & overdue>0:", df[df.ar_balance.isna() & (n["overdue_amount"] > 0)][["xlrow", "buyer_id", "overdue_amount"]].values.tolist())
print("pay_score 범위:", n["pay_score"].min(), n["pay_score"].max())
print("음수 D/E:", df[n["debt_to_equity_fy2025"] < 0][["xlrow", "buyer_id", "debt_to_equity_fy2025"]].values.tolist())
nr = df.fin_summary_text.eq("FY2025 financial statements not received.")
print("재무 미수령 문구:", int(nr.sum()), "| 그중 매출 빈칸:", int(df.revenue_usd_fy2025[nr].isna().sum()),
      "| 매출 빈칸 총:", int(df.revenue_usd_fy2025.isna().sum()))
print("미수령 아닌데 비율 빈칸:", {c: int(df.loc[~nr, c].isna().sum()) for c in num_cols[6:]})
print("ar_balance 상위:", df.assign(v=n["ar_balance"]).nlargest(5, "v")[["xlrow", "buyer_id", "ar_balance", "ar_currency"]].values.tolist())
print("max_dpd 상위:", df.assign(v=n["max_dpd_days"]).nlargest(5, "v")[["xlrow", "buyer_id", "max_dpd_days"]].values.tolist())
print("소수점 overdue:", df[df.overdue_amount.map(lambda v: isinstance(v, float) and not pd.isna(v) and v != int(v))][["xlrow", "buyer_id", "overdue_amount"]].values.tolist())
print("소수점 ar_balance:", df[df.ar_balance.map(lambda v: isinstance(v, float) and not pd.isna(v) and v != int(v))][["xlrow", "buyer_id", "ar_balance"]].values.tolist())
# 요약문 매출(USD xM) vs revenue 열
m = df.fin_summary_text.str.extract(r"USD ([\d.]+)M")[0].astype(float) * 1e6
gap = (m - n["revenue_usd_fy2025"]).abs() / n["revenue_usd_fy2025"]
print("요약문 매출 vs revenue 열 5% 초과 차이:", df[gap > 0.05][["xlrow", "buyer_id", "revenue_usd_fy2025"]].values.tolist())
print("요약문에 매출 있는데 revenue 빈칸:", df[m.notna() & n["revenue_usd_fy2025"].isna()][["xlrow", "buyer_id"]].values.tolist())
