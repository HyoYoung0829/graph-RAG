"""옛 개발용 24문항 회귀 확인(2026-12-08). 유형별 평가 개선이 예전 질문을 망치지 않았는지 본다(멈출 기준 3).

기준선(answer_v5_check_dev.jsonl)과 새 결과(audit_dev 출력)의 답을 질문마다 섞어, 답을 쓴 모델(gpt-6-luna)과 다른
gpt-6.1-terra(Codex CLI)가 하나씩 따로 채점한다. 채점자는 질문·기준 답·must_not·답 글만 받고 어느 판인지 모른다.

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.olddev_judge evaluation/results/typeset_fix_old_dev.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT

MODEL = "gpt-6.1-terra"
DATA = ROOT / "evaluation/datasets/verify_dev_written.jsonl"
BASE = ROOT / "evaluation/results/answer_v5_check_dev.jsonl"
POINT = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}

SYSTEM = """너는 철도 안전 질의응답 채점자다. 질문, 기준 답, 해서는 안 되는 것(must_not), 시스템 답을 받는다.
기준 답의 핵심 사실을 맞게 말했으면 correct, 일부만 맞거나 빠졌으면 partial, 틀렸거나 핵심을 못 답했으면 wrong.
must_not에 적힌 것을 답이 했으면 fatal은 true다. 표현 차이는 보지 않는다.
출력: JSON 하나. {"correct": "correct|partial|wrong", "fatal": true|false, "note": "한두 문장 이유"}"""


def _json(text: str) -> dict:
    obj, _ = json.JSONDecoder().raw_decode(text[text.find("{"):])
    return obj


def _answers(path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = (r.get("response") or {}).get("text") or f"(오류: {r.get('error_type')})"
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("new")
    args = ap.parse_args()
    new_path = ROOT / args.new
    gold = {r["id"]: r for r in map(json.loads, DATA.read_text(encoding="utf-8").splitlines()) if r}
    sides = {"base": _answers(BASE), "new": _answers(new_path)}
    jobs = [(side, qid) for qid in gold for side in sides if qid in sides[side]]
    random.Random(1208).shuffle(jobs)
    gen = CodexGenerator(MODEL, "medium", timeout=900)

    def one(job):
        side, qid = job
        g = gold[qid]
        msg = (f"[기준일] {g['as_of']}\n[상황] {g.get('context', '')}\n[질문] {g['question']}\n\n[기준 답]\n{g['reference_answer']}\n\n"
               f"[must_not]\n{g['must_not']}\n\n[시스템 답]\n{sides[side][qid]}")
        return job, _json(gen(SYSTEM, msg).text)

    with ThreadPoolExecutor(4) as pool:
        res = list(pool.map(one, jobs))
    items = {f"{side}/{qid}": v for (side, qid), v in res}
    out = new_path.with_name(f"{new_path.stem}_olddev_terra_judged.json")
    write_text_atomic(out, json.dumps({"model": f"{MODEL} (Codex CLI)", "base": BASE.name, "items": items},
                                      ensure_ascii=False, indent=1))
    for side in sides:
        vs = [items[f"{side}/{q}"] for q in gold if f"{side}/{q}" in items]
        score = sum(0.0 if v["fatal"] else POINT.get(v["correct"], 0.0) for v in vs)
        fatal = [q for q in gold if items.get(f"{side}/{q}", {}).get("fatal")]
        print(f"{side}: {score:.1f}/{len(vs)} 치명 {len(fatal)} {fatal}")
    print("문항별 차이:")
    for q in gold:
        a, b = items.get(f"base/{q}"), items.get(f"new/{q}")
        if a and b and (a["correct"], a["fatal"]) != (b["correct"], b["fatal"]):
            print(f"  {q}: base {a['correct']}{' 치명' if a['fatal'] else ''} → new {b['correct']}{' 치명' if b['fatal'] else ''} | {b['note']}")
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
