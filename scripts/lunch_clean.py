"""한빛식당(가상) 점심 기록 정제 — 안내서 「4. 정제 규칙」, workbench/day3/outputs/lunch_rules.md 표 그대로.

원본 labs/day3/lab-c/hanbit_lunch_log.csv 는 읽기만 한다.
결과: workbench/day3/outputs/lunch_clean.csv (UTF-8 BOM) · lunch_clean_log.md
실행: uv run python scripts/lunch_clean.py
"""

import math
import re
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "labs/day3/lab-c/hanbit_lunch_log.csv"
OUT_DIR = ROOT / "workbench/day3/outputs"
OUT_CSV = OUT_DIR / "lunch_clean.csv"
OUT_LOG = OUT_DIR / "lunch_clean_log.md"

# R6 '수기 집계' 줄에 대한 수강생 결정: "뺀다" 또는 "×10 보정"
MANUAL_DECISION = "뺀다"

DOW_KO = ["월", "화", "수", "목", "금", "토", "일"]
DOW_WRITTEN = {
    **{d: i for i, d in enumerate(DOW_KO)},
    **{d + "요일": i for i, d in enumerate(DOW_KO)},
    **{d: i for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])},
}
WEATHER = {
    "맑음": "맑음", "맑": "맑음", "sunny": "맑음",
    "흐림": "흐림", "구름많음": "흐림", "cloudy": "흐림",
    "비": "비", "rain": "비", "우천": "비", "소나기": "비", "흐리고 비": "비",
    "눈": "눈", "snow": "눈",
    "": "모름",
}
MENU = {"돈까스": "돈가스", "카레라이스": "카레", "제육": "제육볶음",
        "치킨마요덮밥": "치킨마요", "김치 찌개": "김치찌개"}
EVENT = {"외부손님": "외부 손님 방문", "전사교육": "전사 교육"}
COLS = ["날짜", "요일", "날씨", "최고기온", "메인메뉴", "행사", "월급날", "출근예정", "식수", "비고"]


