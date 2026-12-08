"""2단계 답변 기준선: 최종 평가 질문 21개를 검색 방식별 근거로 답하게 하고 결과를 저장한다. 채점은 따로 한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.answer.evaluate [--generator codex] [--methods bm25,vector,rrf,gold]

조건
- 검색어는 검색 기준선의 설정 `context`(사용자 상황 + 앞 질문 + 질문)와 같다. 후보 10개, 기준일 뒤 보고서 제외.
- gold: 정답 근거 쪽(evidence·supporting_evidence)을 포함하는 청크를 직접 준다. 건수형 질문은 정답 보고서마다
  첫 청크를 준다. 보류형은 근거 없이 준다. 검색 실패와 답 쓰기 실패를 나누는 비교용이다.
- 대화: 같은 대화의 앞 질문(follows)과 그 질문에 이 방식이 낸 답을 앞 대화로 넣는다. 모델이 되물으면
  대화 처리 규칙(rail_scenario_final_dialogue.json)의 user_reply로 한 번 이어서 답하게 한다. 규칙에 사용자 답이
  없는 질문에서 되물으면 거기서 멈추고 "불필요한 되묻기"로 남긴다.
- 모델 응답은 data/processed/answer_cache/에 캐시한다(같은 입력이면 다시 부르지 않는다). 한도에 걸리면 같은 명령으로
  이어서 돌린다.

출력: evaluation/results/answers_final_{프롬프트 버전}_{날짜}.jsonl
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from ..graph.meta import published_dates
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.chunk import Chunk
from ..ingest.stages.load import driver
from ..retrieval.evaluate import CANDIDATES, CONTEXT, FINAL, K, _corpus, _queries
from ..retrieval.hybrid import rrf
from ..retrieval.keyword import KeywordIndex, place_names
from ..retrieval.vector import VectorSearch
from ..ingest.stages.chunk import embed_text
from . import prompt as P
from .generate import USAGE, generator

DIALOGUE = ROOT / "evaluation/datasets/rail_scenario_final_dialogue.json"
CACHE = ROOT / "data/processed/answer_cache"
OUT = ROOT / "evaluation/results"
METHODS = ("bm25", "vector", "rrf", "gold")


class Retriever:
    def __init__(self, drv) -> None:
        chunks, self.owner, self.titles, self.model = _corpus(drv)
        self.by_id = {c.chunk_id: c for c in chunks}
        self._chunks, self._kw = chunks, None
        self.vec = VectorSearch(drv)
        self.by_board: dict[str, list[Chunk]] = {}
        for c in chunks:
            self.by_board.setdefault(self.owner[c.chunk_id], []).append(c)
        self.n_chunks = len(chunks)
        self.lock = threading.Lock()  # bm25s·Kiwi를 여러 스레드에서 동시에 부르지 않는다

    @property
    def kw(self) -> KeywordIndex:
        """키워드(BM25) 색인. 처음 쓸 때 만든다. 질문하기 API와 그래프 경로(Runner)는 쓰지 않아 첫 질문 준비에서 뺀다."""
        with self.lock:
            if self._kw is None:
                self._kw = KeywordIndex([c.chunk_id for c in self._chunks],
                                        [embed_text(c, self.titles[self.owner[c.chunk_id]]) for c in self._chunks],
                                        place_names(list(self.titles.values())))
            return self._kw

    def search(self, method: str, query: str, hidden: list[str]) -> list[str]:
        exclude = frozenset(c.chunk_id for b in hidden for c in self.by_board.get(b, ()))
        if method == "vector":
            return [h.chunk_id for h in self.vec.search(query, K, exclude)]
        kw = self.kw
        if method == "bm25":
            with self.lock:
                return [h.chunk_id for h in kw.search(query, K, exclude)]
        with self.lock:
            bm = kw.search(query, CANDIDATES, exclude)
        ve = self.vec.search(query, CANDIDATES, exclude)
        return [h.chunk_id for h in rrf(bm, ve, k=K)]

    def gold(self, row: dict) -> list[str]:
        pages = row["evidence"] + row["supporting_evidence"]
        ids = [c.chunk_id for e in pages for c in self.by_board.get(e["board_id"], ())
               if c.page_start <= e["pdf_page"] <= c.page_end]
        if not pages:
            ids += [min(self.by_board[b], key=lambda c: c.order).chunk_id for b in row["expected_reports"]
                    if b in self.by_board]
        return list(dict.fromkeys(ids))


def _evidence(ret: Retriever, ids: list[str], published: dict[str, str]) -> list[P.Evidence]:
    out = []
    for cid in ids:
        c, b = ret.by_id[cid], ret.owner[cid]
        pages = f"p.{c.page_start}" if c.page_start == c.page_end else f"p.{c.page_start}~{c.page_end}"
        out.append(P.Evidence(cid, b, ret.titles[b], published.get(b, ""), pages, c.section_path, c.text))
    return out


def _call(gen, system: str, user: str) -> dict:
    key = hashlib.sha256(f"{gen.name}|{gen.model}|{gen.effort}|{system}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"{key}.json"
    if path.exists():
        rec = json.loads(path.read_text(encoding="utf-8"))
        USAGE.hit(rec)
        return rec
    r = gen(system, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1), "usage": r.usage}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def run_method(method: str, rows: list[dict], queries: dict, ctx: dict, dialogue: dict, ret: Retriever,
               gen, published: dict) -> list[dict]:
    by_id = {r["id"]: r for r in rows}
    final_text: dict[str, str] = {}
    results = []
    for r in rows:
        history, prev = [], r.get("follows")
        while prev:
            history.insert(0, (by_id[prev]["question"], final_text.get(prev, "(답 없음)")))
            prev = by_id[prev].get("follows")
        situation = ctx["contexts"][ctx["questions"][r["id"]]]
        rule = dialogue["questions"][r["id"]]
        turns, question, query = [], r["question"], queries[r["id"]]
        for _ in range(2):
            ids = ret.gold(r) if method == "gold" else ret.search(method, query, r["unavailable_board_ids"])
            ev = _evidence(ret, ids, published)
            system, user = P.build(r["as_of"], situation, history, question, ev)
            rec = _call(gen, system, user)
            out = P.parse(rec["raw"], ev)
            cited = [ids[i - 1] for i in out["citations"] if 1 <= i <= len(ids)]
            turns.append({"question": question, "query": query, "candidates": ids,
                          "candidate_reports": [ret.owner[c] for c in ids], "action": out["action"],
                          "text": out["text"], "cited": cited, "seconds": rec["seconds"], "usage": rec["usage"]})
            if out["action"] != "clarify" or "user_reply" not in rule or len(turns) == 2:
                break
            history = history + [(question, out["text"])]
            question = rule["user_reply"]
            query = f"{query} {rule['user_reply']}"
        final_text[r["id"]] = turns[-1]["text"]
        results.append({"method": method, "id": r["id"], "expected_dialogue": rule["behavior"],
                        "first_action": turns[0]["action"], "final_action": turns[-1]["action"], "turns": turns})
        print(f"{method} {r['id']}: {turns[0]['action']}" + (f" → {turns[-1]['action']}" if len(turns) > 1 else "")
              + f" ({sum(t['seconds'] for t in turns):.0f}s)", flush=True)
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generator", choices=("codex", "openai"), default="codex")
    ap.add_argument("--methods", default=",".join(METHODS))
    ap.add_argument("--only", help="질문 ID 몇 개만 (쉼표로). 시험용")
    ap.add_argument("--out")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    methods = args.methods.split(",")

    rows = [json.loads(l) for l in FINAL.read_text(encoding="utf-8").splitlines() if l.strip()]
    queries = _queries(rows, "context")
    if args.only:
        keep = set(args.only.split(","))
        rows = [r for r in rows if r["id"] in keep]
    ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
    dialogue = json.loads(DIALOGUE.read_text(encoding="utf-8"))
    published = published_dates()
    gen = generator(args.generator)

    drv = driver()
    try:
        ret = Retriever(drv)
        with ThreadPoolExecutor(len(methods)) as pool:
            parts = list(pool.map(lambda m: run_method(m, rows, queries, ctx, dialogue, ret, gen, published), methods))
    finally:
        drv.close()

    config = {"date": dt.date.today().isoformat(), "generator": gen.name, "model": gen.model, "effort": gen.effort,
              "prompt_version": P.PROMPT_VERSION, "query": "context", "k": K, "candidates": CANDIDATES,
              "methods": methods, "chunks": ret.n_chunks, "embedding_model": ret.model}
    out = args.out or OUT / f"answers_final_{P.PROMPT_VERSION}_{config['date']}.jsonl"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"config": config}, ensure_ascii=False) + "\n")
        for part in parts:
            for res in part:
                f.write(json.dumps(res, ensure_ascii=False) + "\n")
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
