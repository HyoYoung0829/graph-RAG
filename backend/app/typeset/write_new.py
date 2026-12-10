"""유형별 평가 확인용 새 질문(2026-12-08). 기존 40문항을 보며 고친 뒤, 고치는 동안 보지 않은 질문으로 효과를 잰다.

- 작성자·규칙은 write.py와 같다(gpt-6.2-sol, 스키마 모름, 표 모양 자료만). 유형마다 5개, 기존 40문항에 쓴 사고는 피한다.
- 정답 확인: 다른 모델(gpt-6.1-terra, Codex)이 같은 자료로 정답을 따로 쓰고 두 정답을 견준다(cross.py와 같은 방법).
  어긋난 질문은 고치지 않고 뺀다. 사람·Claude가 정답을 손대지 않는다.
- 출력: evaluation/typeset/raw_new/, evaluation/datasets/rail_typeset_new.jsonl (split "new")
- 3회차(2026-12-09, `--round 3 --subagent`): 2회차 질문을 보며 여러 단계 연결을 고친 뒤, 다시 처음 보는 질문으로 잰다.
  API를 쓰지 않아 작성·정답 대조를 Claude 서브에이전트가 한다(작성자와 대조자는 서로 다른 작업자). 번호 ymh-01 등.
- 2회차(2026-12-09, `--round 2`): 1회차 18문항의 남은 실패를 고친 뒤 다시 보지 않은 질문으로 잰다. 40문항과 1회차 질문을
  모두 피한다. 출력: raw_new2/, rail_typeset_new2.jsonl (split "new2", 번호 xmh-01 등)

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.write_new [--round 2]
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator, OpenAIGenerator, QueueGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from . import cross
from .finalize import OUT as OLD
from .write import AS_OF, MATERIALS, SYSTEM, TYPES, WRITER_MODEL, WRITER_VERSION, check, parse

RAW = ROOT / "evaluation/typeset/raw_new"
OUT = ROOT / "evaluation/datasets/rail_typeset_new.jsonl"
ROUNDS = {1: (RAW, OUT, "n", "new"),
          2: (ROOT / "evaluation/typeset/raw_new2", ROOT / "evaluation/datasets/rail_typeset_new2.jsonl", "x", "new2"),
          3: (ROOT / "evaluation/typeset/raw_new3", ROOT / "evaluation/datasets/rail_typeset_new3.jsonl", "y", "new3")}
PER_TYPE = 5
# cross.py의 비교는 한쪽에만 있는 세부·번호도 어긋남으로 셌다(20개 중 13개를 뺌). 확인용은 질문이 묻는 핵심이 어긋날 때만 뺀다.
JUDGE_CORE = """두 사람이 같은 자료로 같은 질문에 쓴 정답 A와 B를 견준다. 질문이 묻는 핵심만 본다.
핵심: 질문이 물은 건수, 고른 대상(사고·권고·기관·문서)의 집합, 순위·최다 항목, 예/아니오 결론, 질문이 직접 물은 수치.
한쪽에만 있는 덧붙인 설명·사례·번호·날짜는 핵심이 아니다. 핵심이 서로 맞지 않을 때만 agree를 false로 한다.
출력: JSON 하나. {"agree": true|false, "conflict": "핵심에서 어긋난 것 한 줄(없으면 빈 문자열)"}"""
PREFIX = {"multihop": "mh", "global": "gl", "aggregate": "ag", "constraint": "cn"}


def _prompt(kind: str, old: list[dict]) -> str:
    _, _, files, rule = TYPES[kind]
    rule = rule.replace("질문 10개", f"질문 {PER_TYPE}개").replace("10개 중", f"{PER_TYPE}개 중")
    used = "\n".join(f"- {r['question']}" for r in old)
    body = "\n\n".join(f"===== 자료: {f} =====\n{(MATERIALS / f).read_text(encoding='utf-8')}" for f in files)
    return (f"{body}\n\n===== 이미 쓴 질문(이 질문들이 다룬 사고·문서는 쓰지 않는다) =====\n{used}\n\n"
            f"===== 작성 요청 =====\n{rule.strip()}\n\n정확히 {PER_TYPE}개를 쓴다.")


def write(kind: str, gen: CodexGenerator, old: list[dict], raw=RAW) -> list[dict]:
    path = raw / f"{kind}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["items"]
    r = gen(SYSTEM, _prompt(kind, old))
    try:
        items = [x for x in parse(r.text) if x.get("type") == kind][:PER_TYPE]
    except (ValueError, json.JSONDecodeError):
        items = []
    errs = [e for e in check(items, ()) if "개(10개" not in e]
    write_text_atomic(path, json.dumps({"writer": f"{WRITER_MODEL} (Codex CLI)", "version": WRITER_VERSION, "errors": errs,
                                        "items": items, "raw": r.text}, ensure_ascii=False, indent=1))
    print(f"{kind}: {len(items)}개, 검사 {errs or '통과'}", flush=True)
    return items


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, choices=sorted(ROUNDS), default=1)
    ap.add_argument("--cross-api", action="store_true", help="정답 대조를 Codex 대신 API(같은 모델)로. 2026-12-09부터 쓰지 않는다")
    ap.add_argument("--subagent", action="store_true",
                    help="작성·정답 대조를 Claude 서브에이전트 대기열로(작성 llm_queue_write, 대조 llm_queue_cross: 서로 다른 작업자)")
    args = ap.parse_args()
    raw, out, pre, split = ROUNDS[args.round]
    raw.mkdir(parents=True, exist_ok=True)
    used = [OLD] + [o for _, o, _, _ in ROUNDS.values() if o != out and o.exists()]
    old = [json.loads(l) for p in used for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    gen = (QueueGenerator(root=ROOT / "evaluation/llm_queue_write") if args.subagent
           else CodexGenerator(WRITER_MODEL, "high", timeout=3600))
    kinds = list(PREFIX)
    with ThreadPoolExecutor(4) as pool:
        written = dict(zip(kinds, pool.map(lambda k: write(k, gen, [r for r in old if r["type"] == k], raw), kinds)))
    # 정답 대조: 다른 모델이 따로 쓴 정답과 사실이 같은 것만 남긴다
    cross_gen = (QueueGenerator(root=ROOT / "evaluation/llm_queue_cross") if args.subagent
                 else OpenAIGenerator(cross.MODEL, "medium") if args.cross_api else CodexGenerator(cross.MODEL, "medium", timeout=1800))
    checked_path = raw / "cross.json"
    checked = json.loads(checked_path.read_text(encoding="utf-8")) if checked_path.exists() else {}
    jobs = [(k, i, x) for k in kinds for i, x in enumerate(written[k]) if f"{k}/{i}" not in checked]
    with ThreadPoolExecutor(4) as pool:
        for (k, i, _), res in zip(jobs, pool.map(lambda j: cross.one(cross_gen, j[0], j[2]), jobs)):
            checked[f"{k}/{i}"] = res
    write_text_atomic(checked_path, json.dumps(checked, ensure_ascii=False, indent=1))   # 다음 단계가 멈춰도 대조 결과는 남긴다
    core_jobs = [(key, c) for key, c in checked.items() if "core" not in c]

    def core(job):
        c = job[1]
        msg = "\n".join([f"[질문] {c['question']}", "", "[A]", c["a"], "", "[B]", c["b"], f"항목: {c.get('b_items')}"])
        return cross._json(cross_gen(JUDGE_CORE, msg).text)

    with ThreadPoolExecutor(4) as pool:
        for (key, c), res in zip(core_jobs, pool.map(core, core_jobs)):
            c["core"] = res
    write_text_atomic(checked_path, json.dumps(checked, ensure_ascii=False, indent=1))
    rows = []
    for k in kinds:
        n = 0
        for i, x in enumerate(written[k]):
            c = checked.get(f"{k}/{i}", {})
            if not c.get("core", {}).get("agree"):
                print(f"  뺌 {k}/{i}: {c.get('core', {}).get('conflict')}")
                continue
            n += 1
            rows.append({"id": f"{pre}{PREFIX[k]}-{n:02d}", "type": k, "split": split, "as_of": AS_OF,
                         "situation": x["situation"], "context": x["context"], "question": x["question"],
                         "answer": x["answer"], "answer_items": x["answer_items"], "count": x.get("count"),
                         "answerability": x["answerability"],
                         "expected_behavior": "answer" if x["answerability"] == "A" else "partial_answer",
                         "notes": x["basis"], "fatal": x["fatal"], "follows": None,
                         "writer": ("Claude 서브에이전트" if args.subagent else WRITER_MODEL) + f" ({WRITER_VERSION}, 확인용)"})
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for k in kinds:
        print(k, sum(r["type"] == k for r in rows), "개 남음")
    print(f"저장: {out} ({len(rows)}개)")


if __name__ == "__main__":
    main()
