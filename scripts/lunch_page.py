"""한빛식당(가상) 밥 예보 페이지 — 안내서 「5. 감 검증」 · 「6. 페이지 규칙」.

workbench/day3/outputs/lunch_clean.csv 를 읽어 계산하고
workbench/day3/outputs/hanbit_lunch.html 한 장을 쓴다(같은 입력이면 같은 페이지).
지금 구역: 머리 · 영양사님 감 검증
실행: uv run python scripts/lunch_page.py
"""

import html
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "workbench/day3/outputs/lunch_clean.csv"
MEMO = ROOT / "labs/day3/lab-c/nutritionist_memo.md"
OUT = ROOT / "workbench/day3/outputs/hanbit_lunch.html"

THRESHOLD = 2.0  # 100명당 2명 — 사람이 정한 선
ACCENT, WARN, GRAY = "#1d5fbf", "#c2410c", "#6b7280"
CHART_JS = "https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"
FONT_CSS = "https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap"


# ---------------------------------------------------------------- 데이터
def load_clean() -> pd.DataFrame:
    df = pd.read_csv(CLEAN, encoding="utf-8-sig")
    df["행사"] = df["행사"].fillna("")
    df["rate"] = df["식수"] / df["출근예정"] * 100  # 출근 100명당 식수
    return df


def memo_beliefs() -> dict[int, str]:
    """감 노트의 믿음 글(굵은 글씨 + 뒤 문장)을 원문 그대로 가져온다."""
    text = MEMO.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"^(\d)\. \*\*(.+?)\*\*\s*(.*)$", text, flags=re.M):
        out[int(m[1])] = (m[2] + " " + m[3]).strip()
    return out


# ---------------------------------------------------------------- 감 검증 계산
def verdict(diff: float) -> str:
    """diff = 믿음 방향으로 잰 차이(양수면 믿음대로)."""
    if diff >= THRESHOLD:
        return "맞음"
    if diff <= -THRESHOLD:
        return "틀림"
    return "반만"


def grp(s: pd.Series) -> dict:
    return {"rate": float(s.mean()), "n": int(s.size)}


def belief_checks(df: pd.DataFrame) -> list[dict]:
    base = df[(df["행사"] == "") & (df["월급날"] == 0)]
    r = base["rate"]
    beliefs = memo_beliefs()
    cards = []

    def pair(no, title, a_lbl, a, b_lbl, b, diff, extra=""):
        cards.append({
            "no": no, "title": title, "memo": beliefs.get(no, "확인 필요"),
            "labels": [a_lbl, b_lbl], "values": [round(a["rate"], 1), round(b["rate"], 1)],
            "ns": [a["n"], b["n"]], "diff": round(diff, 1), "verdict": verdict(diff), "extra": extra,
        })

    # 믿음 1 비 오는 날 > 맑은 날
    rain, sun = grp(r[base["날씨"] == "비"]), grp(r[base["날씨"] == "맑음"])
    pair(1, "비 오는 날 vs 맑은 날", "비 오는 날", rain, "맑은 날", sun, rain["rate"] - sun["rate"])

    # 믿음 2 금요일 < 월–목
    fri, mon_thu = grp(r[base["요일"] == "금"]), grp(r[base["요일"].isin(["월", "화", "수", "목"])])
    pair(2, "금요일 vs 월–목", "금요일", fri, "월–목", mon_thu, mon_thu["rate"] - fri["rate"])

    # 믿음 3 메뉴별(높은 순) — 돈가스가 1등이고 2등보다 2명 이상 많으면 맞음
    menu = base.groupby("메인메뉴")["rate"].agg(["mean", "size"]).sort_values("mean", ascending=False)
    top, second = menu.index[0], menu.index[1]
    gap = menu["mean"].iloc[0] - menu["mean"].iloc[1]
    if top == "돈가스":
        v3 = "맞음" if gap >= THRESHOLD else "반만"
    else:
        v3 = "반만" if menu["mean"].iloc[0] - menu.loc["돈가스", "mean"] < THRESHOLD else "틀림"
    don_rank = list(menu.index).index("돈가스") + 1
    cards.append({
        "no": 3, "title": "메뉴별 (높은 순)", "memo": beliefs.get(3, "확인 필요"),
        "labels": list(menu.index), "values": [round(v, 1) for v in menu["mean"]],
        "ns": [int(v) for v in menu["size"]],
        "diff": round(float(menu["mean"].iloc[0] - menu.loc["돈가스", "mean"]), 1),
        "verdict": v3,
        "extra": f"1등 {top} · 2등 {second} (차이 {gap:.1f}명) · 돈가스는 {len(menu)}개 메뉴 중 {don_rank}등",
        "highlight": "돈가스",
    })

    # 믿음 4 31도 이상 < 25도 이상 31도 미만
    t = base["최고기온"]
    hot, warm = grp(r[t >= 31]), grp(r[(t >= 25) & (t < 31)])
    pair(4, "31도 이상 vs 25–31도", "31도 이상", hot, "25도 이상 31도 미만", warm,
         warm["rate"] - hot["rate"], extra=f"31도 이상인 날 {hot['n']}일")

    # 믿음 5 월요일 < 화–목
    mon, tue_thu = grp(r[base["요일"] == "월"]), grp(r[base["요일"].isin(["화", "수", "목"])])
    pair(5, "월요일 vs 화–목", "월요일", mon, "화–목", tue_thu, tue_thu["rate"] - mon["rate"])

    # 메모에 없던 규칙: 월급날(모두) vs 보통 날
    pay, normal = grp(df.loc[df["월급날"] == 1, "rate"]), grp(r)
    d = pay["rate"] - normal["rate"]
    cards.append({
        "no": 0, "title": "월급날 vs 보통 날", "memo": "메모에 없던 규칙 — 데이터에서 찾은 것",
        "labels": ["월급날", "보통 날"], "values": [round(pay["rate"], 1), round(normal["rate"], 1)],
        "ns": [pay["n"], normal["n"]], "diff": round(d, 1),
        "verdict": "차이 있음" if abs(d) >= THRESHOLD else "차이 작음",
        "extra": f"월급날이 100명당 {abs(d):.1f}명 {'적음' if d < 0 else '많음'}",
    })
    return cards


