"""05 정답 응답을 기계적으로 검사한다. 내용이 맞는지는 사람이 검수한다.

사용: python evaluation/synthetic/scripts/check_answers.py
입력: evaluation/synthetic/v0/responses/05_answer/answers.txt
출력: evaluation/synthetic/v0/answers.jsonl (검사를 통과한 줄), 검사 결과는 표준 출력과 checks/05_answer.json

검사:
- 질문 21개가 빠짐없이 한 줄씩 있고, 필요한 키가 있는가
- 근거로 든 합성 문서 ID가 실제로 있는가 (지어낸 문서 ID)
- 근거로 든 합성 문서가 질문의 기준일(as_of) 이후에 작성되지 않았는가
- 근거 속 실제 보고서 ID가 원본 158건에 있는가
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
KEYS = ["id", "changed", "answer", "evidence", "uncertain_links", "reason"]
DOC_ID = re.compile(r"\b\d{6}-[\d.]+-\d{2}-[a-z]+\b")
BOARD_ID = re.compile(r"(?<![\d-])(\d{6})(?![\d-])")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    qs = {q["id"]: q for q in map(json.loads, open(ROOT / "evaluation/datasets/rail_scenario_final.jsonl", encoding="utf-8"))}
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))
    dates = {d["doc_id"]: d["date"] for c in cfg["chains"] for d in c["docs"] if not d.get("skipped")}
    boards = {r["board_id"] for r in csv.DictReader(open(ROOT / "data/reference/report_metadata.csv", encoding="utf-8-sig"))}

    errors, warnings, rows = [], [], {}
    for n, line in enumerate((V0 / "responses/05_answer/answers.txt").read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip().strip("`").strip()
        if not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"{n}번째 줄: JSON이 아님 ({e})")
            continue
        qid = row.get("id")
        if qid not in qs:
            errors.append(f"{n}번째 줄: 없는 질문 ID {qid}")
            continue
        if qid in rows:
            errors.append(f"{qid}: 두 번 나옴")
        missing = [k for k in KEYS if k not in row]
        if missing:
            errors.append(f"{qid}: 키 없음 {missing}")
        rows[qid] = row
        text = json.dumps(row.get("evidence", []), ensure_ascii=False)
        for d in sorted(set(DOC_ID.findall(text))):
            if d not in dates:
                errors.append(f"{qid}: 없는 합성 문서 ID {d}")
            elif dates[d] > qs[qid]["as_of"]:
                errors.append(f"{qid}: 기준일 {qs[qid]['as_of']} 뒤의 문서 {d}({dates[d]})를 근거로 씀")
        for b in sorted(set(BOARD_ID.findall(DOC_ID.sub("", text)))):
            if b not in boards:
                errors.append(f"{qid}: 원본에 없는 보고서 ID {b}")
        if row.get("changed") and not str(row.get("reason", "")).strip():
            warnings.append(f"{qid}: changed인데 바뀐 이유가 없음")
    for qid in qs:
        if qid not in rows:
            errors.append(f"{qid}: 응답에 없음")

    changed = [q for q, r in rows.items() if r.get("changed")]
    print(f"질문 {len(qs)}개 중 응답 {len(rows)}개, 정답이 바뀐 질문 {len(changed)}개: {changed}")
    for e in errors:
        print("오류:", e)
    for w in warnings:
        print("경고:", w)
    (V0 / "checks").mkdir(exist_ok=True)
    json.dump({"errors": errors, "warnings": warnings, "changed": changed}, open(V0 / "checks/05_answer.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(V0 / "answers.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for qid in qs:
            if qid in rows:
                f.write(json.dumps(rows[qid], ensure_ascii=False) + "\n")
    print(f"→ {(V0 / 'answers.jsonl').relative_to(ROOT)}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
