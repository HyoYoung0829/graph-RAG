"""8단계 개발용 측정: 별도 작성자가 쓴 질문(verify_dev_written.jsonl)을 자동 라우팅 경로로 답하고 검증 전·후 답을 남긴다.

경로는 최종 비교의 graph_auto와 같다: 라우터(route-auto-v2) → 가지 → 근거 → 답(answer-v2) → 검증(verify-v1).
검증 전 답은 검증기의 초안(draft_text), 검증 후 답은 최종 답이다. 채점은 블라인드로 따로 한다.
기준일 뒤 공개된 보고서와 기준일 뒤 사내 문서는 보지 않는다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.verify.dev
출력: evaluation/results/verify_dev_{버전}.jsonl
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer import prompt as P
from ..answer.evaluate import META, OUT, Retriever, _call as answer_call
from ..answer.generate import generator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from ..retrieval.evaluate import K
from ..route.auto import Router
from ..route.manual import Runner, evidence
from .check import VERIFY_VERSION, verify_and_revise

DATA = ROOT / "evaluation/datasets/verify_dev_written.jsonl"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--only")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.only:
        items = [i for i in items if i["id"] in args.only.split(",")]
    meta = list(csv.DictReader(open(META, encoding="utf-8-sig")))
    published = {r["board_id"]: r["published_date"] for r in meta}
    gen = generator("codex")
    router = Router()
    drv = driver()
    try:
        runner = Runner(drv, Retriever(drv))

        def job(it):
            as_of, situation, question = it["as_of"], it.get("context", ""), it["question"]
            row = {"as_of": as_of, "unavailable_board_ids": [b for b, d in published.items() if d and d > as_of]}
            item = {"question": question, "as_of": as_of, "context": situation, "previous": []}
            branches = router.route(item)["branches"]
            query = f"{situation} {question}".strip()
            k_each = K if len(branches) == 1 else K // 2
            results_b = [runner.run_branch(b, row, query, item, k_each)[0] for b in branches]
            ev = evidence(runner, results_b, as_of, published)
            system, user = P.build(as_of, situation, [], question, ev)
            out = P.parse(answer_call(gen, system, user)["raw"])
            v = verify_and_revise(lambda s_, u_: answer_call(gen, s_, u_), as_of, situation, [], question, ev,
                                  system, user, out)
            print(f"{it['id']} {'+'.join(branches)} 지적 {[p['type'] for p in v['problems']]} 고침 {v['revised']}", flush=True)
            return {"id": it["id"], "risk": it["risk"], "branches": branches, "candidates": [e.chunk_id for e in ev],
                    "before": v["draft_text"], "after": v["final"]["text"], "problems": v["problems"],
                    "revised": v["revised"], "note": v.get("note")}

        with ThreadPoolExecutor(args.workers) as pool:
            res = list(pool.map(job, items))
    finally:
        drv.close()
    path = OUT / f"verify_dev_{VERIFY_VERSION}.jsonl"
    path.write_text("".join(json.dumps(x, ensure_ascii=False, default=str) + "\n" for x in res), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
