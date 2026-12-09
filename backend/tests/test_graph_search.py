import math

from app.graph_search.aggregate import group
from app.graph_search.link import Catalog, link, target_missing
from app.graph_search.similar import adamic_adar

CAT = Catalog(places=["도담역", "북영천역", "영천역", "금호역", "용산역", "매암건널목"],
              orgs=["성신양회", "한국철도공사", "공항철도"], lines={"한국철도공사 중앙선": "중앙선", "부산교통공사 1호선": "1호선",
                                                         "서울교통공사 1호선": "1호선"},
              classes=["8500호대 기관차", "KTX-산천"], report_nos={"ARAIB/R 2026-5": "268424", "ARAIB/R 2024-1": "258420"})


def test_link_place_stem_and_word_start():
    l = link("북영천–금호 화물열차 탈선", CAT)
    assert l.places == ["북영천역", "금호역"]          # "북영천"의 "영천"은 영천역으로 잡지 않는다
    assert l.accident_types == ["탈선"] and l.freight
    assert link("도담에서 화차 바퀴가 레일 밖으로 벗어난 사고", CAT).accident_types == ["탈선"]


def test_link_report_no_org_alias_and_longest_match():
    l = link("ARAIB 2026-5 보고서에서 (주)성신양회에 한 안전권고는?", CAT)
    assert l.reports == ["268424"] and l.orgs == ["성신양회"]
    assert link("2024-1 보고서", CAT).reports == ["258420"]
    assert link("2025-11-06 사고", CAT).reports == []                # 날짜는 보고서 번호가 아니다
    assert link("코레일공항철도 사고", CAT).orgs == ["공항철도"]          # 긴 이름이 먼저
    assert link("철도공사가 한 조치", CAT).orgs == ["한국철도공사"]


def test_link_lines_only_when_unique_and_dates():
    l = link("1호선과 중앙선 2025-11-06", CAT)
    assert l.lines == ["한국철도공사 중앙선"]                            # "1호선"은 운영기관이 갈려 받지 않는다
    assert l.dates == ["2025-11-06"]
    assert target_missing(l, [{"date_match": False}])
    assert not target_missing(l, [{"date_match": True}])
    assert not target_missing(link("용산역", CAT), [])


def test_adamic_adar_weights_rare_features_more():
    inc = {
        "A": {"title": "a", "date": "2020", "features": {"type:탈선", "class:8500"}},
        "B": {"title": "b", "date": "2021", "features": {"type:탈선", "class:8500"}},
        "C": {"title": "c", "date": "2022", "features": {"type:탈선"}},
        "D": {"title": "d", "date": "2023", "features": {"type:탈선"}},
    }
    res = adamic_adar(inc["A"]["features"], inc, {"A"}, query_in_graph=True)
    assert [r["incident"] for r in res] == ["B", "C", "D"]
    assert math.isclose(res[0]["shared"]["class:8500"], 1 / math.log(2))
    assert math.isclose(res[1]["score"], 1 / math.log(4), abs_tol=1e-4)
    # 그래프 밖 출발점은 자기도 이웃으로 센다: 한 사고만 가진 속성도 점수를 받는다
    out = adamic_adar({"class:8500", "place:X"}, {"Z": {"title": "z", "date": "", "features": {"place:X"}}})
    assert math.isclose(out[0]["score"], 1 / math.log(2), abs_tol=1e-4)


def test_group_counts_distinct_incidents_and_keeps_evidence():
    rows = [
        {"incident": "I1", "report": "1", "accident_type": "탈선", "line": "L", "operator": "O", "vehicle_class": None,
         "cause": "1:C1", "cause_kind": "주원인", "cause_type": "차량", "chunk": "k1", "page": 3},
        {"incident": "I1", "report": "1", "accident_type": "탈선", "line": "L", "operator": "O", "vehicle_class": None,
         "cause": "1:C2", "cause_kind": "기여요인", "cause_type": "차량", "chunk": "k2", "page": 4},
        {"incident": "I2", "report": "2", "accident_type": "충돌", "line": "L", "operator": "O", "vehicle_class": "V",
         "cause": "2:C1", "cause_kind": "주원인", "cause_type": "선로", "chunk": "k3", "page": 9},
    ]
    g = group(rows)
    assert g["incidents"] == ["I1", "I2"]
    assert [(x["value"], x["count"]) for x in g["by"]["line"]["groups"]] == [("L", 2)]
    ct = {x["value"]: x for x in g["by"]["cause_type"]["groups"]}
    assert ct["차량"]["count"] == 1 and [c["cause"] for c in ct["차량"]["causes"]] == ["1:C1", "1:C2"]
    assert g["by"]["vehicle_class"]["no_value"] == ["I1"]


def test_result_adapters_and_merge_dedupe_chunks():
    from app.graph_search.result import from_aggregate, from_hits, from_paths, merge
    from app.retrieval.keyword import Hit
    vec = from_hits([Hit("c1", 0.9, 1), Hit("c2", 0.8, 2)], "vector")
    paths = [
        {"path": [{"label": "Incident", "key": "I1", "show": "t"}, {"label": "Report", "key": "R1", "show": "t", "via": "<ABOUT"},
                  {"label": "Cause", "key": "R1:C1", "show": "x", "via": ">FOUND_CAUSE"}], "evidence": [{"chunk": "c2", "page": 3}]},
        {"path": [{"label": "Incident", "key": "I1", "show": "t"}, {"label": "Report", "key": "R1", "show": "t", "via": "<ABOUT"},
                  {"label": "Cause", "key": "R1:C1", "show": "x", "via": ">FOUND_CAUSE"}], "evidence": [{"chunk": "c3", "page": 4}]},
    ]
    mp = from_paths(paths)
    assert len(mp.candidates) == 1 and mp.candidates[0].evidence == ["c2", "c3"] and mp.candidates[0].start == "I1"
    agg = {"incidents": ["I1"], "reports": ["R1"], "by": {"cause_type": {"groups": [
        {"value": "차량", "count": 1, "incidents": ["I1"], "causes": [{"cause": "R1:C1", "chunk": "c3"}]}], "no_value": []}}}
    ag = from_aggregate(agg)
    assert ag.candidates[0].key == "cause_type=차량" and ag.candidates[0].data["incidents"] == ["I1"]
    m = merge([vec, mp, ag])
    assert {s["branch"] for s in m["chunks"]["c2"]} == {"vector", "metapath"}
    assert {s["branch"] for s in m["chunks"]["c3"]} == {"metapath", "aggregate"}
    assert m["candidates"][0]["key"] == "c1"   # 각 가지 1위끼리는 RRF 점수가 같고, 먼저 넣은 순서가 남는다


