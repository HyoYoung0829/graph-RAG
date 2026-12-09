"""API 계약 시험. 그래프 없이 돈다(OpenAPI 생성, 노드 ID·이름, 페이지 나누기)."""
from app.api import graph, schemas as S
from app.api.main import app, paginate


def test_invalid_answer_is_retried_once():
    from app.api.ask import parse_answer

    calls = []
    def call(system, user):
        calls.append(user)
        return {"raw": '일반 텍스트' if len(calls) == 1 else '{"action":"answer","claims":[{"text":"답","citations":[1]}],"pending":[]}'}

    result = parse_answer(call, "system", "question", None)
    assert result["action"] == "answer" and result["citations"] == [1]
    assert len(calls) == 2 and "JSON" in calls[1]

    calls.clear()
    result = parse_answer(lambda system, user: calls.append(user) or {"raw": "잘못된 형식"}, "system", "question", None)
    assert result["action"] == "invalid" and len(calls) == 2


def test_openapi_has_contract_paths():
    spec = app.openapi()
    for path in ("/api/incidents", "/api/incidents/{incident_id}", "/api/reports/{report_id}", "/api/reports/{report_id}/pdf", "/api/recommendations",
                 "/api/graph/neighborhood", "/api/ask", "/api/evaluation/runs/{run_id}"):
        assert path in spec["paths"], path
    names = spec["components"]["schemas"]
    for name in ("IncidentRow", "IncidentDetail", "ReportDetail", "ReportPdf", "RecommendationRow", "RecommendationStatus",
                 "Graph", "AskRequest", "AskResponse", "EvaluationRunDetail"):
        assert name in names, name
    # 권고 상태 값은 temporal.py의 상태 이름과 같다
    from app.graph_search.temporal import INSPECTED
    assert INSPECTED in S.RecStatus.__args__


def test_graph_node_ids_and_names():
    n = graph.node("Incident", {"incident_id": "I1", "title": "도담역 탈선", "places": ["도담역", "중앙선"], "embedding": [1]})
    assert n.id == "Incident:I1" and n.name == "도담역 탈선" and n.props["places"] == "도담역, 중앙선"
    assert "embedding" not in n.props
    r = graph.node("Recommendation", {"rec_id": "1:R1", "number": "4.2.1", "text": "가" * 60})
    assert r.name.startswith("4.2.1 ") and len(r.name) == 6 + 40
    c = graph.node("Cause", {"cause_id": "1:C1", "text": "가" * 60, "short_name": "진로 취소 후 미재설정"})
    assert c.name == "진로 취소 후 미재설정"
    assert graph.parse_id("Organization:한국철도공사") == ("Organization", "한국철도공사")
    for bad in ("bad", "Chunk:1", "Incident:"):
        try:
            graph.parse_id(bad)
            assert False, bad
        except ValueError:
            pass


def test_paginate():
    p = paginate(list(range(45)), 3, 20)
    assert p == {"items": list(range(40, 45)), "total": 45, "page": 3, "page_size": 20}


def test_as_of_must_be_calendar_day():
    import pydantic
    ok = S.AskRequest(question="q", as_of="2024-02-29")
    assert ok.as_of == "2024-02-29"
    for bad in ("", "2026-02-30", "20261206", "2026-12-6", "어제"):
        try:
            S.AskRequest(question="q", as_of=bad)
            assert False, bad
        except pydantic.ValidationError:
            pass


def test_history_from_later_as_of_is_not_used():
    from app.api.ask import LATER_ANSWER, usable_history
    turns = [S.Turn(question="이번 분기 통계", answer="3건", conditions={"date_basis": "published"}, as_of="2026-12-04"),
             S.Turn(question="그중 화물", answer="용산역", conditions={"freight": True}, as_of="2026-12-04")]
    history, previous, carried = usable_history(turns, "2026-06-30")
    assert [a for _, a in history] == [LATER_ANSWER, LATER_ANSWER] and carried is None
    assert previous == ["이번 분기 통계", "그중 화물"]
    history, _, carried = usable_history(turns, "2026-12-04")   # 같은 날은 쓴다
    assert [a for _, a in history] == ["3건", "용산역"] and carried == {"freight": True}
    old = [S.Turn(question="q", answer="a")]   # 기준일이 없는 옛 요청은 그대로 쓴다
    assert usable_history(old, "2020-01-01")[0] == [("q", "a")]


