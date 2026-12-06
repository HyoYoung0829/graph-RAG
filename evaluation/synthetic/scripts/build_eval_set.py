"""실제+합성 기준 정답을 평가 세트로 기록한다.

사용: python evaluation/synthetic/scripts/build_eval_set.py
입력: evaluation/datasets/rail_scenario_final.jsonl (실제만 기준, 고정), v0/answers.jsonl (정답 초안),
      v0/revised/<질문 ID>.json (검수 뒤 다시 쓴 정답), v0/review.json (사람 판정), v0/checks/05_crosscheck.json (AI 대조)
출력: evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl

질문, 기준일, 치명적 오류 같은 필드는 실제만 기준 세트에서 그대로 가져온다. 정답과 근거만 바꾼다.
- 정답: revised가 있으면 그것, 없으면 answers.jsonl
- 근거: 실제 보고서 쪽은 evidence, 합성 문서 ID는 synthetic_evidence, 보고서 목록표 같은 파일은 evidence_files로 나눈다
- revised에 keeps_review가 있으면 근거만 바꾼 것이라 사람 판정을 그대로 둔다
- 실제만 기준의 정답·답 방식은 real_only에 남긴다
- review.status: 이 정답을 누가 확인했는지. 문장별 "서류에 있음" 표시는 믿지 않기로 해서 쓰지 않는다
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
BEHAVIOR = {"A": "answer", "B": "partial_answer_state_gap", "C": "abstain_suggest", "D": "evidence_no_assertion"}

# 합성 문서가 들어와 답 방식이 바뀐 질문. 나머지는 실제만 기준과 같다.
ANSWERABILITY = {
    "s2-5": ("B", "사양서는 없지만 탈선감지장치 장착 여부라는 차이는 합성 정비 기록으로 확인된다."),
    "s3-5": ("A", "질문 의도를 '2분기에 공개된 보고서의 권고'로 읽으면 합성 후속 문서로 권고별 상태를 답할 수 있다."),
}


def status(revised, human, ai):
    if revised:
        return "AI 수정, 사람 확인 전"
    if human == "그대로 씀" and ai == "fix":
        return "사람·AI 판정 다름"
    if human == "그대로 씀":
        return "사람 확인"
    return "AI만 확인"


def main():
    finals = [json.loads(l) for l in open(ROOT / "evaluation/datasets/rail_scenario_final.jsonl", encoding="utf-8") if l.strip()]
    drafts = {r["id"]: r for r in map(json.loads, open(V0 / "answers.jsonl", encoding="utf-8"))}
    human = {r["id"]: r for r in json.load(open(V0 / "review.json", encoding="utf-8"))["items"]}
    ai = json.load(open(V0 / "checks/05_crosscheck.json", encoding="utf-8"))["items"]
    ai = ai if isinstance(ai, dict) else {c["id"]: c for c in ai}

    out = []
    for q in finals:
        qid = q["id"]
        path = V0 / f"revised/{qid}.json"
        src = json.load(open(path, encoding="utf-8")) if path.exists() else drafts[qid]
        ev = src["evidence"]
        grade, why = ANSWERABILITY.get(qid, (q["answerability"], None))
        h = human.get(qid, {})
        row = {k: q[k] for k in q if k not in ("answer", "evidence", "answerability", "expected_behavior", "corpus_id")}
        row.update({
            "answerability": grade,
            "expected_behavior": BEHAVIOR[grade],
            "answer": src["answer"],
            "evidence": [e for e in ev if isinstance(e, dict)],
            "synthetic_evidence": [e for e in ev if isinstance(e, str)],
            "evidence_files": src.get("evidence_files", []),
            "uncertain_links": src.get("uncertain_links", []),
            "corpus_id": q["corpus_id"],
            "synthetic_set": "synthetic-v0",
            "real_only": {"answer": q["answer"], "answerability": q["answerability"], "expected_behavior": q["expected_behavior"]},
            "review": {
                "status": status(path.exists() and not src.get("keeps_review"), h.get("verdict"), ai[qid]["level"]),
                "human_verdict": h.get("verdict"),
                "human_note": h.get("note") or None,
                "ai_crosscheck": ai[qid]["level"],
                "answer_source": f"revised/{qid}.json" if path.exists() else "answers.jsonl",
            },
        })
        if "rec_status" in src:
            row["rec_status"] = src["rec_status"]
        if src.get("change"):
            row["review"]["change"] = src["change"]
        if why:
            row["answerability_change"] = why
        out.append(row)

    dest = ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl"
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        for row in out:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    counts = {}
    for row in out:
        counts[row["review"]["status"]] = counts.get(row["review"]["status"], 0) + 1
    print(f"{len(out)}개 → {dest.relative_to(ROOT)}", counts)


if __name__ == "__main__":
    main()