def test_temporal_status_from_timeline():
    from app.graph_search.temporal import status
    d = lambda date, kind, verdict=None: {"date": date, "kind": kind, "verdict": verdict}
    assert status([]) == "기록 없음"
    assert status([d("2025-01-01", "plan"), d("2025-02-01", "regulation")]) == "규정 개정 있음"
    assert status([d("2025-01-01", "plan")]) == "계획만 있음"
    assert status([d("2025-01-01", "plan"), d("2025-02-01", "maintenance")]) == "작업 기록, 점검 전"
    tl = [d("2025-01-01", "plan"), d("2025-02-01", "maintenance"), d("2025-03-01", "inspection", "미흡")]
    assert status(tl) == "미흡 판정"
    assert status(tl + [d("2025-04-01", "maintenance")]) == "재조치 중"
    assert status(tl + [d("2025-04-01", "maintenance"), d("2025-05-01", "inspection", "적합")]) == "점검 적합(점검 범위만 확인)"


def test_orgchart_unit_and_place_resolution():
    from app.followup.orgchart import Unit, header, resolve_place, resolve_unit, unit_name
    from app.followup.docs import SynDoc
    assert unit_name("시설사") == "시설사업소" and unit_name("안전팀") == "안전관리팀" and unit_name("시설사업소 제1") == "시설사업소 제1"
    assert resolve_place("구명", {"구명역"}) == "구명역" and resolve_place("본부 소속 차량", {"구명역"}) is None
    pool = {n: Unit("부산교통공사", "운영본부", n) for n in ("대티역", "시설사업소 제1", "시설사업소 제2", "안전관리팀")}
    assert [u.name for u in resolve_unit("운영본부 대티", "운영본부", pool)] == ["대티역"]
    assert len(resolve_unit("시설사", "운영본부", pool)) == 2          # 모호
    doc = SynDoc("S1", "f.md", "synthetic-v1", "※ 합성 자료\n서울메트로 1~4호선 운영본부 비상연락망\n")
    assert header(doc) == ("서울교통공사", "1~4호선 운영본부")


def test_route_facts_render_status_and_people():
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import ROUTES, facts
    rec = Candidate("temporal", "Recommendation", "269581:R1", 1, data={
        "status": "점검 적합(점검 범위만 확인)", "number": "4.1.1", "text": "선로 점검",
        "timeline": [{"date": "2026-10-05", "kind": "plan", "verdict": None, "doc_no": "A"},
                     {"date": "2026-11-22", "kind": "inspection", "verdict": "적합", "doc_no": "B", "scope": "화차 12량"}]})
    person = Candidate("temporal", "Person", "한국철도공사|홍길동", 2, start="용산역", data={
        "org": "한국철도공사", "hq": "수도권본부", "unit": "용산역", "title": "역장", "name": "홍길동",
        "role": "head", "since": "2025-03-03", "office": "02-0000-0000"})
    text = facts(BranchResult("temporal", [rec, person], ["기준일까지"]))
    assert "점검 적합(점검 범위만 확인)" in text and "2026-11-22 inspection(적합) B [점검 대상: 화차 12량]" in text
    assert "용산역 관할 한국철도공사 수도권본부 용산역 역장 홍길동 (책임자" in text
    assert len(ROUTES) == 21


def test_break_ties_only_reorders_the_top_tie():
    from app.graph_search.link import break_ties

    class Sess:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def run(self, q, **kw):
            return [{"id": "OLD", "text": "2010 다른 사고"}, {"id": "NEW", "text": "신도림 탈선"}]

    class Drv:
        def session(self): return Sess()

    def emb(texts, kind):
        return [[1.0, 0.0] if ("신도림" in t) else [0.0, 1.0] for t in texts]

    cands = [{"incident": "OLD", "score": 2, "title": "o"}, {"incident": "NEW", "score": 2, "title": "n"}, {"incident": "X", "score": 1, "title": "x"}]
    assert [c["incident"] for c in break_ties(Drv(), cands, "신도림 탈선 질문", emb)] == ["NEW", "OLD", "X"]
    solo = [{"incident": "A", "score": 3}, {"incident": "B", "score": 2}]
    assert break_ties(Drv(), solo, "q", emb) is solo


def test_t2c_period_mismatch_and_retry():
    from app.text2cypher import slots
    assert slots.periods_in("2026년 3분기 공개", None) == [("2026-07-01", "2026-09-30")]
    assert slots.periods_in("상반기", "2025") == [("2025-01-01", "2025-06-30")]
    assert slots.period_mismatch({"interpretation": "2분기 공개 보고서", "date_from": "2026-07-01", "date_to": "2026-09-30"})
    assert slots.period_mismatch({"interpretation": "3분기", "date_from": "2026-07-01", "date_to": "2026-09-30"}) is None
    assert slots.period_mismatch({"interpretation": "최근 1년", "date_from": "2025-01-01", "date_to": "2025-12-31"}) is None

    answers = iter(['{"target": "reports", "date_basis": "published", "date_from": "2026-07-01", "date_to": "2026-09-30",'
                    ' "interpretation": "2026년 2분기 공개"}',
                    '{"target": "reports", "date_basis": "published", "date_from": "2026-07-01", "date_to": "2026-09-30",'
                    ' "interpretation": "2026년 3분기 공개"}'])
    seen = []
    orig = slots._call
    slots._call = lambda gen, system, user: (seen.append(user), {"raw": next(answers), "seconds": 0.0})[1]
    try:
        cat = {k: set() for k in ("places", "lines", "rec_orgs", "report_nos", "accident_types")}
        r = slots.check_and_retry(None, "sys", "질문", cat)
    finally:
        slots._call = orig
    assert r["retried"] and r["mismatch"] is None and r["cond"]["interpretation"] == "2026년 3분기 공개"
    assert len(seen) == 2 and "[앞 답의 문제]" in seen[1]


