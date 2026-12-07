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


def test_relative_accident_month_does_not_match_old_accident():
    linked = link('작년 8월 남성현 사고 권고', CAT, '2026-03-10')
    assert linked.date_prefixes == ['2025-08']
    assert target_missing(linked, [{'date_match': False}])
    assert not target_missing(linked, [{'date_match': True}])
    assert link('작년 8월 공개된 사고 보고서', CAT, '2026-03-10').date_prefixes == []
    assert link('작년 8월 사고', CAT).date_prefixes == []


def test_temporal_status_from_timeline():
    from app.graph_search.temporal import status
    d = lambda date, kind, verdict=None: {"date": date, "kind": kind, "verdict": verdict}
    assert status([]) == "기록 없음"
    assert status([d("2025-01-01", "plan"), d("2025-02-01", "regulation")]) == "계획만 있음"
    assert status([d("2025-01-01", "plan"), d("2025-02-01", "maintenance")]) == "작업 기록, 점검 전"
    tl = [d("2025-01-01", "plan"), d("2025-02-01", "maintenance"), d("2025-03-01", "inspection", "미흡")]
    assert status(tl) == "미흡 판정"
    assert status(tl + [d("2025-04-01", "maintenance")]) == "재조치 중"
    assert status(tl + [d("2025-04-01", "maintenance"), d("2025-05-01", "inspection", "적합")]) == "점검 적합(점검 범위만 확인)"


def test_occurrence_years_counts_incidents_and_reports_separately():
    from app.route.manual import occurrence_years
    rows = [{'incident_id': 'I1', 'accident_date': '2024-02-02', 'report_ids': ['a', 'b']},
            {'incident_id': 'I1', 'accident_date': '2024-02-02', 'report_ids': ['b']},
            {'incident_id': 'I2', 'accident_date': None, 'report_ids': ['c']}]
    assert occurrence_years(rows) == '2024: 사고 1건·보고서 2건; 미상: 사고 1건·보고서 1건'


def test_multi_recommendation_plan_does_not_inherit_unscoped_work():
    from app.graph_search.temporal import scoped_docs
    plan = {"doc_id": "plan", "direct_recs": ["r1", "r2"]}
    work = {"doc_id": "work", "direct_recs": []}
    paths = [{"root": "plan", "root_recs": ["r1", "r2"], "docs": [plan, work]}]
    confirmed, uncertain = scoped_docs(paths, "r1")
    assert [d['doc_id'] for d in confirmed] == ['plan']
    assert [d['doc_id'] for d in uncertain] == ['work']
    work['direct_recs'] = ['r2']
    assert [d['doc_id'] for d in scoped_docs(paths, 'r2')[0]] == ['plan', 'work']
    assert [d['doc_id'] for d in scoped_docs(paths, 'r1')[0]] == ['plan']
    work['direct_recs'] = []
    paths[0]['root_recs'] = ['r1']
    assert [d['doc_id'] for d in scoped_docs(paths, 'r1')[0]] == ['plan', 'work']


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
    assert start_incident(traces) == "I1"
    assert start_incident([{"branch": "metapath:causes", "seeds": ["I1"], "missing": True}]) is None
    assert start_incident([{"branch": "similar", "seeds": ["I1"], "missing": False}]) is None
    assert start_incident([{"branch": "metapath:causes", "seeds": ["I1", "I2"], "starts": ["I1", "I2"], "missing": False}]) is None


def test_temporal_evidence_keeps_inspection_verdict_ahead_of_long_maintenance():
    from app.answer import prompt as P
    from app.graph_search.result import BranchResult, Candidate
    from app.route.manual import Runner, evidence
    r = Runner.__new__(Runner)
    ids = [f'm{i}' for i in range(10)] + ['inspection_header', 'inspection_verdict']
    r.internal = {c: {'date': '2025-01-01', 'doc_no': 'maintenance', 'kind': 'maintenance', 'text': '작업'} for c in ids[:10]}
    r.internal.update({c: {'date': '2025-01-01', 'doc_no': 'inspection', 'kind': 'inspection',
                           'text': '판정 미흡' if c.endswith('verdict') else '표지'} for c in ids[10:]})
    r.ret = type('R', (), {'owner': {}})()
    r.report_incident = {}
    r.chunk_evidence = lambda values, published: [P.Evidence(c, r.internal[c]['doc_no'], c, '2025-01-01', '', '', '') for c in values]
    temporal = BranchResult('temporal', [Candidate('temporal', 'chunk', 'x', 1, evidence=ids)])
    ev = evidence(r, [temporal], '2025-06-30', {})
    assert ev[1].chunk_id == 'inspection_verdict'
    assert 'm0' in [e.chunk_id for e in ev] and len(ev) == 11


def test_followup_expansion_is_time_filtered_and_requires_plan():
    from app.retrieval.keyword import Hit
    from app.route.manual import Runner
    calls = []
    class Result:
        def data(self):
            return [{'doc_no': 'later'}]
    class Session:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def run(self, query, **params):
            calls.append((query, params))
            return Result()
    runner = Runner.__new__(Runner)
    runner.drv = type('Driver', (), {'session': lambda self: Session()})()
    runner.internal = {'p': {'doc_id': 'plan1', 'kind': 'plan'}, 'i': {'doc_id': 'inspection', 'kind': 'inspection'}}
    assert runner.related_followups([Hit('i', 1, 1)], '2025-01-01') == [] and not calls
    assert runner.related_followups([Hit('p', 1, 1)], '2025-01-01') == [{'doc_no': 'later'}]
    assert calls[0][1]['roots'] == ['plan1'] and calls[0][1]['as_of'] == '2025-01-01'
    assert 'all(n IN nodes(p)' in calls[0][0]


def test_truncated_graph_facts_are_marked():
    from app.graph_search.result import BranchResult
    from app.route.manual import facts
    assert '결과 일부 생략' in facts(BranchResult('aggregate', [], ['가' * 7000]))