def test_visible_on_needs_a_date_when_as_of_given():
    from app.api.repo import visible_on
    assert visible_on("2026-09-11", "2026-09-11") and not visible_on("2026-09-12", "2026-09-11")
    assert not visible_on(None, "2026-09-11") and not visible_on("", "2026-09-11")
    assert visible_on(None, None)


def test_evidence_guard_drops_undated_and_future_chunks():
    from app.route.manual import Runner
    r = Runner.__new__(Runner)
    r.internal = {"d1": {"date": "2025-01-01"}, "d2": {"date": None}, "d3": {"date": "2026-01-01"}}
    r.ret = type("R", (), {"owner": {"c1": "100", "c2": "200", "c3": "300"}})()
    published = {"100": "2024-05-01", "200": "2025-07-01"}   # 300은 공개일 없음
    seen = [c for c in ("d1", "d2", "d3", "c1", "c2", "c3", "x") if r.visible(c, "2025-06-30", published)]
    assert seen == ["d1", "c1"]
    assert r.visible("c2", "2025-07-01", published)   # 같은 날은 보인다
    assert r.future_chunks("2025-06-30") == {"d2", "d3"}


def test_hybrid_search_passes_exclusions_to_both_sources():
    import threading
    from app.retrieval.keyword import Hit
    from app.route.manual import Runner

    calls = []
    class Search:
        def __init__(self, name):
            self.name = name

        def search(self, query, k, exclude):
            calls.append((self.name, query, k, exclude))
            return [Hit("shared", 1, 1), Hit(self.name, 1, 2)]

    runner = Runner.__new__(Runner)
    runner._search_lock = threading.Lock()
    runner._search_index = Search("bm")
    runner.vec = Search("vec")
    hidden = frozenset({"future", "already_selected"})
    hits = runner.hybrid_search("질문", 2, hidden)
    assert [hit.chunk_id for hit in hits] == ["shared", "vec"]
    assert [call[3] for call in calls] == [hidden, hidden]
    assert runner.hybrid_search("질문", 0, hidden) == []


def _aggregate_runner(t2c_result):
    from app.route.manual import Runner
    r = Runner.__new__(Runner)
    r.t2c = lambda item: t2c_result
    r.report_incident = {}
    return r


def test_aggregate_branch_does_not_count_everything_for_unknown_names():
    cond = {"target": "incidents", "interpretation": "없는역 사고 수"}
    r = _aggregate_runner({"status": "unmatched", "rows": [], "conditions": cond, "error": "그 이름으로 찾은 결과 없음: 장소 '없는역'",
                           "notes": ["places에서 그래프에 없는 값 버림: ['없는역']"]})
    res, _ = r.run_branch("aggregate", {"as_of": "2026-12-06"}, "q", {"question": "q"}, 5)
    assert res.candidates == [] and any("그 이름으로 찾은 결과 없음" in n for n in res.notes)
    assert any(n.startswith("places에서") for n in res.notes)


def test_branch_tells_query_failure_apart_from_empty():
    r = _aggregate_runner({"status": "error", "rows": [], "conditions": {"target": "recs"}, "error": "timeout", "notes": []})
    res, _ = r.run_branch("recs_t2c", {"as_of": "2026-12-06"}, "q", {"question": "q"}, 5)
    assert res.branch == "temporal" and any(n.startswith("조회 실패(error)") for n in res.notes)
    assert not any("조건에 맞는 권고 없음" in n for n in res.notes)


def test_aggregate_branch_passes_cause_kind(monkeypatch):
    import app.route.manual as M
    seen = []
    monkeypatch.setattr(M, "aggregate", lambda drv, **kw: seen.append(kw["cause_kind"]) or
                        {"incidents": [], "reports": [], "by": {}})
    monkeypatch.setattr(M, "incident_details", lambda drv, reports: [])
    rows = [{"report_id": "269581"}]
    for kind, want in (("all", None), ("주원인", "주원인"), (None, "주원인")):
        r = _aggregate_runner({"status": "ok", "rows": rows, "notes": [], "truncated": False,
                               "conditions": {"target": "causes", "cause_kind": kind}})
        r.drv = None
        r.run_branch("aggregate", {"as_of": "2026-12-06"}, "q", {"question": "q"}, 5)
    r = _aggregate_runner({"status": "ok", "rows": rows, "notes": [], "truncated": True,
                           "conditions": {"target": "incidents", "cause_kind": "all"}})
    r.drv = None
    res, _ = r.run_branch("aggregate", {"as_of": "2026-12-06"}, "q", {"question": "q"}, 5)
    assert seen == [None, "주원인", "주원인", None]
    assert any(n.startswith("결과 일부만") for n in res.notes)