def test_auto_router_clean_and_hit():
    from app.route.auto import BRANCHES, clean, hit, system_prompt
    assert clean(None) == (["vector"], ["형식 깨짐 → vector"])
    b, notes = clean({"branches": ["metapath:causes", "모름", "metapath:causes"]})
    assert b == ["metapath:causes"] and notes == ["모르는 가지 '모름' 버림"]
    assert clean({"branches": ["vector", "similar", "aggregate"]})[0] == ["vector", "similar"]
    assert clean({"branches": []})[0] == ["vector"]
    gold = {"main": ["metapath:recs"], "ok": ["vector"]}
    assert hit(["metapath:recs"], gold) and hit(["metapath:recs", "vector"], gold)
    assert not hit(["vector"], gold) and not hit(["metapath:recs", "similar"], gold)
    assert all(k in system_prompt() for k in BRANCHES)


def test_dialogue_gate_clean_defaults_to_proceed():
    from app.route.dialogue import build_user, clean
    assert clean(None)["action"] == "proceed"
    assert clean({"action": "ask"})["action"] == "proceed"
    # 되묻는 말이 비면 되묻지 않는다
    assert clean({"action": "clarify", "clarify_question": " "})["action"] == "proceed"
    c = clean({"action": "clarify", "ambiguity": "A/B", "clarify_question": "A인가요, B인가요?"})
    assert c["action"] == "clarify" and c["clarify_question"] == "A인가요, B인가요?"
    u = build_user("2025-01-01", "", [("앞 질문", "앞 답")], "그중 하나는?")
    assert "사용자: 앞 질문\n도우미: 앞 답" in u and u.endswith("그중 하나는?")


def test_verify_rules_and_parse():
    from app.verify.check import parse, rule_problems, verify_and_revise
    assert rule_problems("작년 탈선 몇 건이야?", "답: 3건입니다.")[0]["type"] == "count_basis"
    assert rule_problems("작년 탈선 몇 건이야?", "답: 발생 기준 3건입니다.") == []
    assert rule_problems("원인이 뭐야?", "답: 3건의 원인") == []
    assert rule_problems("그 사고 권고 몇 건이야?", "답: 7건입니다.") == []
    assert parse('{"problems": [{"type": "unsupported"}, {"type": "기타"}]}') == [{"type": "unsupported"}]
    assert parse("깨짐") is None
    # 지적이 없으면 다시 쓰지 않고, 지적이 있으면 한 번 다시 쓴다
    calls = []

    def call(system, user):
        calls.append(user)
        if len(calls) == 1:
            return {"raw": '{"problems": [{"type": "implementation", "claim": "다 끝났다", "why": "[2]는 계획서", "fix": "미확인"}]}',
                    "seconds": 1.0}
        return {"raw": '{"action": "answer", "answer": "이행은 확인할 수 없다", "basis": "[2]", "citations": [2]}',
                "seconds": 1.0}
    out = {"action": "answer", "text": "답: 다 끝났다\n근거: [2]", "citations": [2]}
    v = verify_and_revise(call, "2025-01-01", "", [], "다 됐어?", [], "sys", "user", out)
    assert v["revised"] and "확인할 수 없다" in v["final"]["text"] and "[검토 의견]" in calls[1]
    v2 = verify_and_revise(call, "2025-01-01", "", [], "q", [], "sys", "user", {"action": "clarify", "text": "어느?"})
    assert not v2["revised"] and v2["problems"] == []


def test_pin_ranks_only_inside_date_or_report_matches():
    from app.graph_search.link import pin, pinned
    same_station_other = {"incident": "I1", "score": 6, "date": "2020-01-01", "date_match": False, "reports": []}
    asked = {"incident": "I2", "score": 5, "date": "2021-05-01", "date_match": True, "reports": []}
    by_report = {"incident": "I3", "score": 3, "date": "2019-01-01", "date_match": False, "reports": ["300"]}
    assert [r["incident"] for r in pin([same_station_other, asked])] == ["I2"]
    assert [r["incident"] for r in pin([same_station_other, asked, by_report])] == ["I2", "I3"]
    # 날짜·번호로 맞는 후보가 없으면 점수순 그대로
    assert [r["incident"] for r in pin([{**asked, "date_match": False}, same_station_other])] == ["I1", "I2"]
    assert pinned(asked) and pinned(by_report) and not pinned(same_station_other) and not pinned(None)


def test_recs_paths_end_at_recommendation_with_orgs():
    from app.graph_search.metapath import METAPATHS
    from app.graph_search.result import from_paths
    from app.route.manual import facts
    assert METAPATHS["recs"][1][-1] == (">ISSUED", "Recommendation")
    inc = {"label": "Incident", "key": "I1", "show": "사고"}
    rep = {"label": "Report", "key": "100", "show": "보고서", "via": "<ABOUT"}
    paths = [{"path": [inc, rep, {"label": "Recommendation", "key": "100:R1", "show": "권고 1", "via": ">ISSUED",
                                  "orgs": ["한국철도공사", "국가철도공단"]}], "evidence": []},
             {"path": [inc, rep, {"label": "Recommendation", "key": "100:R2", "show": "권고 2", "via": ">ISSUED",
                                  "orgs": []}], "evidence": []}]
    res = from_paths(paths)
    assert [c.key for c in res.candidates] == ["100:R1", "100:R2"]   # 같은 기관이어도 권고마다 따로
    text = facts(res)
    assert "받은 기관: 한국철도공사, 국가철도공단" in text and "받은 기관: 기록 없음" in text


