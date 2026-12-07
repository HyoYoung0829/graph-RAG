"""답 쓰기 프롬프트 개발용 회귀: 같은 근거로 두 판(기본 answer-v2와 answer-v3)의 답을 만들어 나란히 남긴다.

질문은 8단계에서 별도 작성자가 쓴 개발용 24개(evaluation/datasets/verify_dev_written.jsonl)다. 경로는 API의 graph_auto와 같다
(라우터 → 가지 → 근거). 근거는 질문마다 한 번만 만들고 두 프롬프트에 똑같이 넣는다. 검증기는 붙이지 않는다(API 기본과 같음).
채점은 블라인드로 따로 한다. 최종 질문은 쓰지 않는다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.answer.claims_dev [--versions answer-v3,answer-v4]
출력: evaluation/results/claims_dev_<판1>_<판2>.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..graph.meta import published_dates
from ..ingest.cache import write_text_atomic
from ..ingest.stages.load import driver
from ..retrieval.evaluate import K
from ..route.auto import Router
from ..route.manual import Runner, claim_marks, evidence, start_incident
from ..verify.dev import DATA
from . import prompt as P
from .evaluate import OUT, Retriever, _call as answer_call
from .generate import generator

VERSIONS = ("answer-v2", "answer-v3")
WITH_CLAIMS = ("answer-v3", "answer-v4")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--only")
    ap.add_argument("--versions", default=",".join(VERSIONS))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    versions = tuple(args.versions.split(","))
    items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.only:
        items = [i for i in items if i["id"] in args.only.split(",")]
    published = published_dates()
    gen = generator("codex")
    router = Router()
    drv = driver()
    try:
        runner = Runner(drv, Retriever(drv))

        def job(it):
            as_of, situation, question = it["as_of"], it.get("context", ""), it["question"]
            row = {"as_of": as_of, "unavailable_board_ids": [b for b, d in published.items() if d > as_of]}
            item = {"question": question, "as_of": as_of, "context": situation, "previous": []}
            branches = router.route(item)["branches"]
            query = f"{situation} {question}".strip()
            k_each = K if len(branches) == 1 else K // 2
            ran = [runner.run_branch(b, row, query, item, k_each) for b in branches]
            ev = evidence(runner, [r for r, _ in ran], as_of, published, start_incident([t for _, t in ran]))
            out = {"id": it["id"], "risk": it["risk"], "branches": branches, "candidates": [e.chunk_id for e in ev],
                   # 채점자가 덧붙인 문장이 근거에 있는지 대조하도록 근거 글을 함께 남긴다.
                   "evidence": [f"[{i}] {e.title} ({e.board_id} {e.pages}, 공개 {e.published_date})\n{e.text}"
                                for i, e in enumerate(ev, 1)]}
            for v in versions:
                system, user = P.build(as_of, situation, [], question, ev, version=v)
                rec = answer_call(gen, system, user)
                o = P.parse(rec["raw"], ev)
                res = {"action": o["action"], "text": o["text"], "citations": o["citations"], "seconds": rec["seconds"]}
                if v in WITH_CLAIMS:
                    res["claims"] = [{**c, **claim_marks(runner, c["citations"], ev, as_of, published)}
                                     for c in o.get("claims") or []]
                    res["pending"] = o.get("pending") or []
                out[v] = res
            print(f"{it['id']} {'+'.join(branches)} " + " · ".join(
                f"{v} {out[v]['action']} 문장 {len(out[v].get('claims', []))} 보류 {len(out[v].get('pending', []))}"
                for v in versions), flush=True)
            return out

        with ThreadPoolExecutor(args.workers) as pool:
            res = list(pool.map(job, items))
    finally:
        drv.close()
    path = OUT / f"claims_dev_{'_'.join(versions)}.jsonl"
    write_text_atomic(path, "".join(json.dumps(x, ensure_ascii=False, default=str) + "\n" for x in res))
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