def parse_date(s: str) -> str:
    s = s.strip()
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    m = re.fullmatch(r"(\d{1,2})월\s*(\d{1,2})일", s)
    if m:
        mo, d = int(m[1]), int(m[2])
        return date(2025 if mo >= 10 else 2026, mo, d).isoformat()
    raise ValueError(f"해석할 수 없는 날짜: {s!r}")


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def main() -> None:
    df = pd.read_csv(SRC, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    assert list(df.columns) == COLS, df.columns
    n_start = len(df)
    log: list[tuple[str, str, int, int]] = []  # (규칙, 내용, 고친/뺀 줄 수, 남은 줄 수)

    # R1 날짜 통일
    new = df["날짜"].map(parse_date)
    log.append(("R1", "날짜를 YYYY-MM-DD로 (고침)", int((new != df["날짜"]).sum()), len(df)))
    df["날짜"] = new

    # R2 요일 다시 계산 — 실제와 '달랐던' 줄만 센다
    actual = df["날짜"].map(lambda s: date.fromisoformat(s).weekday())
    written = df["요일"].map(DOW_WRITTEN)
    log.append(("R2", "요일을 날짜에서 다시 계산 (실제와 달랐던 줄)", int((written != actual).sum()), len(df)))
    df["요일"] = actual.map(lambda i: DOW_KO[i])

    # R3 휴무 빼기
    m = df["비고"] == "휴무"
    df = df[~m]
    log.append(("R3", "비고 `휴무` 줄 뺌", int(m.sum()), len(df)))

    # R4 같은 날짜 두 줄 — 재집계 줄, 없으면 나중 줄
    df = df.reset_index(drop=True)
    df["_re"] = df["비고"].str.contains("재집계", regex=False)
    df["_ord"] = range(len(df))
    keep = (df.sort_values(["_re", "_ord"]).groupby("날짜").tail(1).index)
    n_before = len(df)
    df = df.loc[sorted(keep)].drop(columns=["_re", "_ord"])
    log.append(("R4", "같은 날짜 두 줄 중 하나 뺌", n_before - len(df), len(df)))

    # R5 식수 빈칸 빼기
    m = df["식수"].str.strip() == ""
    df = df[~m]
    log.append(("R5", "식수 빈칸 줄 뺌", int(m.sum()), len(df)))

    # R10 출근예정 빈칸 채우기 — 같은 요일 바로 앞 기록 4개(출근예정 있는 줄)의 median, 반올림
    df = df.sort_values("날짜", kind="stable").reset_index(drop=True)
    n_fill = 0
    for i in df.index[df["출근예정"].str.strip() == ""]:
        prev = df[(df.index < i) & (df["요일"] == df.at[i, "요일"]) & (df["출근예정"].str.strip() != "")]
        last4 = prev["출근예정"].astype(int).tail(4)
        if len(last4) < 4:
            raise ValueError(f"{df.at[i, '날짜']}: 같은 요일 앞 기록이 4개보다 적음")
        df.at[i, "출근예정"] = str(round_half_up(last4.median()))
        n_fill += 1
    log.append(("R10", "출근예정 빈칸 채움 (같은 요일 앞 4개 median)", n_fill, len(df)))

    # R6 불가능한 식수 — '수기 집계' 줄은 수강생 결정대로
    att = df["출근예정"].astype(int)
    meal = df["식수"].astype(int)
    manual = df["비고"] == "수기 집계"
    if MANUAL_DECISION == "×10 보정":
        df.loc[manual, "식수"] = (meal[manual] * 10).astype(str)
        meal = df["식수"].astype(int)
        bad = ((meal > att) | (meal < att * 0.2)) & ~manual
        n6 = int(bad.sum() + manual.sum())
    else:  # 뺀다
        bad = (meal > att) | (meal < att * 0.2) | manual
        n6 = int(bad.sum())
    df = df[~bad]
    log.append(("R6", f"불가능한 식수 줄 뺌 ('수기 집계' 줄: {MANUAL_DECISION})", n6, len(df)))

    # R7 날씨 넷으로(빈칸은 모름)
    w = df["날씨"].str.strip()
    unknown = sorted(set(w) - set(WEATHER))
    if unknown:
        raise ValueError(f"규칙에 없는 날씨 표기: {unknown}")
    new = w.map(WEATHER)
    log.append(("R7", "날씨 표기 통일 (빈칸 → 모름 포함)", int((new != df["날씨"]).sum()), len(df)))
    df["날씨"] = new

    # R8 최고기온 단위 · 공백 떼기
    new = df["최고기온"].str.replace("℃", "", regex=False).str.replace("°C", "", regex=False).str.replace(" ", "", regex=False)
    log.append(("R8", "최고기온 단위 · 공백 뗌", int((new != df["최고기온"]).sum()), len(df)))
    df["최고기온"] = new

    # R9 이름 통일 — 메뉴 · 행사 따로 세어 더함
    n_menu = int(df["메인메뉴"].isin(MENU).sum())
    n_event = int(df["행사"].isin(EVENT).sum())
    df["메인메뉴"] = df["메인메뉴"].replace(MENU)
    df["행사"] = df["행사"].replace(EVENT)
    log.append(("R9", f"이름 통일 (메뉴 {n_menu} + 행사 {n_event})", n_menu + n_event, len(df)))

    # 마지막 정리
    df["월급날"] = (df["월급날"].str.strip() == "Y").astype(int)
    df["출근예정"] = df["출근예정"].astype(int)
    df["식수"] = df["식수"].astype(int)
    df = df.sort_values("날짜").reset_index(drop=True)[COLS]
    assert df["날짜"].is_unique
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    lines = [
        "# 한빛식당(가상) 점심 기록 — 정제 기록",
        "",
        "- 코드: `scripts/lunch_clean.py` · 규칙: `workbench/day3/outputs/lunch_rules.md`",
        "- 세는 법: 그 규칙을 적용할 때 남아 있는 줄에서 셈. R2는 실제 요일과 달랐던 줄만, R9는 메뉴와 행사를 따로 세어 더함.",
        f"- '수기 집계' 줄: **{MANUAL_DECISION}**",
        "",
        "| 순서 | 규칙 | 내용 | 고친(뺀) 줄 수 | 적용 뒤 남은 줄 |",
        "|---|---|---|---|---|",
        *[f"| {k} | {r} | {t} | {n} | {left} |" for k, (r, t, n, left) in enumerate(log, 1)],
        "",
        f"**처음 {n_start}줄 → 남은 {len(df)}줄** · 날짜 범위 {df['날짜'].min()} – {df['날짜'].max()}",
        "",
    ]
    OUT_LOG.write_text("\n".join(lines), encoding="utf-8")

    print(f"처음 {n_start}줄 → 남은 {len(df)}줄")
    for r, t, n, left in log:
        print(f"  {r:>3}  {n:>3}  (남은 {left})  {t}")
    print(f"저장: {OUT_CSV.relative_to(ROOT)} · {OUT_LOG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