def test_evidence_marks_chunks_of_other_incidents():
    from app.answer import prompt as P
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import Runner, evidence, start_incident
    r = Runner.__new__(Runner)
    r.internal = {}
    r.report_incident = {"100": "I1", "200": "I2"}
    r.ret = type("R", (), {"owner": {"a": "100", "b": "200", "c": "100"}})()
    r.chunk_evidence = lambda ids, published: [P.Evidence(c, r.ret.owner[c], f"보고서 {c}", "2025-01-01", "", "", "") for c in ids]
    published = {"100": "2025-01-01", "200": "2025-01-01"}
    vec = BranchResult("vector", [Candidate("vector", "chunk", c, i + 1, evidence=[c]) for i, c in enumerate(("b", "a", "c"))])
    ev = evidence(r, [vec], "2025-06-30", published, start="I1")
    assert [e.chunk_id for e in ev] == ["a", "c", "b"]
    assert ev[2].title.startswith("[질문의 사고와 다른 사고 I2]") and ev[0].title == "보고서 a"
    assert [e.chunk_id for e in evidence(r, [vec], "2025-06-30", published)] == ["b", "a", "c"]   # 출발 사고 없으면 그대로
    traces = [{"branch": "vector"}, {"branch": "recs_seed", "seeds": ["I1", "I9"], "missing": False}]
    assert start_incident(traces) == ["I1"]
    assert start_incident([{"branch": "metapath:causes", "seeds": ["I1", "I2"], "missing": False, "by_report": True}]) == ["I1", "I2"]
    assert start_incident([{"branch": "vector", "seeds": ["I2"], "missing": False, "by_report": True}]) == ["I2"]
    assert start_incident([{"branch": "vector", "seeds": ["I2"], "missing": False}]) is None
    assert start_incident([{"branch": "metapath:causes", "seeds": ["I1"], "missing": True}]) is None
    assert start_incident([{"branch": "similar", "seeds": ["I1"], "missing": False}]) is None


def test_scoped_keeps_only_recs_in_parent_scope():
    """규칙 r3: 일부 권고만 다룬 일지는 그 권고에만 잇고, 앞 문서 범위 밖 권고(옛 사고)는 버린다(vd-14)."""
    from app.followup.link import scoped
    raw = {
        "plan": {"recs": [{"rec_id": f"A:R{i}", "basis": ""} for i in range(1, 8)], "follows": []},
        "log": {"recs": [{"rec_id": "A:R5", "basis": ""}, {"rec_id": "OLD:R1", "basis": ""}],
                "follows": [{"doc_id": "plan", "doc_no": "p"}]},
        "insp": {"recs": [], "follows": [{"doc_id": "log", "doc_no": "l"}]},
    }
    kinds = {"plan": "plan", "log": "maintenance", "insp": "inspection"}
    out = scoped(raw, kinds)
    assert [(x["rec_id"], x["how"]) for x in out["plan"]["recs"]] == [(f"A:R{i}", "direct") for i in range(1, 8)]
    assert [(x["rec_id"], x["how"]) for x in out["log"]["recs"]] == [("A:R5", "scoped")]
    assert [(x["rec_id"], x["how"]) for x in out["insp"]["recs"]] == [("A:R5", "single")]   # 앞 문서 범위가 하나면 그대로 이어받음
    picked = {"log": [{"rec_id": "A:R6", "basis": ""}, {"rec_id": "A:R5", "basis": ""}]}
    assert {x["rec_id"] for x in scoped(raw, kinds, picked)["log"]["recs"]} == {"A:R5", "A:R6"}
    raw["log2"] = {"recs": [], "follows": [{"doc_id": "plan", "doc_no": "p"}]}       # 범위가 여럿이면 미확인
    kinds["log2"] = "maintenance"
    assert {x["how"] for x in scoped(raw, kinds)["log2"]["recs"]} == {"inherited"}


def test_scope_verify_needs_quote_in_text():
    from app.followup.docs import SynDoc
    from app.followup.scope import verify
    doc = SynDoc(doc_id="d", file="f", source="synthetic-v0", text="| 10-26 | 트롤리 전수 점검. 차륜 회전 확인 |")
    cands = [{"rec_id": "A:R6"}, {"rec_id": "A:R5"}]
    keep, dropped = verify({"recs": [{"rec_id": "A:R6", "quote": "트롤리 전수 점검. 차륜 회전"},
                                     {"rec_id": "A:R5", "quote": "모터카 장치 탑재"},
                                     {"rec_id": "B:R1", "quote": "트롤리 전수 점검"}]}, doc, cands)
    assert [r["rec_id"] for r in keep] == ["A:R6"] and len(dropped) == 2


def test_rec_status_ignores_uncertain_docs():
    from app.graph_search.temporal import status
    tl = [{"date": "2026-01-01", "kind": "plan", "verdict": None, "uncertain": False},
          {"date": "2026-02-01", "kind": "inspection", "verdict": "적합", "uncertain": True}]
    assert status([d for d in tl if not d["uncertain"]]) == "계획만 있음"

def test_relative_month_resolves_against_as_of_and_splits_published():
    from app.graph_search.link import resolve_dates
    # 작년 8월 사고 = 기준일 연도 - 1. 연도 없는 달은 기준일까지 가장 가까운 그 달
    assert resolve_dates("작년 8월 남성현-청도 사이 작업자 사망사고", "2026-03-10") == ([], ["2025-08"], [])
    assert resolve_dates("8월에 도담역 구내에서 화물열차 탈선한 건", "2025-12-01") == ([], ["2025-08"], [])
    assert resolve_dates("8월에 도담역 구내에서 화물열차 탈선한 건", "2026-03-01") == ([], ["2025-08"], [])
    assert resolve_dates("2024년 4월 18일 서울역 충돌사고", None) == (["2024-04-18"], [], [])
    # 공개·발표 날짜는 사고 날짜가 아니다
    assert resolve_dates("작년 8월에 발표된 탈선사고 보고서", "2026-03-10") == ([], [], ["2025-08"])
    # 점검·회의 날짜, 사고 말이 없는 날짜는 버린다
    assert resolve_dates("도담역 탈선 권고, 올해 9월 점검에서 미흡이었어?", "2026-10-01") == ([], [], [])
    assert resolve_dates("다음 달 3월 회의 자료", "2026-02-01") == ([], [], [])
    # 기준일보다 뒤의 달은 버린다, 기준일이 없으면 상대 날짜를 풀지 않는다
    assert resolve_dates("올해 11월 탈선사고", "2026-03-10") == ([], [], [])
    assert resolve_dates("작년 8월 탈선사고", None) == ([], [], [])


