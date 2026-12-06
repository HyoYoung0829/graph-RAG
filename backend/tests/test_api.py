"""API 계약 시험. 그래프 없이 돈다(OpenAPI 생성, 노드 ID·이름, 페이지 나누기)."""
from app.api import graph, schemas as S
from app.api.main import app, paginate


def test_openapi_has_contract_paths():
    spec = app.openapi()
    for path in ("/api/incidents", "/api/incidents/{incident_id}", "/api/reports/{report_id}", "/api/recommendations",
                 "/api/graph/neighborhood", "/api/ask", "/api/evaluation/runs/{run_id}"):
        assert path in spec["paths"], path
    names = spec["components"]["schemas"]
    for name in ("IncidentRow", "IncidentDetail", "ReportDetail", "RecommendationRow", "RecommendationStatus",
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
