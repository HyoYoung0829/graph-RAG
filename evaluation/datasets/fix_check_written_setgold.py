"""Part B gold for fix_check_written.jsonl. Reads only docs/research/incident_table.csv."""
import csv, json, re, sys
from pathlib import Path

CSV = Path(__file__).resolve().parents[2] / "docs" / "research" / "incident_table.csv"

def load():
    rows = []
    with open(CSV, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            ids = [x for x in re.split(r"[|;]", r["report_ids"]) if x]
            pubs = [x for x in re.split(r"[|;]", r["published_dates"]) if x]
            r["_reports"] = list(zip(ids, pubs))
            rows.append(r)
    return rows

def match_filters(r, filters):
    return all(str(r[k]).strip() == str(v) for k, v in filters.items())

def compute(rows, basis, d_from, d_to, filters, as_of):
    inc, reps = [], []
    for r in rows:
        if not match_filters(r, filters):
            continue
        visible = [(i, p) for i, p in r["_reports"] if p <= as_of]
        if not visible or r["accident_date"] > as_of:
            continue
        if basis == "accident":
            if d_from <= r["accident_date"] <= d_to:
                inc.append(r["incident_id"]); reps += [i for i, _ in visible]
        else:
            hit = [i for i, p in visible if d_from <= p <= d_to]
            if hit:
                inc.append(r["incident_id"]); reps += hit
    return inc, reps

# id, question, context, as_of, basis, from, to, filters, why
ITEMS = [
 ("fx-b01", "작년 하반기에 공개된 사고조사 보고서 몇 건이야?", "", "2026-12-06", "published", "2025-07-01", "2025-12-31", {}, "상대 기간(작년 하반기)+공개일 기준"),
 ("fx-b02", "2023년 2분기에 난 탈선 사고 목록 좀 뽑아줘", "", "2024-05-01", "accident", "2023-04-01", "2023-06-30", {"accident_type": "탈선"}, "분기+유형 필터, 발생일 기준"),
 ("fx-b03", "올해 1~4월 사이에 나온 조사보고서 뭐 있었지?", "", "2026-12-06", "published", "2026-01-01", "2026-04-30", {}, "월 범위+공개일 기준"),
 ("fx-b04", "작년에 발생한 화물열차 사고 전부 알려줘", "보고서가 나온 것 기준으로 정리 중", "2025-03-01", "accident", "2024-01-01", "2024-12-31", {"freight": "True"}, "작년 발생분 중 as_of까지 보고서가 나온 것만(쌍룡역 건은 아직 미공개)"),
 ("fx-b05", "올해 상반기에 공개된 보고서 중 화물열차 관련은 몇 건?", "", "2026-07-01", "published", "2026-01-01", "2026-06-30", {"freight": "True"}, "올해 상반기+화물 필터, 공개일 기준"),
 ("fx-b06", "2018년 한 해 동안 공개된 사고조사 보고서가 몇 건이었는지 궁금해", "", "2019-12-31", "published", "2018-01-01", "2018-12-31", {}, "한 사고에 보고서가 여러 건인 경우 보고서 수와 사고 수가 다름"),
 ("fx-b07", "2020년 하반기에 발생한 철도사고 뭐뭐 있었어?", "", "2022-12-31", "accident", "2020-07-01", "2020-12-31", {}, "반기+발생일 기준"),
 ("fx-b08", "2021년 3분기에 난 사고 정리해줘", "", "2023-01-01", "accident", "2021-07-01", "2021-09-30", {}, "분기+발생일 기준"),
 ("fx-b09", "2022년 하반기에 발생한 화재 사고 있었나?", "", "2024-01-01", "accident", "2022-07-01", "2022-12-31", {"accident_type": "화재"}, "정답 0건"),
 ("fx-b10", "경부선에서 2024년에 난 사고 몇 건이야? 고속선 말고 일반 경부선만", "", "2026-12-06", "accident", "2024-01-01", "2024-12-31", {"line": "경부선"}, "노선 필터(경부고속선 제외)"),
 ("fx-b11", "2014년 1분기에 공개된 보고서 목록", "", "2015-01-01", "published", "2014-01-01", "2014-03-31", {}, "분기+공개일 기준"),
 ("fx-b12", "작년 4분기에 나온 사고조사 보고서 있어?", "", "2026-03-01", "published", "2025-10-01", "2025-12-31", {}, "상대 분기+공개일 기준"),
 ("fx-b13", "2023년 하반기에 공개된 보고서 중에 화물열차 사고 건 있어?", "", "2024-06-30", "published", "2023-07-01", "2023-12-31", {"freight": "True"}, "정답 0건"),
 ("fx-b14", "2016년 상반기에 난 탈선 사고 몇 건인지 알려줘", "", "2018-12-31", "accident", "2016-01-01", "2016-06-30", {"accident_type": "탈선"}, "반기+유형 필터, 발생일 기준"),
 ("fx-b15", "2024년 9월에 발생한 사고 뭐 있었지?", "", "2025-12-31", "accident", "2024-09-01", "2024-09-30", {}, "단일 월+발생일 기준"),
]

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = load()
    out = []
    for iid, q, ctx, as_of, basis, f, t, flt, why in ITEMS:
        assert t <= as_of or basis == "accident"
        inc, reps = compute(rows, basis, f, t, flt, as_of)
        out.append({"id": iid, "kind": "set", "question": q, "context": ctx, "as_of": as_of,
                    "date_basis": basis, "date_from": f, "date_to": t, "filters": flt,
                    "expected_incidents": inc, "expected_reports": reps, "why": why})
    for o in out:
        print(json.dumps(o, ensure_ascii=False))

if __name__ == "__main__":
    main()