def test_link_months_and_report_numbers_make_target_missing():
    from app.graph_search.link import date_match, pinned
    l = link("작년 8월 도담역 탈선사고", CAT, "2026-03-10")
    assert l.months == ["2025-08"] and date_match("2025-08-19", l) and not date_match("2024-08-19", l)
    assert target_missing(l, [{"date_match": False, "reports": []}])      # 같은 역 다른 사고로 대신하지 않는다
    assert not target_missing(l, [{"date_match": True, "reports": []}])
    r = link("2024-8 보고서 권고", CAT)                                      # 그래프 목록에 없는 번호도 남긴다
    assert r.report_nos == ["ARAIB/R 2024-8"] and r.reports == []
    assert target_missing(r, [])
    assert target_missing(link("2024-1 보고서", CAT), [{"date_match": False, "reports": []}])
    assert not target_missing(link("2024-1 보고서", CAT), [{"date_match": False, "reports": ["258420"]}])
    assert pinned({"pub_match": True}) and not target_missing(link("작년 8월 발표된 보고서", CAT, "2026-03-10"),
                                                               [{"pub_match": True}])


def test_facts_report_number_and_cut_mark():
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import MAX_FACTS_CHARS, facts
    rec = Candidate("temporal", "Recommendation", "258420:R1", 1, start="258420",
                    data={"status": "기록 없음", "number": "4.1", "text": "권고", "report_title": "북영천-금호", "timeline": []})
    path = Candidate("metapath", "Cause", "c1", 2, path=[{"label": "Incident", "key": "I1", "show": "사고"},
                                                        {"label": "Report", "key": "258420", "show": "북영천-금호"}])
    text = facts(BranchResult("temporal", [rec, path]), {"258420": "ARAIB/R 2024-1"})
    assert "보고서 258420 보고서 번호 ARAIB/R 2024-1 북영천-금호" in text and "Report 북영천-금호 (보고서 번호 ARAIB/R 2024-1)" in text
    many = BranchResult("metapath", [Candidate("metapath", "Cause", f"c{i}", i, path=[{"label": "Cause", "key": "x" * 70}])
                                     for i in range(200)])
    cut = facts(many)
    assert len(cut) <= MAX_FACTS_CHARS and cut.endswith("빠진 줄의 사고·권고는 이 결과로 알 수 없다)")
    assert "200줄 중" in cut and "결과 일부만" not in facts(BranchResult("metapath", many.candidates[:3]))


def test_evidence_keeps_deciding_inspection_without_pushing_out_reports():
    from app.answer import prompt as P
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import Runner, evidence
    r = Runner.__new__(Runner)
    plan, work, insp = [f"p{i}" for i in range(2)], [f"w{i}" for i in range(8)], [f"i{i}" for i in range(3)]
    r.internal = {**{c: {"doc_no": "PLAN-1", "date": "2026-07-01"} for c in plan},
                  **{c: {"doc_no": "WORK-1", "date": "2026-08-01"} for c in work},
                  **{c: {"doc_no": "INSP-1", "date": "2026-09-01"} for c in insp}}
    r.report_incident, r.report_no = {"100": "I1"}, {"100": "ARAIB/R 2024-1"}
    r.ret = type("R", (), {"owner": {"a": "100", "b": "100"}})()
    r.chunk_evidence = lambda ids, published: [P.Evidence(c, "x", c, "2026-01-01", "", "", "") for c in ids]
    tl = [{"date": "2026-07-01", "kind": "plan", "doc_no": "PLAN-1", "verdict": None},
          {"date": "2026-08-01", "kind": "maintenance", "doc_no": "WORK-1", "verdict": None},
          {"date": "2026-09-01", "kind": "inspection", "doc_no": "INSP-1", "verdict": "미흡"}]
    rec = Candidate("temporal", "Recommendation", "100:R1", 1, start="100", evidence=plan + work + insp,
                    data={"status": "미흡 판정", "number": "1", "text": "t", "timeline": tl})
    published = {"100": "2026-01-01"}
    ids = [e.chunk_id for e in evidence(r, [BranchResult("temporal", [rec])], "2026-10-01", published)][1:]
    assert len(ids) == 10 and set(insp) <= set(ids) and ids == [c for c in plan + work + insp if c in ids]   # 원래 순서
    # 보고서 원문 조각은 자리를 잃지 않는다: 사내 문서끼리만 바뀐다
    vec = BranchResult("vector", [Candidate("vector", "chunk", c, i + 1, evidence=[c]) for i, c in enumerate("ab")])
    ids = [e.chunk_id for e in evidence(r, [vec, BranchResult("temporal", [rec])], "2026-10-01", published)][1:]
    assert ids[:2] == ["a", "b"] and len(ids) == 10 and "i0" in ids
    # 상태가 점검으로 정해지지 않았으면(작업 기록, 점검 전) 순서 그대로
    rec2 = Candidate("temporal", "Recommendation", "100:R2", 1, start="100", evidence=plan + work + insp,
                     data={"status": "작업 기록, 점검 전", "number": "2", "text": "t", "timeline": tl[:2]})
    ids = [e.chunk_id for e in evidence(r, [BranchResult("temporal", [rec2])], "2026-10-01", published)][1:]
    assert ids == (plan + work)[:10]


