"""Text2Cypher 채점. 실행 성공과 결과 일치를 따로 센다.

질문마다 나누는 상태
- 실행 실패: 쿼리 없음(모델이 답할 수 없다고 함, 형식 깨짐), 막힘(쓰기 절), 오류(문법·시간 초과)
- 실행 성공: 결과에서 정답 종류의 ID를 모아 정답 ID 집합과 비교한다.
  맞음 = exact면 같은 집합, recall이면 정답을 모두 포함. 빠진 ID와 더 나온 ID를 함께 남긴다.
기대 집합이 빈 질문(중간보고서만 공개된 시점의 원인)은 원인 ID가 하나도 없어야 맞다. 쿼리 없음도 맞음으로 본다.

틀린 이유(질문 해석이 틀림 / 그래프에 사실이 없음 / 문법)는 빠진·더 나온 ID와 쿼리를 보고 따로 판정해 기록한다.

실행 (저장소 루트):
    cd backend && uv run python -m app.text2cypher.score evaluation/results/t2c_t2c-v1_dev.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .gold import GOLD, ids_in


def score(pred_path: Path) -> tuple[list[dict], dict]:
    gold = {json.loads(l)["id"]: json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()}
    preds = [json.loads(l) for l in pred_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = []
    for p in sorted(preds, key=lambda x: list(gold).index(x["id"])):
        g = gold[p["id"]]
        want = set(g["expected_ids"])
        got = ids_in(p["rows"], g["kind"]) if p["status"] == "ok" else set()
        ran = p["status"] == "ok"
        if not want:
            correct = not got and p["status"] in ("ok", "no_query")
        elif g["match"] == "exact":
            correct = ran and got == want
        else:
            correct = ran and want <= got
        rows.append({"id": p["id"], "status": p["status"], "correct": correct, "kind": g["kind"], "match": g["match"],
                     "expected": len(want), "got": len(got), "missing": sorted(want - got), "extra": sorted(got - want),
                     "interpretation": p.get("interpretation", ""), "error": p.get("error", "")})
    n = len(rows)
    summary = {"n": n, "executed": sum(r["status"] == "ok" for r in rows), "correct": sum(r["correct"] for r in rows),
               "no_query": sum(r["status"] == "no_query" for r in rows),
               "errors": sum(r["status"] in ("error", "blocked") for r in rows)}
    return rows, summary


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1])
    rows, s = score(path)
    print(f"{path.name}: 질문 {s['n']} · 실행 성공 {s['executed']} · 맞음 {s['correct']} · 쿼리 없음 {s['no_query']} · 오류 {s['errors']}")
    for r in rows:
        mark = "O" if r["correct"] else "X"
        extra = f" 빠짐 {r['missing'][:5]} 더 나옴 {r['extra'][:5]}" if not r["correct"] else ""
        print(f"  {mark} {r['id']:18} {r['status']:8} 기대 {r['expected']:3} 결과 {r['got']:3}{extra}"
              + (f" | {r['error'][:120]}" if r["error"] else ""))


if __name__ == "__main__":
    main()