# ---------------------------------------------------------------- HTML 조각
def e(s) -> str:
    return html.escape(str(s))


def badge_class(v: str) -> str:
    return {"맞음": "ok", "반만": "half", "틀림": "bad", "차이 있음": "new", "차이 작음": "half"}[v]


def card_html(c: dict, idx: int) -> str:
    if c["no"] == 3:
        nums = (f'<div class="nums"><div><span class="lbl">1등 {e(c["labels"][0])}</span>'
                f'<b>{c["values"][0]:.1f}</b></div>'
                f'<div><span class="lbl">돈가스</span><b>{c["values"][c["labels"].index("돈가스")]:.1f}</b></div></div>')
    else:
        nums = "".join(
            f'<div><span class="lbl">{e(l)} ({n}일)</span><b>{v:.1f}</b></div>'
            for l, v, n in zip(c["labels"], c["values"], c["ns"]))
        nums = f'<div class="nums">{nums}</div>'
    head = "메모에 없던 규칙" if c["no"] == 0 else f"믿음 {c['no']}"
    h = 70 + 26 * len(c["labels"]) if c["no"] == 3 else 120
    extra = f'<p class="extra">{e(c["extra"])}</p>' if c["extra"] else ""
    return f"""
<article class="card{' card-new' if c['no'] == 0 else ''}">
  <div class="card-top"><span class="kicker">{head} · {e(c['title'])}</span>
    <span class="badge {badge_class(c['verdict'])}">{e(c['verdict'])}</span></div>
  <p class="memo">“{e(c['memo'])}”</p>
  {nums}
  <div class="chart" style="height:{h}px"><canvas id="belief{idx}"></canvas></div>
  {extra}
</article>"""


def section_beliefs(cards: list[dict]) -> str:
    body = "".join(card_html(c, i) for i, c in enumerate(cards))
    return f"""
<section id="beliefs">
  <h2>영양사님 감 검증</h2>
  <p class="lead">출근 인원이 다른 날도 견줄 수 있게 <b>출근 100명당 식수</b>(식수 ÷ 출근예정 × 100)로 비교했습니다.
  행사가 없고 월급날이 아닌 날만 썼습니다. 100명당 2명 이상 차이 나면 '차이 있음'으로 봅니다(사람이 정한 선).</p>
  <p class="legend"><span class="badge ok">맞음</span> 믿음대로 차이 있음
    <span class="badge half">반만</span> 차이가 2명보다 작음
    <span class="badge bad">틀림</span> 믿음과 반대로 차이 있음</p>
  <div class="grid">{body}</div>
</section>"""