def test_prompt_block_shows_official_report_number():
    from app.answer import prompt as P
    _, user = P.build("2026-12-05", "상황", [], "2024-1 보고서 원인", [
        P.Evidence("c1", "258420", "북영천-금호 탈선", "2024-03-20", "p.3", "원인", "본문", "ARAIB/R 2024-1"),
        P.Evidence("d1", "W-1", "사내 문서", "2026-01-01", "", "작업 일지 문서", "본문")])
    assert "[1] 보고서 258420 (보고서 번호 ARAIB/R 2024-1) 「북영천-금호 탈선」" in user
    assert "[2] 보고서 W-1 「사내 문서」" in user


INSPECTION = """점검일　2025-02-06
| 점검 항목 | 기준 | 확인 방법 | 결과 | 판정 | 미흡 시 조치 요구 |
|---|---|---|---|---|---|
| 화차 기본정비·출발검사 교육 | 단독 수행 | 교육 기록 대조 | A·B 각 10개 항목 충족 | 적합 | — |
| 검지기 설치 및 전원 확인 | 출력 허용 범위 | 전압 기록 확인 | 허용 범위 기록 없음 | 미흡 | 사양서 대조 |
| 모의 경보 통보 및 감시 복귀 | 복창 확인 | 수신 결과 확인 | 2회 모두 수신 | 적합 | — |

종합 판정　미흡 (전체 3개 항목 중 미흡 1개)
"""


def test_inspection_rows_read_item_verdicts():
    from app.followup.docs import inspection_rows
    rows = inspection_rows(INSPECTION)
    assert [(r["item"], r["verdict"]) for r in rows] == [
        ("화차 기본정비·출발검사 교육", "적합"), ("검지기 설치 및 전원 확인", "미흡"), ("모의 경보 통보 및 감시 복귀", "적합")]


def test_scope_verify_gives_each_rec_its_own_inspection_verdict():
    """261009: 종합 판정 미흡이 교육 권고(항목 적합)까지 퍼지지 않게, 권고를 점검한 행의 판정을 쓴다."""
    from app.followup.docs import SynDoc
    from app.followup.scope import verify
    doc = SynDoc(doc_id="d", file="f", source="synthetic-v0", text=INSPECTION, kind="inspection", verdict="미흡")
    cands = [{"rec_id": "A:R4"}, {"rec_id": "A:R5"}]
    keep, _ = verify({"recs": [
        {"rec_id": "A:R4", "quotes": ["화차 기본정비·출발검사 교육"]},
        {"rec_id": "A:R5", "quotes": ["검지기 설치 및 전원 확인", "모의 경보 통보 및 감시 복귀"]}]}, doc, cands)
    got = {r["rec_id"]: r["verdict"] for r in keep}
    assert got == {"A:R4": "적합", "A:R5": "미흡"}


def test_parent_verify_needs_both_quotes_and_one_parent_per_passage():
    """앞 문서는 현재·앞 문서 양쪽 구절이 원문에 있어야 하고, 같은 현재 구절에 두 계획이 걸리면 대응이 큰 하나만 남긴다."""
    from app.followup.docs import SynDoc
    from app.followup.parent import verify
    doc = SynDoc(doc_id="d", file="f", source="synthetic-v0", date="2025-01-10", kind="maintenance",
                 text="구매검사 기준에 제조 로트별 표본 식별 및 유격 실측값 기록 항목을 반영했다. 분당선 케이블헤드 체결부를 점검했다.")
    right = SynDoc(doc_id="p1", file="f1", source="synthetic-v0", date="2024-11-18", doc_no="A-안전-2024-0716",
                   text="분석 결과에 따라 구매검사 기준과 화차 정비지침의 검사·교체 기준을 개정한다.")
    similar = SynDoc(doc_id="p2", file="f2", source="synthetic-v0", date="2024-08-11", doc_no="A-안전-2024-0649",
                     text="화차 정비지침에 차축 베어링의 회전 소음·진동 점검 방법을 반영한다.")
    other = SynDoc(doc_id="p3", file="f3", source="synthetic-v0", date="2024-09-12", doc_no="A-안전-2025-1154",
                   text="케이블헤드 체결부를 개정 기준에 따라 점검한다.")
    late = SynDoc(doc_id="p4", file="f4", source="synthetic-v0", date="2025-02-01", doc_no="A-안전-2025-0100",
                  text="케이블헤드 체결부를 개정 기준에 따라 점검한다.")
    cur = "구매검사 기준에 제조 로트별 표본 식별 및 유격 실측값 기록 항목을 반영했다"
    out = {"follows": [
        {"doc_no": "A-안전-2024-0716", "current_quote": cur, "prior_quote": "구매검사 기준과 화차 정비지침의 검사·교체 기준을 개정한다"},
        {"doc_no": "A-안전-2024-0649", "current_quote": cur, "prior_quote": "화차 정비지침에 차축 베어링의 회전 소음·진동 점검 방법"},
        {"doc_no": "A-안전-2025-1154", "current_quote": "분당선 케이블헤드 체결부를 점검했다", "prior_quote": "케이블헤드 체결부를 개정 기준에 따라 점검한다"},
        {"doc_no": "A-안전-2025-0100", "current_quote": "분당선 케이블헤드 체결부를 점검했다", "prior_quote": "케이블헤드 체결부를 개정 기준에 따라 점검한다"},
        {"doc_no": "A-안전-2024-0716", "current_quote": "원문에 없는 구절입니다 정말로", "prior_quote": "구매검사 기준과 화차 정비지침"},
    ]}
    keep, dropped = verify(out, doc, [right, similar, other, late])
    assert sorted(f["doc_no"] for f in keep) == ["A-안전-2024-0716", "A-안전-2025-1154"]
    assert len(dropped) == 3


def test_scope_verify_keeps_document_verdict_when_a_failed_item_is_unclaimed():
    """미흡 행을 어느 권고에도 배정하지 않았으면 나누지 않는다(빠뜨린 미흡 때문에 적합으로 보이지 않게)."""
    from app.followup.docs import SynDoc
    from app.followup.scope import verify
    doc = SynDoc(doc_id="d", file="f", source="synthetic-v0", text=INSPECTION, kind="inspection", verdict="미흡")
    keep, _ = verify({"recs": [{"rec_id": "A:R4", "quotes": ["화차 기본정비·출발검사 교육"]}]}, doc, [{"rec_id": "A:R4"}])
    assert keep[0]["verdict"] == "미흡"


