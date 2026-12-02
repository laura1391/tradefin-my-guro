"""한빛식당(가상) 점심 기록 데이터 진단 — 안내서 「3. 데이터 진단」.

원본 labs/day3/lab-c/hanbit_lunch_log.csv 는 읽기만 하고,
진단 보고서 workbench/day3/outputs/lunch_quality.md 만 쓴다.
실행: uv run python scripts/lunch_quality.py
"""

import re
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "labs/day3/lab-c/hanbit_lunch_log.csv"
OUT = ROOT / "workbench/day3/outputs/lunch_quality.md"

STD_WEATHER = {"맑음", "흐림", "비", "눈"}
STD_DOW = {"월", "화", "수", "목", "금"}
DOW_KO = ["월", "화", "수", "목", "금", "토", "일"]
DOW_MAP = {
    **{d: i for i, d in enumerate(DOW_KO)},
    **{d + "요일": i for i, d in enumerate(DOW_KO)},
    **{d: i for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])},
}
MENU_VARIANTS = ["돈까스", "카레라이스", "제육", "치킨마요덮밥", "김치 찌개"]
EVENT_VARIANTS = ["외부손님", "전사교육"]


def date_format(s: str) -> str:
    """날짜 글자의 형식 이름(진단용)."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return "YYYY-MM-DD"
    if re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", s):
        return "YYYY/MM/DD"
    if re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,2}", s):
        return "YYYY.M.D"
    if re.fullmatch(r"\d{1,2}월 \d{1,2}일", s):
        return "M월 D일(연도 없음)"
    return "알 수 없음"


def parse_date(s: str):
    """진단용 임시 해석. 연도 없으면 10–12월 2025, 1–9월 2026."""
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})월 (\d{1,2})일", s)
    if m:
        mo, d = int(m[1]), int(m[2])
        return date(2025 if mo >= 10 else 2026, mo, d)
    return None


def to_int(s: str):
    s = s.strip()
    return int(s) if re.fullmatch(r"-?\d+", s) else None


def ex(series: pd.Series, n: int = 2) -> str:
    vals = list(dict.fromkeys(series.tolist()))[:n]
    return " · ".join(f"`{v}`" if v != "" else "(빈칸)" for v in vals) or "—"


def md_row(df: pd.DataFrame, cols) -> list[str]:
    lines = ["| 줄 번호 | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for i, r in df.iterrows():
        lines.append(f"| {i} | " + " | ".join(r[c] if r[c] != "" else "(빈칸)" for c in cols) + " |")
    return lines


def main() -> None:
    df = pd.read_csv(SRC, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    df.index = df.index + 2  # 파일의 실제 줄 번호(머리 줄 = 1)

    df["_fmt"] = df["날짜"].map(date_format)
    df["_date"] = df["날짜"].map(parse_date)
    df["_att"] = df["출근예정"].map(to_int)
    df["_meal"] = df["식수"].map(to_int)
    holiday = df["비고"] == "휴무"
    work = df[~holiday]

    n_rows = len(df)
    dmin, dmax = min(d for d in df["_date"] if d), max(d for d in df["_date"] if d)

    # 1) 날짜 형식
    bad_date = df[df["_fmt"] != "YYYY-MM-DD"]
    fmt_counts = bad_date["_fmt"].value_counts()

    # 2) 요일 표기 / 실제 요일과 다름
    bad_dow = df[~df["요일"].isin(STD_DOW)]
    dow_counts = bad_dow["요일"].value_counts()
    written = df["요일"].map(DOW_MAP)
    actual = df["_date"].map(lambda d: d.weekday() if d else None)
    wrong_dow = df[written != actual]

    # 3) 같은 날짜 두 줄
    dup_mask = df["_date"].duplicated(keep=False)
    dup = df[dup_mask]
    n_dup_dates = dup["_date"].nunique()

    # 4) 휴무
    hol = df[holiday]

    # 5) 식수 빈칸
    meal_blank = df[df["식수"] == ""]

    # 6) 불가능해 보이는 식수(휴무 제외, 둘 다 있는 줄)
    both = work[work["_att"].notna() & work["_meal"].notna()]
    over = both[both["_meal"] > both["_att"]]
    under = both[both["_meal"] < both["_att"] * 0.2]
    impossible = pd.concat([over, under]).sort_index()

    # 7) 날씨 표기
    bad_weather = work[~work["날씨"].isin(STD_WEATHER)]
    weather_counts = bad_weather["날씨"].replace("", "(빈칸)").value_counts()

    # 8) 최고기온 단위 · 빈칸
    t_c1 = df[df["최고기온"].str.contains("℃", regex=False)]
    t_c2 = df[df["최고기온"].str.contains("°C", regex=False)]
    t_blank = work[work["최고기온"] == ""]

    # 9) 메뉴 · 행사 이름 섞임
    bad_menu = df[df["메인메뉴"].isin(MENU_VARIANTS)]
    bad_event = df[df["행사"].isin(EVENT_VARIANTS)]
    menu_counts = bad_menu["메인메뉴"].value_counts()
    event_counts = bad_event["행사"].value_counts()

    # 10) 출근예정 빈칸
    att_blank = df[df["출근예정"] == ""]

    # 비고
    memo_counts = df.loc[df["비고"] != "", "비고"].value_counts()

    # 사람이 정할 줄
    manual = df[df["비고"] == "수기 집계"]

    summary = [
        ("날짜 형식 섞임", len(bad_date), ex(bad_date["날짜"]),
         " · ".join(f"{k} {v}" for k, v in fmt_counts.items())),
        ("요일 표기 섞임", len(bad_dow), ex(bad_dow["요일"]),
         " · ".join(f"`{k}` {v}" for k, v in dow_counts.items())
         + f" / 참고: 적힌 요일 ≠ 실제 요일 {len(wrong_dow)}줄"),
        ("같은 날짜가 두 줄", len(dup), ex(dup["날짜"]), f"날짜 {n_dup_dates}개"),
        ("휴무 줄", len(hol), ex(hol["날짜"]), "비고 = `휴무`"),
        ("식수 빈칸", len(meal_blank), ex(meal_blank["날짜"]), "날짜 예시"),
        ("불가능해 보이는 식수", len(impossible),
         ex(impossible["식수"]),
         f"출근예정보다 많음 {len(over)} · 출근예정의 20% 미만 {len(under)}"),
        ("날씨 표기 섞임(빈칸 포함, 휴무 제외)", len(bad_weather), ex(bad_weather["날씨"]),
         " · ".join(f"`{k}` {v}" for k, v in weather_counts.items())),
        ("최고기온 단위 `℃`", len(t_c1), ex(t_c1["최고기온"]), ""),
        ("최고기온 단위 `°C`", len(t_c2), ex(t_c2["최고기온"]), ""),
        ("최고기온 빈칸(휴무 제외)", len(t_blank), ex(t_blank["날짜"]), "날짜 예시"),
        ("메뉴 이름 섞임", len(bad_menu), ex(bad_menu["메인메뉴"]),
         " · ".join(f"`{k}` {v}" for k, v in menu_counts.items())),
        ("행사 이름 섞임", len(bad_event), ex(bad_event["행사"]),
         " · ".join(f"`{k}` {v}" for k, v in event_counts.items())),
        ("출근예정 빈칸", len(att_blank), ex(att_blank["날짜"]), "날짜 예시"),
    ]

    cols = ["날짜", "요일", "출근예정", "식수", "비고"]
    L = [
        "# 한빛식당(가상) 점심 기록 — 데이터 진단",
        "",
        f"- 원본: `labs/day3/lab-c/hanbit_lunch_log.csv` (읽기만 함, 고치지 않음)",
        "- 만든 코드: `scripts/lunch_quality.py` — 이 문서의 숫자는 모두 이 코드가 센 값입니다.",
        "- 줄 번호는 파일의 실제 줄 번호(머리 줄 = 1)입니다.",
        "",
        "## 1. 기본 정보",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| 줄 수(머리 줄 제외) | {n_rows} |",
        f"| 열 이름({len(df.columns) - 4}개) | {' · '.join(c for c in df.columns if not c.startswith('_'))} |",
        f"| 날짜 범위(진단용 임시 해석) | {dmin} – {dmax} |",
        f"| 휴무 줄 / 휴무 아닌 줄 | {len(hol)} / {len(work)} |",
        "",
        "## 2. 엉망인 곳 — 종류별",
        "",
        "| 종류 | 줄 수 | 예시 2개(원본 글자 그대로) | 자세히 |",
        "|---|---|---|---|",
        *[f"| {a} | {b} | {c} | {d} |" for a, b, c, d in summary],
        "",
        "### 2-1. 같은 날짜가 두 줄",
        "",
        *md_row(dup, ["날짜", "메인메뉴", "출근예정", "식수", "비고"]),
        "",
        "### 2-2. 적힌 요일이 실제 요일과 다른 줄",
        "",
        *md_row(wrong_dow.assign(실제요일=wrong_dow["_date"].map(lambda d: DOW_KO[d.weekday()])),
                ["날짜", "요일", "실제요일"]),
        "",
        "### 2-3. 불가능해 보이는 식수",
        "",
        *md_row(impossible, cols),
        "",
        "## 3. 비고 열에 나오는 글",
        "",
        "| 비고(원문 그대로) | 줄 수 |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in memo_counts.items()],
        "",
        "## 4. 사람이 정해야 할 줄",
        "",
        "### 4-1. 지울지 고칠지 결정 필요 — 비고 `수기 집계`",
        "",
        *md_row(manual, cols),
        "",
        "- 식수가 출근예정의 20% 미만입니다. 정제 단계(R6)에서 **뺀다** / **×10 보정** 중 수강생이 정합니다.",
        "",
        "### 4-2. 확인 필요(참고)",
        "",
        "- 2-3의 '불가능해 보이는 식수' 줄 중 `수기 집계`가 아닌 줄은 정제 규칙 R6로 빠집니다.",
        "- 2-2의 '적힌 요일 ≠ 실제 요일' 줄은 정제 규칙 R2로 요일을 날짜에서 다시 계산합니다. 날짜 자체가 잘못 적혔을 가능성은 확인 필요입니다.",
        "",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L), encoding="utf-8")

    print(f"[1] 줄 수 {n_rows} · 날짜 범위 {dmin} – {dmax}")
    print("[2] " + " · ".join(f"{a} {b}" for a, b, _, _ in summary))
    print("[3] 사람이 정할 줄: " + " · ".join(
        f"{r['날짜']} 출근 {r['출근예정']} 식수 {r['식수']} 비고 {r['비고']}" for _, r in manual.iterrows()))
    print(f"저장: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
