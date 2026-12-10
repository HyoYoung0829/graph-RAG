"""질문하기. 평가에 쓴 경로를 그대로 쓴다: 라우터(route-auto-v3) → 가지 → 근거 → 답(answer-v5, 최종 평가는 answer-v2) → (선택) 검증(verify-v2)
→ 코드 검사(check-v1, verify/rules.py. 늘 켬).

- 검색어는 평가의 'context' 설정과 같다: 사용자 상황 + 앞 질문 + 질문.
- 기준일 뒤에 공개된 보고서와 기준일 뒤에 작성된 사내 문서는 보지 않는다.
- 모델은 LLM_GENERATOR(codex|openai, answer/generate.py)로 고른다. 질문 하나에 10~30초 걸린다. 같은 입력은 캐시된다.
- 무거운 준비(청크·그래프 목록)는 첫 질문 때 한 번만 한다. 문서 검색의 키워드 색인은 처음 필요할 때 만든다.
  질문은 하나씩 처리한다.
"""
from __future__ import annotations

import threading
import time

from ..answer import prompt as P
from ..answer.evaluate import Retriever, _call as answer_call
from ..answer.generate import generator
from ..graph.meta import published_dates
from ..route.auto import ROUTER_VERSION, Router
from ..route.manual import branch_plan, ROUTE_VERSION, Runner, claim_marks, evidence, last_conditions, start_incident
from ..verify.check import VERIFY_VERSION, verify_and_revise
from ..verify.rules import CHECK_VERSION, check_and_fix
from . import schemas as S


LATER_ANSWER = "(이 답은 지금보다 늦은 기준일로 만든 것이라 뺐다)"


def parse_answer(call, system: str, user: str, evidence: list[P.Evidence]) -> dict:
    """형식이 깨진 답은 근거 인용을 복구하도록 한 번 다시 요청한다."""
    out = P.parse(call(system, user)["raw"], evidence)
    if out["action"] == "invalid":
        retry = user + "\n\n이전 응답이 JSON 형식이 아니었습니다. 시스템의 출력 형식에 맞는 JSON만 쓰고 각 주장에 근거 번호를 넣으세요."
        out = P.parse(call(system, retry)["raw"], evidence)
    return out


def usable_history(turns: list[S.Turn], as_of: str) -> tuple[list[tuple[str, str]], list[str], dict | None]:
    """앞 대화 → (질문과 답, 앞 질문들, 이어받을 집계 조건).

    기준일을 앞으로 돌려 물으면, 더 늦은 기준일로 만든 앞 답과 조건은 미래 정보라 쓰지 않는다. 질문 글은 남긴다.
    """
    later = [bool(t.as_of and t.as_of > as_of) for t in turns]
    history = [(t.question, LATER_ANSWER if late else t.answer) for t, late in zip(turns, later)]
    carried = next((t.conditions for t, late in zip(reversed(turns), reversed(later)) if t.conditions and not late), None)
    return history, [t.question for t in turns], carried