def test_link_internal_doc_numbers_and_strong_candidates():
    from app.graph_search.link import strong
    l = link("화차 정비·운행안전 개선계획(코레일-안전-2024-0706)과 철도공단-점검-2025-0526 이행 현황", CAT)
    assert l.doc_nos == ["코레일-안전-2024-0706", "철도공단-점검-2025-0526"]
    assert l.reports == [] and l.report_nos == []                    # 사내 문서 번호는 보고서 번호가 아니다
    assert strong({"places": ["도담역"]}) and strong({"date_match": True}) and strong({"reports": ["268424"]})
    assert not strong({"places": [], "orgs": ["한국철도공사"]}) and not strong(None)


def test_pick_doc_needs_similarity_and_margin_over_other_incidents():
    from app.graph_search.link import pick_doc
    chain = [{"doc_no": "P", "sim": 0.75, "incidents": ["I1"]}, {"doc_no": "W", "sim": 0.74, "incidents": ["I1"]}]
    assert pick_doc(chain + [{"doc_no": "X", "sim": 0.70, "incidents": ["I2"]}])["doc_no"] == "P"   # 같은 연쇄는 경쟁 안 함
    assert pick_doc(chain + [{"doc_no": "X", "sim": 0.73, "incidents": ["I2"]}]) is None            # 다른 사고와 너무 가깝다
    assert pick_doc([{"doc_no": "P", "sim": 0.65, "incidents": ["I1"]}]) is None                     # 유사도가 낮다
    assert pick_doc([]) is None


def test_keep_deciding_keeps_work_log_before_deciding_inspection():
    from app.answer import prompt as P
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import Runner, evidence
    r = Runner.__new__(Runner)
    plan, work, insp = [f"p{i}" for i in range(8)], [f"w{i}" for i in range(3)], [f"i{i}" for i in range(6)]
    r.internal = {**{c: {"doc_no": "PLAN-1", "date": "2026-07-01"} for c in plan},
                  **{c: {"doc_no": "WORK-1", "date": "2026-08-01"} for c in work},
                  **{c: {"doc_no": "INSP-1", "date": "2026-09-01"} for c in insp}}
    r.report_incident, r.report_no = {}, {}
    r.ret = type("R", (), {"owner": {}})()
    r.chunk_evidence = lambda ids, published: [P.Evidence(c, "x", c, "2026-01-01", "", "", "") for c in ids]
    tl = [{"date": "2026-07-01", "kind": "plan", "doc_no": "PLAN-1", "verdict": None},
          {"date": "2026-08-01", "kind": "maintenance", "doc_no": "WORK-1", "verdict": None},
          {"date": "2026-09-01", "kind": "inspection", "doc_no": "INSP-1", "verdict": "미흡"}]
    rec = Candidate("temporal", "Recommendation", "100:R1", 1, start="100", evidence=plan + work + insp,
                    data={"status": "미흡 판정", "number": "1", "text": "t", "timeline": tl})
    ids = [e.chunk_id for e in evidence(r, [BranchResult("temporal", [rec])], "2026-10-01", {})][1:]
    assert len(ids) == 10 and {"w0", "w1"} <= set(ids) and sum(c.startswith("i") for c in ids) == 5
    assert ids == [c for c in plan + work + insp if c in ids]                                       # 원래 순서


def test_temporal_evidence_reserves_slots_for_distinct_short_documents():
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import Runner, evidence
    r = Runner.__new__(Runner)
    ids = [f"p{i}" for i in range(10)] + ["work"]
    r.internal = {c: {"doc_id": "plan", "doc_no": "P", "date": "2026-01-01", "text": "계획 내용 " * 10,
                      "title": "계획", "kind": "plan"} for c in ids[:-1]}
    r.internal["work"] = {"doc_id": "work", "doc_no": "W", "date": "2026-01-01", "text": "작업 내용 " * 10,
                          "title": "작업", "kind": "maintenance"}
    r.doc_chunks = {"plan": ids[:-1], "work": ["work"]}
    r.report_incident, r.report_no = {}, {}
    r.ret = type("R", (), {"owner": {}, "by_id": {}})()
    rec = Candidate("temporal", "Recommendation", "R", 1, evidence=ids,
                    data={"status": "계획만 있음", "number": "1", "text": "t", "timeline": []})
    result = evidence(r, [BranchResult("temporal", [rec])], "2026-12-01", {})
    assert {e.board_id for e in result} >= {"P", "W"}


def test_sub_items_reads_lines_under_recommendation_until_next_number():
    from app.followup.scope import sub_items
    chunk = ("4.3.1 필터 규격서에 난연재료를 반영할 것\n4.3.2 재난 안전 관련 기관과 다음 사항에 대해 개선 방안을 마련할 것\n"
             "- 소방 시설물 정보를 상호 공유할 것\n- 재난안전통신망 공동 훈련을 시행할 것\n4.3.3 매뉴얼을 개선할 것")
    assert sub_items("4.3.2 재난 안전 관련 기관과 다음 사항에 대해 개선 방안을 마련할 것", chunk) == [
        "- 소방 시설물 정보를 상호 공유할 것", "- 재난안전통신망 공동 훈련을 시행할 것"]
    assert sub_items("4.3.3 매뉴얼을 개선할 것", chunk) == []
    assert sub_items("없는 권고", chunk) == []