def page(df: pd.DataFrame, sections: list[str], data: dict) -> str:
    period = f"{df['날짜'].min()} – {df['날짜'].max()}"
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>한빛식당 밥 예보</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{FONT_CSS}" rel="stylesheet">
<script src="{CHART_JS}"></script>
<style>
:root {{ --accent:{ACCENT}; --warn:{WARN}; --gray:{GRAY}; --ink:#1f2933; --line:#e3e6ea; --bg:#f5f6f8; }}
* {{ box-sizing:border-box; }}
html {{ -webkit-text-size-adjust:100%; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font-family:'Noto Sans KR',sans-serif;
  font-size:16px; line-height:1.6; word-break:keep-all; overflow-wrap:break-word; }}
.wrap {{ max-width:1080px; margin:0 auto; padding:24px 16px 48px; }}
header {{ background:#fff; border-bottom:1px solid var(--line); }}
header .wrap {{ padding-top:28px; padding-bottom:22px; }}
h1 {{ margin:0 0 6px; font-size:28px; line-height:1.3; }}
header p {{ margin:0; color:var(--gray); font-size:15px; }}
section {{ margin-top:28px; }}
h2 {{ font-size:22px; margin:0 0 8px; }}
.lead {{ margin:0 0 10px; font-size:15px; }}
.legend {{ margin:0 0 16px; font-size:14px; color:var(--gray); display:flex; flex-wrap:wrap; gap:6px 12px; align-items:center; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:14px; }}
.card {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:16px; min-width:0; }}
.card-new {{ border-style:dashed; }}
.card-top {{ display:flex; justify-content:space-between; align-items:flex-start; gap:8px; }}
.kicker {{ font-size:14px; font-weight:700; color:var(--gray); }}
.badge {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:14px; font-weight:700; white-space:nowrap; color:#fff; }}
.badge.ok {{ background:var(--accent); }} .badge.half {{ background:var(--gray); }}
.badge.bad {{ background:var(--warn); }}
.badge.new {{ background:#fff; color:var(--accent); border:1.5px solid var(--accent); }}
.memo {{ margin:10px 0 12px; font-size:15px; }}
.nums {{ display:flex; gap:12px; flex-wrap:wrap; }}
.nums div {{ flex:1 1 120px; background:var(--bg); border-radius:8px; padding:8px 10px; }}
.nums .lbl {{ display:block; font-size:14px; color:var(--gray); }}
.nums b {{ font-size:24px; font-variant-numeric:tabular-nums; }}
.chart {{ position:relative; margin-top:10px; width:100%; }}
.extra {{ margin:8px 0 0; font-size:14px; color:var(--gray); }}
footer {{ margin-top:32px; font-size:14px; color:var(--gray); }}
</style>
</head>
<body>
<header><div class="wrap">
  <h1>한빛식당 밥 예보</h1>
  <p>(가상) 한빛정밀(주) 본사 구내식당 · 기록 기간 {period} · 만든 사람 총무팀 최 대리(가상)</p>
</div></header>
<main class="wrap">
{''.join(sections)}
<footer>숫자는 모두 scripts/lunch_page.py가 정제된 기록(lunch_clean.csv)에서 계산한 값입니다. 회사 · 식당 · 인물은 모두 가상입니다.</footer>
</main>
<script id="page-data" type="application/json">{json.dumps(data, ensure_ascii=False)}</script>
<script>
const D = JSON.parse(document.getElementById('page-data').textContent);
const C = {{ accent:'{ACCENT}', warn:'{WARN}', gray:'#b8bec6' }};
Chart.defaults.font.family = "'Noto Sans KR', sans-serif";
Chart.defaults.font.size = 14;
D.beliefs.forEach((c, i) => {{
  const colors = c.labels.map((l, j) =>
    c.highlight ? (l === c.highlight ? C.accent : C.gray) : (j === 0 ? C.accent : C.gray));
  new Chart(document.getElementById('belief' + i), {{
    type: 'bar',
    data: {{ labels: c.labels, datasets: [{{ data: c.values, backgroundColor: colors, borderRadius: 4, maxBarThickness: 22 }}] }},
    options: {{
      indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
      plugins: {{ legend: {{ display: false }},
        tooltip: {{ callbacks: {{ label: (t) => '100명당 ' + t.raw.toFixed(1) + '명 (' + c.ns[t.dataIndex] + '일)' }} }} }},
      scales: {{ x: {{ beginAtZero: true, grid: {{ color: '#eef0f2' }}, ticks: {{ maxTicksLimit: 5 }} }},
                 y: {{ grid: {{ display: false }} }} }}
    }}
  }});
}});
</script>
</body>
</html>
"""


def main() -> None:
    df = load_clean()
    cards = belief_checks(df)
    sections = [section_beliefs(cards)]
    data = {"beliefs": cards}
    OUT.write_text(page(df, sections, data), encoding="utf-8")

    for c in cards:
        head = "월급날" if c["no"] == 0 else f"믿음 {c['no']}"
        if c["no"] == 3:
            pairs = " · ".join(f"{l} {v:.1f}" for l, v in zip(c["labels"], c["values"]))
            print(f"{head}: {pairs} → {c['verdict']} ({c['extra']})")
        else:
            print(f"{head}: {c['labels'][0]} {c['values'][0]:.1f}({c['ns'][0]}일) vs "
                  f"{c['labels'][1]} {c['values'][1]:.1f}({c['ns'][1]}일) · 차이 {c['diff']:+.1f} → {c['verdict']}"
                  + (f" · {c['extra']}" if c["extra"] else ""))
    print(f"저장: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