def test_ready_failure_leaves_service_retryable(monkeypatch):
    import app.api.ask as A
    svc = A.AskService(None)
    svc.data_stamp = lambda: (1, 1, 1, 1)
    calls = []

    def broken_router():
        calls.append(1)
        raise RuntimeError("임베딩 서버 없음")
    monkeypatch.setattr(A, "Runner", lambda drv, ret: object())
    monkeypatch.setattr(A, "Retriever", lambda drv: None)
    monkeypatch.setattr(A, "Router", broken_router)
    for _ in range(2):
        try:
            svc._ready()
        except RuntimeError:
            pass
    assert svc.runner is None and len(calls) == 2   # 반쯤 준비된 채 굳지 않고 다시 시도한다


def test_ready_reloads_when_data_counts_change(monkeypatch):
    import app.api.ask as A
    svc = A.AskService(None)
    stamps, built = iter([(1, 1, 1, 1), (1, 1, 1, 1), (1, 2, 3, 1)]), []
    svc.data_stamp = lambda: next(stamps)
    monkeypatch.setattr(A, "Runner", lambda drv, ret: built.append(1) or object())
    monkeypatch.setattr(A, "Retriever", lambda drv: None)
    monkeypatch.setattr(A, "Router", lambda: None)
    monkeypatch.setattr(A, "generator", lambda name=None: None)
    monkeypatch.setattr(A, "published_dates", lambda: {})
    for _ in range(3):
        svc._ready()
    assert len(built) == 2   # 같은 수면 다시 쓰고, 사내 문서·조각 수가 바뀌면 다시 준비한다


def test_cache_write_is_atomic(tmp_path):
    from app.ingest.cache import write_text_atomic
    p = tmp_path / "a" / "x.json"
    write_text_atomic(p, '{"a": 1}')
    write_text_atomic(p, '{"a": 2}')
    assert p.read_text(encoding="utf-8") == '{"a": 2}' and [f.name for f in p.parent.iterdir()] == ["x.json"]


def test_aggregate_branch_notes_second_count_from_its_own_query():
    cond = {"target": "reports", "interpretation": "2025년 공개, 그중 2025년 발생", "date_basis": "published",
            "date_from": "2025-01-01", "date_to": "2025-12-31"}
    sub = {"label": "그중 2025년 발생", "within": True, "conditions": {"date_basis": "accident"}, "status": "ok",
           "rows": [], "truncated": False}
    r = _aggregate_runner({"status": "ok", "rows": [], "conditions": cond, "notes": [], "subsets": [sub]})
    res, _ = r.run_branch("aggregate", {"as_of": "2026-01-15"}, "q", {"question": "q"}, 5)
    assert any(n.startswith("하위 집계 '그중 2025년 발생'") and "0건" in n for n in res.notes)


def test_judge_parse_and_usage_counts_cache_hits():
    from app.answer.generate import Usage
    from app.answer.judge import parse
    assert parse('설명 {"correct": "partial", "fatal": ["다른 사고와 섞기", 3], "note": "x"}')["fatal"] == ["다른 사고와 섞기"]
    assert parse('{"correct": "maybe"}')["correct"] == "wrong" and parse("깨짐")["parse_error"]
    u = Usage()
    u.add({"input": 100, "cached": 20, "output": 10}, 1.0)
    u.hit({"usage": {"input": 50, "output": 5}, "seconds": 2.0})
    u.hit({"raw": "codex 캐시라 토큰 없음"})
    t = u.snapshot()
    assert (t["calls"], t["input"], t["all_calls"], t["all_input"], t["all_seconds"]) == (1, 100, 2, 150, 3.0)