def test_status_evidence_takes_quoted_chunks():
    """작업 일지는 이 권고를 다뤘다고 인용된 조각을 싣고, 섞인 다른 작업 조각은 싣지 않는다(vd-14). 점검표는 제출기한 조각도."""
    from app.graph_search.temporal import _evidence
    ch = lambda i, t: {"id": f"c{i}", "order": i, "text": t}
    log = {"kind": "maintenance", "quotes": ["외부업체 모터카 열차운행기록장치 탑재"],
           "chunks": [ch(0, "일지"), ch(1, "문서번호"), ch(2, "| 10-24 | 외부업체 모터카 열차운행기록장치 탑재 확인 |"),
                      ch(3, "| 11-02 | 분당선 전동차 케이블헤드 세척 |")]}
    assert _evidence(log) == ["c0", "c1", "c2"]
    insp = {"kind": "inspection", "quotes": ["2호차 마모판 보완 후 체결 확인"],
            "chunks": [ch(0, "점검표"), ch(1, "문서번호"), ch(2, "| 차량 식별 | 적합 |"),
                       ch(3, "| 2호차 마모판 보완 후 체결 확인 | 미흡 |"), ch(4, "조치 결과 제출기한　2026-09-25")]}
    assert _evidence(insp) == ["c0", "c1", "c3", "c4"]
    plan = {"kind": "plan", "quotes": [], "chunks": [ch(0, "계획"), ch(1, "번호"), ch(2, "본문"), ch(3, "판정 기준")]}
    assert _evidence(plan) == ["c0", "c1", "c3"]


def test_evidence_keeps_fail_rows_of_inspection():
    from app.graph_search.temporal import _evidence
    ch = lambda i, t: {"id": f"c{i}", "order": i, "text": t}
    d = {"kind": "inspection", "quotes": ["인용된 적합 행 내용입니다"],
         "chunks": [ch(0, "머리"), ch(1, "번호"), ch(2, "| 인용된 적합 행 내용입니다 | 적합 |"),
                    ch(3, "| 계량기 교정 확인 곤란 | 미흡 | 보완할 것 |"), ch(4, "| 다른 행 | 적합 |"), ch(5, "제출기한 2026-09-25")]}
    assert _evidence(d) == ["c0", "c1", "c2", "c3", "c5"]


def test_spread_recs_round_robin_internal_slots():
    from types import SimpleNamespace
    from app.route.manual import spread_recs
    ids = ["p0", "w1", "w2", "w3", "w4", "w5", "w6"]
    runner = SimpleNamespace(internal={c: {} for c in ids})
    src = lambda k: [{"branch": "temporal", "kind": "Recommendation", "key": k}]
    sources = {"p0": src("R1"), "w1": src("R5"), "w2": src("R5"), "w3": src("R5"), "w4": src("R6"), "w5": src("R7"), "w6": src("R7")}
    out = spread_recs(runner, ids, sources, 4)
    assert set(out[:4]) == {"p0", "w1", "w4", "w5"}      # 권고마다 한 조각씩 먼저
    assert sorted(out) == sorted(ids)


def test_split_other_detaches_only_later_cue_sentence():
    from app.graph_search.link import split_other
    q = "2023년 경부선 신탄진~매포 사이 탈선 원인이 뭔가요? 같은 구간에서 2016년에 난 사고와는 구분해 주세요."
    main, other = split_other(q)
    assert main == "2023년 경부선 신탄진~매포 사이 탈선 원인이 뭔가요?"
    assert other.startswith("같은 구간에서")
    # 첫 문장에만 신호 말이 있으면 떼지 않는다
    q2 = "상계역 충돌과 다른 사고를 구분해 원인을 알려 주세요."
    assert split_other(q2) == (q2, None)
    q3 = "청량신호소 탈선 원인을 정리해 주세요."
    assert split_other(q3) == (q3, None)


def test_same_spot_and_train_cues():
    from app.graph_search.link import SAME_SPOT, TRAIN
    assert SAME_SPOT.search("같은 구간에서 화물열차가")
    assert not SAME_SPOT.search("같은 해 경부고속선")
    assert sorted(set(TRAIN.findall("4호선 구간에서 회송열차가 탈선"))) == ["회송"]


def test_drop_titles_keeps_lone_title_and_report_chunks():
    from types import SimpleNamespace
    from app.route.manual import drop_titles
    internal = {"t": {"doc_no": "A", "text": "현장 정비 작업 일지"}, "h": {"doc_no": "A", "text": "문서번호 A 작성일 2026-11-06 " + "x" * 50},
                "r": {"doc_no": "A", "text": "| 10-24 | 작업 |"}, "solo": {"doc_no": "B", "text": "점검표"}}
    runner = SimpleNamespace(internal=internal)
    assert drop_titles(runner, ["rep1", "t", "h", "r", "solo"]) == ["rep1", "h", "r", "solo"]


def test_status_ignores_inspection_without_verdict():
    from app.graph_search.temporal import status
    plan = {"date": "2026-01-01", "kind": "plan", "verdict": None}
    work = {"date": "2026-02-01", "kind": "maintenance", "verdict": None}
    unread = {"date": "2026-03-01", "kind": "inspection", "verdict": None}
    assert status([plan, work, unread]) == "작업 기록, 점검 전"     # 판정을 못 읽었다고 미흡으로 단정하지 않는다
    assert status([plan, work, {**unread, "verdict": "미흡"}]) == "미흡 판정"
    assert status([plan, work, {**unread, "verdict": "적합"}, {**unread, "date": "2026-04-01"}]).startswith("점검 적합")


def test_followup_reload_stops_when_result_file_missing(monkeypatch, tmp_path):
    import pytest
    import app.followup.load as L
    monkeypatch.setattr(L, "SCOPES", tmp_path / "missing_scope.jsonl")
    with pytest.raises(SystemExit, match="missing_scope"):
        L.require_results()
    L.require_results(allow_old=True)   # 비교 실험은 명시적으로 켤 때만


def test_verify_org_names_follow_graph_rules():
    from app.verify.rules import _norm
    assert _norm("건설교통부") == _norm("국토해양부") == "국토교통부"   # 그래프 적재(graph/orgs.py)와 같은 정식 이름
    assert _norm("대구도시철도공사") == "대구교통공사"
    assert _norm("공사") == "공사"   # 줄임말은 보고서의 '이하' 정의로 푼다
