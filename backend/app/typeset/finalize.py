"""유형별 평가 질문 확정(2026-12-08). raw(작성자 출력) + 정답 고침(fixes.json)을 합쳐 질문 ID를 붙이고
유형마다 시드 고정 무작위로 개선용 6 · 봉인용 4로 나눈다. 시스템을 돌리기 전에 한 번만 실행한다.

출력: evaluation/datasets/rail_typeset_v1.jsonl (answer/judge.py가 읽는 정답 행 모양 + type·split·context)

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.finalize
"""
from __future__ import annotations

import json
import random
import sys

from ..ingest.config import ROOT
from .write import AS_OF, RAW, WRITER_MODEL, WRITER_VERSION

OUT = ROOT / "evaluation/datasets/rail_typeset_v1.jsonl"
FIXES = ROOT / "evaluation/typeset/fixes.json"
SPLIT_SEED = 1208
PREFIX = {"multihop": "mh", "global": "gl", "aggregate": "ag", "constraint": "cn"}
DEV_PER_TYPE = 6


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    items = []
    for f in ("multihop", "global", "aggregate"):
        items += json.loads((RAW / f"{f}.json").read_text(encoding="utf-8"))["items"]
    fixes = json.loads(FIXES.read_text(encoding="utf-8")) if FIXES.exists() else {}
    rows = []
    for kind, pre in PREFIX.items():
        group = [x for x in items if x["type"] == kind]
        ids = [f"{pre}-{n:02d}" for n in range(1, len(group) + 1)]
        dev = set(random.Random(f"{SPLIT_SEED}-{kind}").sample(ids, DEV_PER_TYPE))
        for qid, x in zip(ids, group):
            x = {**x, **fixes.get(qid, {}).get("set", {})}
            rows.append({"id": qid, "type": kind, "split": "dev" if qid in dev else "test", "as_of": AS_OF,
                         "situation": x["situation"], "context": x["context"], "question": x["question"],
                         "answer": x["answer"], "answer_items": x["answer_items"], "count": x.get("count"),
                         "answerability": x["answerability"],
                         "expected_behavior": "answer" if x["answerability"] == "A" else "partial_answer",
                         "notes": x["basis"] + (f" / 정답 고침: {fixes[qid]['why']}" if qid in fixes else ""),
                         "fatal": x["fatal"], "follows": None,
                         "writer": f"{WRITER_MODEL} ({WRITER_VERSION})"})
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for kind in PREFIX:
        print(kind, "개선용", sorted(r["id"] for r in rows if r["type"] == kind and r["split"] == "dev"))
    print(f"저장: {OUT} ({len(rows)}개)")


if __name__ == "__main__":
    main()
