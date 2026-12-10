"""포트폴리오 최종 비교: 최종 평가 질문 21개를 실제 질문 경로(AskService)로 돌린다(2026-12-08).

방식 (모두 실제 + 합성 v0·v1 문서, 같은 근거 분량 K, 같은 답 쓰기·코드 검사)
- vector:       문서 벡터 검색만
- graph_manual: 질문마다 손으로 정한 가지(route/manual.py ROUTES). 라우터 실수를 뺀 그래프 검색의 몫
- graph_auto:   라우터(route-auto)가 가지를 고름. 실제 챗봇과 같다
대화: 같은 대화의 앞 질문(follows)과 그 방식이 낸 답을 history로 넣는다. 되물으면 대화 규칙의 user_reply로 한 번 잇는다
(answer/evaluate.py와 같은 규칙). 사용자 상황은 rail_scenario_final_context.json.

모델은 LLM_GENERATOR로 고른다(최종 비교는 openai). 질문마다 OpenAI 토큰·호출 수·지연을 남긴다.
출력 모양은 기준선 채점기(answer/score.py)와 같다: 첫 줄 config, 다음 줄부터 {method, id, expected_dialogue, turns...}.

유형별 평가(2026-12-08, docs/research/type_eval_design.md): --dataset typeset이면 rail_typeset_v1.jsonl 40문항을 돌린다.
사용자 상황은 질문 행의 context, 대화 규칙은 모두 바로 답하기(이어 묻기 없음)다. graph_manual은 쓰지 않는다.

실행 (저장소 루트):
    cd backend && LLM_GENERATOR=openai uv run --env-file ../.env python -m app.api.final_run --out evaluation/results/final_api_route.jsonl
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time

from ..answer import prompt as P
from ..answer.evaluate import CONTEXT, DIALOGUE, FINAL
from ..answer.generate import USAGE, Usage, generator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from ..retrieval.evaluate import K
from ..route.auto import ROUTER_VERSION
from ..route.manual import ROUTE_VERSION, ROUTES
from ..verify.rules import CHECK_VERSION
from .ask import AskService
from .schemas import AskRequest, Turn

TYPESET = ROOT / "evaluation/datasets/rail_typeset_v1.jsonl"
TYPESET_NEW = ROOT / "evaluation/datasets/rail_typeset_new.jsonl"   # 고친 뒤 확인용 새 질문(typeset/write_new.py)
TYPESET_FINAL = ROOT / "evaluation/datasets/rail_typeset_final.jsonl"   # 최종 테스트 100문항(typeset/write_final.py, 2026-12-10)
TYPESET_NEW2 = ROOT / "evaluation/datasets/rail_typeset_new2.jsonl"   # 1회차 실패를 고친 뒤 2회차 새 질문(write_new --round 2)

METHODS = ("vector", "graph_manual", "graph_auto")


def run_method(svc: AskService, method: str, rows: list[dict], ctx: dict, dialogue: dict, f) -> None:
    by_id = {r["id"]: r for r in rows}
    final: dict[str, tuple[str, dict | None]] = {}
    for r in rows:
        chain, prev = [], r.get("follows")
        while prev:
            chain.insert(0, prev)
            prev = by_id[prev].get("follows")
        history = [Turn(question=by_id[q]["question"], answer=final.get(q, ("(답 없음)", None))[0],
                        conditions=final.get(q, ("", None))[1], as_of=by_id[q]["as_of"]) for q in chain]
        situation = ctx["contexts"][ctx["questions"][r["id"]]]
        rule = dialogue["questions"][r["id"]]
        turns, question = [], r["question"]
        for _ in range(2):
            before, t0 = USAGE.snapshot(), time.perf_counter()
            req = AskRequest(question=question, as_of=r["as_of"], context=situation, history=history,
                             method="vector" if method == "vector" else "graph_auto")
            try:
                resp = svc.ask(req, ROUTES[r["id"]] if method == "graph_manual" else None).model_dump()
            except Exception as e:  # noqa: BLE001 — 한 질문의 실패로 전체를 멈추지 않는다. 형식 깨짐으로 채점된다
                resp = {"action": "error", "text": f"{type(e).__name__}: {str(e)[:300]}", "citations": [], "evidence": [],
                        "branches": [], "conditions": None}
            ev = resp.get("evidence") or []
            turns.append({"question": question, "branches": resp.get("branches"), "route_reason": resp.get("route_reason"),
                          "candidates": [e["chunk_id"] for e in ev],
                          "candidate_reports": [e["source_id"] for e in ev], "action": resp["action"], "text": resp["text"],
                          "cited": [ev[c - 1]["chunk_id"] for c in resp.get("citations") or [] if 1 <= c <= len(ev)],
                          "wall_seconds": round(time.perf_counter() - t0, 1),
                          "usage": Usage.diff(USAGE.snapshot(), before), "response": resp})
            if resp["action"] != "clarify" or "user_reply" not in rule or len(turns) == 2:
                break
            history = history + [Turn(question=question, answer=resp["text"], conditions=resp.get("conditions"),
                                      as_of=r["as_of"])]
            question = rule["user_reply"]
        last = turns[-1]["response"]
        final[r["id"]] = (last["text"], last.get("conditions"))
        res = {"method": method, "id": r["id"], "expected_dialogue": rule["behavior"],
               "first_action": turns[0]["action"], "final_action": turns[-1]["action"], "turns": turns}
        f.write(json.dumps(res, ensure_ascii=False, default=str) + "\n")
        f.flush()
        print(f"{method} {r['id']}: {'+'.join(turns[0]['branches'] or [])} {turns[0]['action']}"
              + (f" → {turns[-1]['action']}" if len(turns) > 1 else "")
              + f" ({sum(t['wall_seconds'] for t in turns):.0f}s, 호출 {sum(t['usage']['calls'] for t in turns)})", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--methods", default=",".join(METHODS))
    ap.add_argument("--out", required=True, help="결과 파일(저장소 루트 기준)")
    ap.add_argument("--only", help="질문 ID 몇 개만(쉼표). 앞 질문도 함께 돈다. 시험용")
    ap.add_argument("--dataset", choices=("final", "typeset", "typeset_new", "typeset_new2", "typeset_final"), default="final")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    src = {"typeset": TYPESET, "typeset_new": TYPESET_NEW, "typeset_new2": TYPESET_NEW2, "typeset_final": TYPESET_FINAL}.get(args.dataset, FINAL)
    rows = [json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.only:
        by_id, keep = {r["id"]: r for r in rows}, set(args.only.split(","))
        for q in list(keep):
            while by_id[q].get("follows"):
                q = by_id[q]["follows"]
                keep.add(q)
        rows = [r for r in rows if r["id"] in keep]
    if args.dataset.startswith("typeset"):
        ctx = {"contexts": {r["id"]: r["context"] for r in rows}, "questions": {r["id"]: r["id"] for r in rows}}
        dialogue = {"questions": {r["id"]: {"behavior": "answer_directly"} for r in rows}}
    else:
        ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
        dialogue = json.loads(DIALOGUE.read_text(encoding="utf-8"))
    gen = generator()
    config = {"date": dt.date.today().isoformat(), "generator": gen.name, "model": gen.model, "effort": gen.effort,
              "prompt_version": P.PROMPT_VERSION, "router": ROUTER_VERSION, "route_version": ROUTE_VERSION,
              "checks": CHECK_VERSION, "k": K, "sources": "real+synthetic-v0+v1", "methods": args.methods.split(","),
              "path": "api.ask.AskService", "dataset": src.name}
    drv = driver()
    try:
        svc = AskService(drv)
        with open(ROOT / args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"config": config}, ensure_ascii=False) + "\n")
            for m in args.methods.split(","):
                run_method(svc, m, rows, ctx, dialogue, f)
    finally:
        drv.close()
    print(f"\n저장: {args.out}")


if __name__ == "__main__":
    main()
