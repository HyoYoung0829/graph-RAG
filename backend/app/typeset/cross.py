"""①② 정답 독립 대조(2026-12-08). 작성자(gpt-6.2-sol)와 다른 모델(Codex gpt-6.1-terra)이 같은 자료로 정답을 따로 쓰고,
다시 두 정답을 견줘 어긋난 점만 뽑는다. 어긋난 것은 사람(또는 Claude)이 자료를 보고 정답·질문을 고친다.

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.cross
출력: evaluation/typeset/cross/{multihop,global}.json
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from .materials import OUT as MATERIALS
from .write import AS_OF, RAW, TYPES

MODEL = "gpt-6.1-terra"
OUT = ROOT / "evaluation/typeset/cross"

ANSWER_SYSTEM = f"""너는 철도 안전 부서 직원이다. 주어진 자료만 보고 질문에 답한다. 오늘은 {AS_OF}이다.
자료에 없는 것은 쓰지 않고, 확인되지 않는 부분은 그렇다고 적는다. 핵심 사실을 빠짐없이 짧게 쓴다.
출력: JSON 하나. {{"answer": "...", "answer_items": ["사고·권고·문서·사람을 자료에 적힌 그대로"]}}"""

COMPARE_SYSTEM = """두 사람이 같은 자료로 같은 질문에 쓴 정답 A와 B를 견준다. 표현 차이는 무시하고 사실의 차이만 본다.
출력: JSON 하나. {"agree": true|false, "differences": ["A에만 있는 사실·B에만 있는 사실·서로 다른 수나 대상을 한 줄씩"],
"likely_cause": "질문이 모호함 | 한쪽이 자료를 잘못 읽음 | 범위·기준 차이 | 없음"}"""


def _json(text: str) -> dict:
    obj, _ = json.JSONDecoder().raw_decode(text[text.find("{"):])
    return obj


def one(gen: CodexGenerator, kind: str, x: dict) -> dict:
    files = TYPES[kind][2]
    body = "\n\n".join(f"===== 자료: {f} =====\n{(MATERIALS / f).read_text(encoding='utf-8')}" for f in files)
    b = _json(gen(ANSWER_SYSTEM, f"{body}\n\n===== 질문 =====\n[상황] {x['context']}\n[질문] {x['question']}").text)
    cmp = _json(gen(COMPARE_SYSTEM, f"[질문] {x['question']}\n\n[A]\n{x['answer']}\n항목: {x['answer_items']}\n\n"
                                    f"[B]\n{b['answer']}\n항목: {b.get('answer_items')}").text)
    return {"question": x["question"], "a": x["answer"], "b": b["answer"], "b_items": b.get("answer_items"), **cmp}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    gen = CodexGenerator(MODEL, "medium", timeout=1800)
    OUT.mkdir(parents=True, exist_ok=True)
    for kind in ("multihop", "global"):
        items = [x for x in json.loads((RAW / f"{kind}.json").read_text(encoding="utf-8"))["items"] if x["type"] == kind]
        with ThreadPoolExecutor(4) as pool:
            res = list(pool.map(lambda x: one(gen, kind, x), items))
        write_text_atomic(OUT / f"{kind}.json", json.dumps({"model": f"{MODEL} (Codex CLI)", "items": res}, ensure_ascii=False, indent=1))
        print(f"{kind}: 같음 {sum(r['agree'] for r in res)}/{len(res)}", flush=True)


if __name__ == "__main__":
    main()
