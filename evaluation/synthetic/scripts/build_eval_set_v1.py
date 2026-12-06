"""실제 + 합성 v0 + v1 평가 세트를 만든다.

입력: evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl (실제+v0 정답), evaluation/synthetic/v1/answers.jsonl
(v1 조직 문서까지 읽고 다시 쓴 정답, changed=true인 질문만 바뀐다).
v1 정답은 평가 대상 시스템의 코드·결과·생성 설정을 읽지 못하게 한 Claude Opus 5.5 서브에이전트가 썼다(2026-12-06).
사람 검수 전이다.

출력: evaluation/datasets/rail_scenario_final_synthetic_v1.jsonl
실행: python evaluation/synthetic/scripts/build_eval_set_v1.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main():
    v0 = [json.loads(l) for l in (ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl")
          .read_text(encoding="utf-8").splitlines() if l.strip()]
    v1 = {json.loads(l)["id"]: json.loads(l) for l in (ROOT / "evaluation/synthetic/v1/answers.jsonl")
          .read_text(encoding="utf-8").splitlines() if l.strip()}
    out, changed = [], []
    for row in v0:
        row = dict(row, synthetic_set="v0+v1")
        a = v1[row["id"]]
        if a["changed"]:
            changed.append(row["id"])
            row["v0_answer"] = row["answer"]
            row.update(answer=a["answer"], synthetic_evidence=a["synthetic_evidence"],
                       uncertain_links=a.get("uncertain", []),
                       review={"status": "AI 작성, 사람 확인 전", "human_verdict": None, "human_note": None,
                               "ai_crosscheck": None, "answer_source": "v1/answers.jsonl"})
        out.append(row)
    dest = ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v1.jsonl"
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print(f"{dest.name}: {len(out)}개, v1로 바뀐 질문 {changed}")


if __name__ == "__main__":
    main()