class AskService:
    def __init__(self, drv) -> None:
        self.drv = drv
        self.lock = threading.Lock()
        self.runner: Runner | None = None
        self.stamp: tuple | None = None

    def data_stamp(self) -> tuple:
        """그래프에 든 자료의 수(보고서·사내 문서·조각·권고). 준비한 뒤 자료를 다시 넣어 수가 바뀌면 다시 준비한다
        (2026-12-08, 외부 검토 지적 2). 같은 수로 내용만 바꾼 재적재는 잡지 못하므로, 그때는 서버를 다시 켠다(README)."""
        with self.drv.session() as s:
            return tuple(s.run(f"MATCH (n:{label}) RETURN count(n) AS n").single()["n"]
                         for label in ("Report", "InternalDoc", "Chunk", "Recommendation"))

    def reset(self) -> None:
        """준비한 목록(보고서·사내 문서·조각·기관)을 버린다. 다음 질문에서 DB를 다시 읽는다."""
        self.runner, self.stamp = None, None

    def _ready(self) -> None:
        """첫 질문 때 한 번 준비한다. 모두 지역 변수로 만든 뒤 runner를 마지막에 넣는다. 중간에 실패하면(임베딩 서버가
        안 뜸 등) runner가 None으로 남아 다음 질문에서 처음부터 다시 준비한다(반쯤 준비된 상태로 굳지 않는다)."""
        stamp = self.data_stamp()
        if self.runner is not None and stamp == self.stamp:
            return
        runner = Runner(self.drv, Retriever(self.drv))
        router = Router()
        gen = generator()
        published = published_dates()
        self.router, self.gen, self.published = router, gen, published
        self.runner, self.stamp = runner, stamp

    def _evidence(self, ev: list[P.Evidence]) -> list[S.Evidence]:
        out = []
        for i, e in enumerate(ev, 1):
            kind = "graph" if e.chunk_id.startswith("graph:") else "internal" if e.chunk_id in self.runner.internal else "report"
            out.append(S.Evidence(index=i, chunk_id=e.chunk_id, kind=kind, source_id=e.board_id, title=e.title,
                                  date=e.published_date or None, pages=e.pages, section=e.section, text=e.text))
        return out

    def ask(self, req: S.AskRequest, branches: list[str] | None = None) -> S.AskResponse:
        """branches: 라우터 대신 가지를 정해 준다(최종 비교의 손으로 정한 가지 graph_manual. API로는 받지 않는다)."""
        with self.lock:
            self._ready()
            t0 = time.time()
            history, previous, carried = usable_history(req.history, req.as_of)
            item = {"question": req.question, "as_of": req.as_of, "context": req.context, "previous": previous,
                    "previous_conditions": carried}
            if branches:
                reason = "손으로 정한 가지(최종 비교용)"
            elif req.method == "vector":
                branches, reason = ["vector"], "가중 RRF 문서 검색만 쓰는 비교 방식"
            else:
                routed = self.router.route(item)
                branches, reason = routed["branches"], routed["reason"]
            row = {"as_of": req.as_of,   # 공개일이 없거나 기준일 뒤인 보고서는 검색에서 뺀다
                   "unavailable_board_ids": [b for b in self.runner.ret.by_board
                                             if not self.published.get(b) or self.published[b] > req.as_of]}
            query = " ".join(x for x in [req.context, *previous, req.question] if x)
            # 그래프 가지를 고르면 문서 검색을 늘 바탕으로 함께 돌린다(branch_plan, route-v5)
            plan = branch_plan(branches)
            branches = [b for b, _ in plan]
            ran = [self.runner.run_branch(b, row, query, item, k) for b, k in plan]
            results = [res for res, _ in ran]
            conditions = last_conditions([tr for _, tr in ran]) or None
            ev = evidence(self.runner, results, req.as_of, self.published, start_incident([tr for _, tr in ran]))
            system, user = P.build(req.as_of, req.context, history, req.question, ev)
            out = parse_answer(lambda s, u: answer_call(self.gen, s, u), system, user, ev)
            checked = None
            if req.verify:
                checked = verify_and_revise(lambda s_, u_: answer_call(self.gen, s_, u_), req.as_of, req.context, history,
                                            req.question, ev, system, user, out)
                out = checked["final"]
            # 코드 검사(늘 켬): 권고 건수·다른 사고 인용·집계 범위를 근거와 대조, 근거 번호 없는 문장·참고 정리
            rules = check_and_fix(lambda s_, u_: answer_call(self.gen, s_, u_), req.question, ev, system, user, out)
            out = rules["final"]
            code_problems = [{**p, "by": CHECK_VERSION} for p in rules["problems"] + rules["tidy"]]
            claims = [S.Claim(text=c["text"], citations=c["citations"],
                              **claim_marks(self.runner, c["citations"], ev, req.as_of, self.published))
                      for c in out.get("claims") or []]
            return S.AskResponse(
                action=out["action"], answer=str(out.get("answer") or ""), basis=str(out.get("basis") or ""),
                claims=claims, pending=[S.Pending(**p) for p in out.get("pending") or []],
                note=str(out.get("note") or ""), clarify_question=str(out.get("clarify_question") or ""), text=out["text"],
                citations=[c for c in out["citations"] if 1 <= c <= len(ev)], evidence=self._evidence(ev),
                branches=branches, route_reason=reason, branch_notes={r.branch: r.notes for r in results},
                conditions=conditions,
                verify_problems=(checked["problems"] if checked else []) + code_problems,
                revised=bool(checked and checked["revised"]) or rules["revised"] or rules["replaced"],
                seconds=round(time.time() - t0, 1),
                versions={"prompt": P.PROMPT_VERSION, "router": ROUTER_VERSION, "route": ROUTE_VERSION, "checks": CHECK_VERSION,
                          **({"verify": VERIFY_VERSION} if req.verify else {})})
