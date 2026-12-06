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
