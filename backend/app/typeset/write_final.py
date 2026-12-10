"""최종 테스트 질문 100개(2026-12-10). 일반 RAG가 약한 네 유형마다 25개.

예전 최종 비교(21문항)·유형별 평가(40 + 18 + 16)는 표본이 작아 한두 문항으로 점수가 크게 흔들렸다. 유형마다 25개로 늘린다.

- 유형 정의·작성 규칙은 write.py와 같다(작성자는 스키마·코드를 모르고 표 모양 자료만 본다).
- 작성자: Codex CLI gpt-6.1-terra(질문 수가 늘어 sol 대신 terra). 유형마다 5개씩 5번 차례로 부른다. 뒤 묶음은 앞 묶음과
  예전 질문(v1·new·new2·new3)을 보고 그 사고·문서를 피한다. 네 유형은 동시에 돈다.
- 정답 확인: 같은 모델을 따로 불러 같은 자료로 정답을 다시 쓰고(cross.one), 질문이 묻는 핵심(건수·대상 집합·순위·결론)이
  어긋난 질문은 뺀다(write_new.JUDGE_CORE). 사람·Claude가 정답을 손대지 않는다.
  2026-12-10 실제 실행: 100개는 다 썼지만 정답 대조 중 Codex 한도에 걸려 16개(①)만 대조했다(16개 모두 일치).
  사용자 결정으로 나머지는 대조 없이 쓴다(--no-cross). 대조에서 어긋난 질문만 빼고, 대조하지 못한 질문은 남긴다.
  틀린 정답은 탈락 문항 분석 때 걸러 고친다.
- 출력: evaluation/typeset/raw_final/, evaluation/datasets/rail_typeset_final.jsonl (split "final", 번호 fmh-01 등)

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.write_final
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from . import cross
from .finalize import OUT as OLD
from .write import AS_OF, MATERIALS, SYSTEM, TYPES, WRITER_VERSION, check, parse
from .write_new import JUDGE_CORE, PREFIX

WRITER_MODEL = "gpt-6.1-terra"
RAW = ROOT / "evaluation/typeset/raw_final"
OUT = ROOT / "evaluation/datasets/rail_typeset_final.jsonl"
PER_TYPE, BATCH = 25, 5
SEEN = [OLD] + [ROOT / f"evaluation/datasets/rail_typeset_{n}.jsonl" for n in ("new", "new2", "new3")]


def _prompt(kind: str, used: list[str]) -> str:
    _, _, files, rule = TYPES[kind]
    rule = rule.replace("질문 10개", f"질문 {BATCH}개").replace("10개 중", f"{BATCH}개 중")
    body = "\n\n".join(f"===== 자료: {f} =====\n{(MATERIALS / f).read_text(encoding='utf-8')}" for f in files)
    seen = "\n".join(f"- {q}" for q in used)
    return (f"{body}\n\n===== 이미 쓴 질문(이 질문들이 다룬 사고·문서는 되도록 쓰지 않고, 비슷한 질문을 다시 쓰지 않는다) =====\n{seen}\n\n"
            f"===== 작성 요청 =====\n{rule.strip()}\n\n정확히 {BATCH}개를 쓴다.")


def write_type(kind: str, gen: CodexGenerator, old: list[str]) -> list[dict]:
    items: list[dict] = []
    for b in range(PER_TYPE // BATCH):
        path = RAW / f"{kind}_{b + 1}.json"
        if path.exists():
            got = json.loads(path.read_text(encoding="utf-8"))["items"]
        else:
            r = gen(SYSTEM, _prompt(kind, old + [x["question"] for x in items]))
            try:
                got = [x for x in parse(r.text) if x.get("type") == kind][:BATCH]
            except (ValueError, json.JSONDecodeError):
                got = []
            errs = [e for e in check(got, ()) if "개(10개" not in e]
            write_text_atomic(path, json.dumps({"writer": f"{WRITER_MODEL} (Codex CLI)", "version": WRITER_VERSION,
                                                "errors": errs, "items": got, "raw": r.text}, ensure_ascii=False, indent=1))
            print(f"{kind} {b + 1}: {len(got)}개, 검사 {errs or '통과'}", flush=True)
        items += got
    return items


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-cross", action="store_true", help="정답 대조를 더 부르지 않고, 대조 못 한 질문도 남긴다")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    old = [json.loads(l) for p in SEEN if p.exists() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    gen = CodexGenerator(WRITER_MODEL, "high", timeout=3600)
    kinds = list(PREFIX)
    with ThreadPoolExecutor(4) as pool:
        written = dict(zip(kinds, pool.map(
            lambda k: write_type(k, gen, [r["question"] for r in old if r["type"] == k]), kinds)))
    # 정답 대조: 같은 자료로 정답을 따로 쓰고 핵심이 맞는 질문만 남긴다
    cgen = CodexGenerator(cross.MODEL, "medium", timeout=1800)
    checked_path = RAW / "cross.json"
    checked = json.loads(checked_path.read_text(encoding="utf-8")) if checked_path.exists() else {}
    jobs = [] if args.no_cross else [(k, i, x) for k in kinds for i, x in enumerate(written[k]) if f"{k}/{i}" not in checked]

    def check_one(job):
        k, i, x = job
        try:
            c = cross.one(cgen, k, x)
            msg = "\n".join([f"[질문] {c['question']}", "", "[A]", c["a"], "", "[B]", c["b"], f"항목: {c.get('b_items')}"])
            c["core"] = cross._json(cgen(JUDGE_CORE, msg).text)
        except Exception as e:   # 한 질문의 대조 실패로 전체를 멈추지 않는다(그 질문은 빠진다)
            c = {"question": x["question"], "error": f"{type(e).__name__}: {e}"[:300]}
        return f"{k}/{i}", c

    with ThreadPoolExecutor(8) as pool:
        for n, (key, c) in enumerate(pool.map(check_one, jobs), 1):
            checked[key] = c
            if n % 10 == 0:
                write_text_atomic(checked_path, json.dumps(checked, ensure_ascii=False, indent=1))
    write_text_atomic(checked_path, json.dumps(checked, ensure_ascii=False, indent=1))
    rows = []
    for k in kinds:
        n = 0
        for i, x in enumerate(written[k]):
            c = checked.get(f"{k}/{i}", {})
            unchecked = args.no_cross and "core" not in c
            if not unchecked and not c.get("core", {}).get("agree"):
                print(f"  뺌 {k}/{i}: {c.get('core', {}).get('conflict') or c.get('error')}")
                continue
            n += 1
            rows.append({"id": f"f{PREFIX[k]}-{n:02d}", "type": k, "split": "final", "as_of": AS_OF,
                         "situation": x["situation"], "context": x["context"], "question": x["question"],
                         "answer": x["answer"], "answer_items": x["answer_items"], "count": x.get("count"),
                         "answerability": x["answerability"],
                         "expected_behavior": "answer" if x["answerability"] == "A" else "partial_answer",
                         "notes": x["basis"], "fatal": x["fatal"], "follows": None,
                         "writer": f"{WRITER_MODEL} ({WRITER_VERSION}, 최종 테스트)",
                         "cross_checked": not unchecked})
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for k in kinds:
        print(k, sum(r["type"] == k for r in rows), "개 남음")
    print(f"저장: {OUT} ({len(rows)}개)")


if __name__ == "__main__":
    main()
