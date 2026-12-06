"""질문하기. 평가에 쓴 경로를 그대로 쓴다: 라우터(route-auto-v2) → 가지 → 근거 → 답(answer-v2) → (선택) 검증(verify-v2).

- 검색어는 평가의 'context' 설정과 같다: 사용자 상황 + 앞 질문 + 질문.
- 기준일 뒤에 공개된 보고서와 기준일 뒤에 작성된 사내 문서는 보지 않는다.
- 답 생성은 Codex CLI(gpt-6-luna)라 질문 하나에 10~30초 걸린다. 같은 입력은 캐시된다.
- 무거운 준비(청크·키워드 색인·그래프 목록)는 첫 질문 때 한 번만 한다. 질문은 하나씩 처리한다.
"""
from __future__ import annotations

import csv
import threading
import time

from ..answer import prompt as P
from ..answer.evaluate import META, Retriever, _call as answer_call
from ..answer.generate import generator
from ..retrieval.evaluate import K
from ..route.auto import ROUTER_VERSION, Router
from ..route.manual import ROUTE_VERSION, Runner, evidence, last_conditions
from ..verify.check import VERIFY_VERSION, verify_and_revise
from . import schemas as S


class AskService:
    def __init__(self, drv) -> None:
        self.drv = drv
        self.lock = threading.Lock()
        self.runner: Runner | None = None

    def _ready(self) -> None:
        if self.runner is None:
            self.runner = Runner(self.drv, Retriever(self.drv))
            self.router = Router()
            self.gen = generator("codex")
            self.published = {r["board_id"]: r["published_date"] for r in csv.DictReader(open(META, encoding="utf-8-sig"))}

    def _evidence(self, ev: list[P.Evidence]) -> list[S.Evidence]:
        out = []
        for i, e in enumerate(ev, 1):
            kind = "graph" if e.chunk_id.startswith("graph:") else "internal" if e.chunk_id in self.runner.internal else "report"
            out.append(S.Evidence(index=i, chunk_id=e.chunk_id, kind=kind, source_id=e.board_id, title=e.title,
                                  date=e.published_date or None, pages=e.pages, section=e.section, text=e.text))
        return out

    def ask(self, req: S.AskRequest) -> S.AskResponse:
        with self.lock:
            self._ready()
            t0 = time.time()
            history = [(t.question, t.answer) for t in req.history]
            previous = [t.question for t in req.history]
            carried = next((t.conditions for t in reversed(req.history) if t.conditions), None)
            item = {"question": req.question, "as_of": req.as_of, "context": req.context, "previous": previous,
                    "previous_conditions": carried}
            if req.method == "vector":
                branches, reason = ["vector"], "문서 검색만 쓰는 비교 방식"
            else:
                routed = self.router.route(item)
                branches, reason = routed["branches"], routed["reason"]
            row = {"as_of": req.as_of,
                   "unavailable_board_ids": [b for b, d in self.published.items() if d and d > req.as_of]}
            query = " ".join(x for x in [req.context, *previous, req.question] if x)
            k_each = K if len(branches) == 1 else K // 2
            ran = [self.runner.run_branch(b, row, query, item, k_each) for b in branches]
            results = [res for res, _ in ran]
            conditions = last_conditions([tr for _, tr in ran]) or None
            ev = evidence(self.runner, results, req.as_of, self.published)
            system, user = P.build(req.as_of, req.context, history, req.question, ev)
            out = P.parse(answer_call(self.gen, system, user)["raw"])
            checked = None
            if req.verify:
                checked = verify_and_revise(lambda s_, u_: answer_call(self.gen, s_, u_), req.as_of, req.context, history,
                                            req.question, ev, system, user, out)
                out = checked["final"]
            return S.AskResponse(
                action=out["action"], answer=str(out.get("answer") or ""), basis=str(out.get("basis") or ""),
                note=str(out.get("note") or ""), clarify_question=str(out.get("clarify_question") or ""), text=out["text"],
                citations=[c for c in out["citations"] if 1 <= c <= len(ev)], evidence=self._evidence(ev),
                branches=branches, route_reason=reason, branch_notes={r.branch: r.notes for r in results},
                conditions=conditions,
                verify_problems=checked["problems"] if checked else [], revised=bool(checked and checked["revised"]),
                seconds=round(time.time() - t0, 1),
                versions={"prompt": P.PROMPT_VERSION, "router": ROUTER_VERSION, "route": ROUTE_VERSION,
                          **({"verify": VERIFY_VERSION} if req.verify else {})})
