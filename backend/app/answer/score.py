"""답변 기준선 채점 집계. 기계 검사와 채점자 판정(판정 파일)을 합쳐 검색 방식별 점수를 낸다.

실행 (저장소 루트):
    python backend/app/answer/score.py evaluation/results/answers_final_{날짜}.jsonl

판정 파일: 같은 이름에 _judged.json. {"judge": ..., "items": {"{방식}/{질문 ID}": {"correct": "correct|partial|wrong",
"fatal": [치명적 오류 이름], "note": ...}}}. 판정은 답을 쓴 모델과 다른 모델이 한다.

기계 검사
- 형식: action이 answer·clarify이고, answer면 "답:"과 "근거:"가 있는가
- 대화 처리: 규칙(clarify·carry_over·answer_directly)대로 첫 응답에서 되묻거나 답했는가
- 인용: 답이 인용한 근거 조각이 받은 후보 안에 있는가(형식상 항상 그렇다), 인용이 있는가

점수
- 정답: correct 1, partial 0.5, wrong 0. 치명적 오류가 하나라도 있으면 0.
- 대화 처리 위반은 따로 센다. 되물어야 하는데 답하면 wrong으로 본다(판정 파일에서도 그렇게 적는다).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

GRADE = {"A": "답", "B": "일부 답", "C": "보류", "D": "단정 금지"}


def load(path: Path):
    lines = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return lines[0]["config"], lines[1:]


def mechanical(r: dict) -> dict:
    first, last = r["turns"][0], r["turns"][-1]
    fmt = last["action"] in ("answer", "clarify") and (
        last["action"] == "clarify" or ("답:" in last["text"] and "근거:" in last["text"]))
    want = r["expected_dialogue"]
    if want == "clarify":
        dialogue = "ok" if first["action"] == "clarify" else "되묻지 않음"
    else:
        dialogue = "ok" if first["action"] == "answer" else (
            "불필요한 되묻기" if first["action"] == "clarify" else "형식 깨짐")
    return {"format": fmt, "dialogue": dialogue, "cited": len(last["cited"])}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1])
    config, rows = load(path)
    judged_path = path.with_name(path.stem + "_judged.json")
    judged = json.loads(judged_path.read_text(encoding="utf-8"))["items"] if judged_path.exists() else {}
    final = {json.loads(l)["id"]: json.loads(l) for l in
             (Path(__file__).resolve().parents[3] / "evaluation/datasets/rail_scenario_final.jsonl")
             .read_text(encoding="utf-8").splitlines() if l.strip()}

    table = defaultdict(lambda: defaultdict(list))
    issues = defaultdict(lambda: defaultdict(int))
    for r in rows:
        m = mechanical(r)
        j = judged.get(f"{r['method']}/{r['id']}")
        grade = final[r["id"]]["answerability"]
        if j:
            s = 0.0 if j["fatal"] else {"correct": 1.0, "partial": 0.5, "wrong": 0.0}[j["correct"]]
            table[r["method"]][grade].append(s)
            table[r["method"]]["전체"].append(s)
            if j["fatal"]:
                issues[r["method"]]["치명적 오류"] += 1
        if not m["format"]:
            issues[r["method"]]["형식 깨짐"] += 1
        if m["dialogue"] != "ok":
            issues[r["method"]][m["dialogue"]] += 1

    methods = config["methods"]
    print(f"답 쓰기: {config['generator']} {config['model']} ({config['effort']}), 프롬프트 {config['prompt_version']}\n")
    print("| 답 방식 | " + " | ".join(methods) + " |")
    print("|---|" + "---|" * len(methods))
    for g in ["A", "B", "C", "D", "전체"]:
        cells = []
        for meth in methods:
            v = table[meth][g]
            cells.append(f"{sum(v):g}/{len(v)}" if v else "-")
        print(f"| {GRADE.get(g, g)}({g}) | " if g != "전체" else "| 전체 | ", end="")
        print(" | ".join(cells) + " |")
    print()
    for meth in methods:
        print(f"{meth}: " + (", ".join(f"{k} {v}" for k, v in issues[meth].items()) or "문제 없음"))


if __name__ == "__main__":
    main()
