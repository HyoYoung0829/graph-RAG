import json

from app.text2cypher import score as score_mod
from app.text2cypher.gold import ids_in
from app.text2cypher.run import WRITE, build_user


def test_ids_in_finds_ids_anywhere_in_rows():
    rows = [{"r": "269581", "cs": ["269581:C1", "269581:C2"], "i": {"id": "I269581"}, "n": 3, "t": "268424 아님"}]
    assert ids_in(rows, "reports") == {"269581"}
    assert ids_in(rows, "causes") == {"269581:C1", "269581:C2"}
    assert ids_in(rows, "incidents") == {"I269581"}
    assert ids_in(rows, "recs") == set()


def test_write_guard_ignores_words_inside_strings():
    import re
    strip = lambda c: re.sub(r"'[^']*'|\"[^\"]*\"", "''", c)
    assert WRITE.search(strip("MATCH (n) SET n.x = 1 RETURN n"))
    assert WRITE.search(strip("MATCH (n) DETACH DELETE n"))
    assert WRITE.search(strip("CALL db.labels()"))
    assert not WRITE.search(strip("MATCH (n:Place) WHERE n.name = 'CREATE' RETURN n.name AS name"))
    assert not WRITE.search(strip("MATCH (r:Report) WHERE r.published_date <= '2025-11-06' RETURN r.report_id AS id"))


def test_build_user_has_as_of_context_and_previous_questions():
    u = build_user({"question": "이전에도 문제가 되었었나??", "as_of": "2025-11-06", "context": "용산역 구내 화물열차 탈선",
                    "previous": ["사고 원인은??"]})
    assert u.index("[기준일]") < u.index("[사용자 상황]") < u.index("[같은 대화의 앞 질문]") < u.index("[질문]")
    assert "2025-11-06" in u and "- 사고 원인은??" in u


def test_score_exact_recall_and_empty(tmp_path, monkeypatch):
    gold = [
        {"id": "a", "kind": "reports", "match": "exact", "expected_ids": ["111111", "222222"]},
        {"id": "b", "kind": "incidents", "match": "recall", "expected_ids": ["I111111"]},
        {"id": "c", "kind": "causes", "match": "exact", "expected_ids": []},
        {"id": "d", "kind": "causes", "match": "exact", "expected_ids": []},
        {"id": "e", "kind": "reports", "match": "exact", "expected_ids": ["111111"]},
    ]
    preds = [
        {"id": "a", "status": "ok", "rows": [{"r": ["111111", "222222"]}]},
        {"id": "b", "status": "ok", "rows": [{"i": "I111111"}, {"i": "I333333"}]},
        {"id": "c", "status": "no_query", "rows": []},
        {"id": "d", "status": "ok", "rows": [{"c": "333333:C1"}]},
        {"id": "e", "status": "error", "rows": [], "error": "SyntaxError"},
    ]
    g, p = tmp_path / "gold.jsonl", tmp_path / "pred.jsonl"
    g.write_text("".join(json.dumps(x) + "\n" for x in gold), encoding="utf-8")
    p.write_text("".join(json.dumps(x) + "\n" for x in preds), encoding="utf-8")
    monkeypatch.setattr(score_mod, "GOLD", g)
    rows, s = score_mod.score(p)
    assert [r["correct"] for r in rows] == [True, True, True, False, False]
    assert rows[1]["extra"] == ["I333333"]
    assert s == {"n": 5, "executed": 3, "correct": 3, "no_query": 1, "errors": 1}


def test_slots_clean_and_build():
    from app.text2cypher.slots import build_cypher, clean
    cat = {"places": {"용산역"}, "lines": set(), "rec_orgs": {"한국철도공사"}, "report_nos": set(), "accident_types": {"탈선"}}
    c, notes = clean({"target": "causes", "date_basis": "published", "date_from": "2026-07-01", "date_to": "2026-09-30",
                      "places": ["용산역", "없는역"], "accident_type": "탈선", "freight": True, "cause_kind": "주원인"}, cat)
    assert c["places"] == ["용산역"] and notes
    cy, params = build_cypher(c, "2026-12-04")
    assert "rep.published_date >= $date_from" in cy and "i.accident_date" not in cy
    assert "c.kind = '주원인'" in cy and "rep.published_date <= $as_of" in cy
    assert params == {"as_of": "2026-12-04", "date_from": "2026-07-01", "date_to": "2026-09-30",
                      "accident_type": "탈선", "freight": True, "places": ["용산역"]}
    c2, _ = clean({"target": "x", "date_from": "2020-01-01"}, cat)
    assert c2["target"] == "reports" and c2["date_basis"] == "accident"
    # 조건 값은 쿼리 글에 들어가지 않고 매개변수로만 간다
    cy3, p3 = build_cypher({"target": "recs", "rec_orgs": ["O'Neil' }) DETACH DELETE (n"], "freight": False}, None)
    assert "O'Neil" not in cy3 and p3["rec_orgs"] == ["O'Neil' }) DETACH DELETE (n"] and p3["freight"] is False
    assert not WRITE.search(cy3)


def test_carry_basis_over_follow_up():
    from app.text2cypher.slots import carry_view, inherit_basis
    prev = {"target": "incidents", "date_basis": "published", "date_from": "2026-10-01", "date_to": "2026-12-31",
            "freight": None, "places": [], "interpretation": "이번 분기 통계"}
    assert carry_view(prev) == {"target": "incidents", "date_basis": "published",
                                "date_from": "2026-10-01", "date_to": "2026-12-31"}
    follow = {**carry_view(prev), "date_basis": "accident", "freight": True}
    c, note = inherit_basis(prev, follow, "그중 화물열차 사고는 어디였어?")
    assert c["date_basis"] == "published" and c["freight"] is True and note
    # 기준을 바꾸라는 말이 있으면 바꾼 대로 둔다
    assert inherit_basis(prev, follow, "그중 그 기간에 발생한 화물열차 사고는?") == (follow, None)
    # 기간이 바뀌면 손대지 않는다
    moved = {**follow, "date_from": "2026-01-01"}
    assert inherit_basis(prev, moved, "올해 전체로 보면?") == (moved, None)
    # 앞 조건이 없으면 그대로
    assert inherit_basis(None, follow, "그중 화물") == (follow, None)


def test_build_user_shows_previous_conditions():
    u = build_user({"question": "그중 화물?", "previous": ["이번 분기 통계"],
                    "previous_conditions": {"date_basis": "published"}})
    assert "[앞 질문에서 정한 조건]" in u and '"published"' in u
    assert "[앞 질문에서 정한 조건]" not in build_user({"question": "q"})


def test_unmatched_names_stop_the_query():
    from app.text2cypher.slots import clean, unmatched, unmatched_note
    cat = {"places": {"용산역"}, "lines": set(), "rec_orgs": set(), "report_nos": set(), "accident_types": set()}
    raw = {"target": "incidents", "places": ["없는역"], "rec_orgs": []}
    c, _ = clean(raw, cat)
    miss = unmatched(raw, c)
    assert c["places"] == [] and miss == {"places": ["없는역"]}
    assert "없는역" in unmatched_note(miss)
    # 일부만 남아도 조회하지 않는다: 남은 이름만 센 수가 두 곳의 수처럼 나가지 않게
    raw2 = {"target": "incidents", "places": ["용산역", "없는역"]}
    c2, _ = clean(raw2, cat)
    assert c2["places"] == ["용산역"] and unmatched(raw2, c2) == {"places": ["없는역"]}
    # 모두 그래프에 있으면 그대로 조회한다(정확 일치만 남기므로 남은 값은 댄 이름 그대로)
    raw3 = {"target": "incidents", "places": ["용산역"], "lines": []}
    assert unmatched(raw3, clean(raw3, cat)[0]) == {}
    # 같은 이름을 두 번 적은 것은 버린 것이 아니다
    raw4 = {"target": "incidents", "places": ["용산역", "용산역"]}
    assert unmatched(raw4, clean(raw4, cat)[0]) == {}
    assert unmatched(None, None) == {}


def test_carry_keeps_report_numbers_flags_and_not_freight():
    from app.text2cypher.slots import carry_view
    c = {"target": "recs", "report_nos": ["ARAIB/R 2021-1"], "urgent_only": True, "final_only": False, "freight": False}
    assert carry_view(c) == {"target": "recs", "report_nos": ["ARAIB/R 2021-1"], "urgent_only": True, "freight": False}


class _Rec:
    def __init__(self, i):
        self.i = i

    def data(self):
        return {"n": self.i}


class _Drv:
    """execute()가 쓰는 만큼만 흉내 낸 드라이버. rows개 행을 돌려주거나 fail이면 오류를 낸다."""

    def __init__(self, rows=0, fail=False):
        self.rows, self.fail, self.params = rows, fail, None

    def session(self):
        drv = self

        class S:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute_read(self, work):
                class Tx:
                    def run(self, cypher, params):
                        drv.params = params
                        if drv.fail:
                            raise RuntimeError("timeout")
                        return (_Rec(i) for i in range(drv.rows))
                return work(Tx())
        return S()


def test_execute_reports_truncation_and_errors():
    from app.text2cypher.run import execute
    assert execute(_Drv(rows=3), "MATCH (n) RETURN n", max_rows=3) == \
        {"status": "ok", "rows": [{"n": 0}, {"n": 1}, {"n": 2}], "error": "", "truncated": False}
    r = execute(_Drv(rows=4), "MATCH (n) RETURN n", max_rows=3)
    assert r["truncated"] is True and len(r["rows"]) == 3
    assert execute(_Drv(fail=True), "MATCH (n) RETURN n")["status"] == "error"
    d = _Drv(rows=1)
    execute(d, "MATCH (n) WHERE n.x = $x RETURN n", {"x": 1})
    assert d.params == {"x": 1}


_CAT = {"places": {"용산역"}, "lines": set(), "rec_orgs": {"한국철도공사"}, "report_nos": set(), "accident_types": {"탈선"}}


def test_subsets_narrow_the_first_set_with_their_own_date_basis():
    """vd-17: 공개일 2025년 집합 안에서 발생일 2025년을 따로 센다. 첫째 칸의 기준을 바꿔 쓰지 않는다."""
    from app.text2cypher.slots import build_cypher, clean
    raw = {"target": "reports", "date_basis": "published", "date_from": "2025-01-01", "date_to": "2025-12-31",
           "subsets": [{"label": "그중 2025년 발생", "within": True, "date_basis": "accident",
                        "date_from": "2025-01-01", "date_to": "2025-12-31"}]}
    c, _ = clean(raw, _CAT)
    cy, params = build_cypher(c, "2026-01-15", c["subsets"][0])
    assert "rep.published_date >= $date_from" in cy and "i.accident_date >= $date_from_s" in cy
    assert params["date_from"] == params["date_from_s"] == "2025-01-01"
    # 첫째 집합의 쿼리는 둘째 조건 없이 그대로
    cy1, p1 = build_cypher(c, "2026-01-15")
    assert "accident_date >=" not in cy1 and "date_from_s" not in p1


def test_separate_subset_does_not_inherit_first_conditions():
    from app.text2cypher.slots import build_cypher, clean
    raw = {"target": "incidents", "freight": True, "subsets": [
        {"label": "따로 2024년 발생", "within": False, "date_basis": "accident", "date_from": "2024-01-01", "date_to": "2024-12-31"}]}
    c, _ = clean(raw, _CAT)
    cy, params = build_cypher(c, None, c["subsets"][0])
    assert "i.freight" not in cy and params == {"date_from_s": "2024-01-01", "date_to_s": "2024-12-31"}


def test_subset_recs_filters_and_empty_subsets():
    from app.text2cypher.slots import build_cypher, clean
    raw = {"target": "recs", "rec_orgs": ["한국철도공사"], "subsets": [
        {"label": "그중 긴급", "within": True, "urgent_only": True}, {"label": "조건 없음", "within": True}, "깨진 값"]}
    c, notes = clean(raw, _CAT)
    assert [s["label"] for s in c["subsets"]] == ["그중 긴급"] and any("조건 없음" in n for n in notes)
    cy, params = build_cypher(c, None, c["subsets"][0])
    assert "x.urgent = true" in cy and "$rec_orgs" in cy and params["rec_orgs"] == ["한국철도공사"]


def test_subset_with_unknown_name_is_not_counted():
    from app.text2cypher.slots import clean, run_subsets, subset_notes
    raw = {"target": "incidents", "subsets": [{"label": "가상역", "within": True, "places": ["가상역"]}]}
    c, _ = clean(raw, _CAT)
    subs = run_subsets(None, c, None, 10)   # 조회하지 않으므로 드라이버가 필요 없다
    assert subs[0]["status"] == "unmatched"
    assert "알 수 없다" in subset_notes(subs, "incidents")[0]


def test_subset_notes_count_distinct_incidents():
    from app.text2cypher.slots import subset_notes
    subs = [{"label": "그중 화물", "within": True, "conditions": {"freight": True}, "status": "ok", "truncated": False,
             "rows": [{"incident_id": "I000001", "report_ids": ["000001", "000002"]}, {"incident_id": "I000003", "report_ids": ["000003"]}]},
            {"label": "그중 2025년 발생", "within": True, "conditions": {}, "status": "ok", "truncated": False, "rows": []}]
    a, b = subset_notes(subs, "incidents")
    assert "사고 2건, 보고서 3건" in a and "0건" in b and "없다" in b


def test_urgent_and_org_apply_to_incident_sets_and_recs_carry_incident_ids():
    """edge-13: "긴급권고가 나온 사고"를 사고 집합으로 물어도 긴급권고 조건이 걸린다. 권고 결과에는 사고 ID가 실린다."""
    from app.text2cypher.slots import build_cypher
    cy, p = build_cypher({"target": "incidents", "urgent_only": True}, None)
    assert "EXISTS { MATCH (rep)-[:ISSUED]->(:Recommendation {urgent: true}) }" in cy and p == {}
    cy, p = build_cypher({"target": "incidents", "urgent_only": True, "rec_orgs": ["한국철도공사"]}, None)
    assert cy.count("EXISTS") == 1 and "{urgent: true})-[:TO]->(o:Organization) WHERE o.name IN $rec_orgs" in cy
    cy, _ = build_cypher({"target": "recs"}, None)
    assert "i.incident_id AS incident_id" in cy


def test_parse_reads_first_object_when_extra_text_follows():
    from app.text2cypher.run import _parse
    assert _parse('{"target": "incidents", "subsets": [{"label": "a"}]}"}') == {"target": "incidents", "subsets": [{"label": "a"}]}
    assert _parse("형식 없음") is None


def test_separate_subset_without_period_takes_first_period():
    from app.text2cypher.slots import clean
    raw = {"target": "incidents", "date_basis": "published", "date_from": "2020-01-01", "accident_type": "탈선",
           "subsets": [{"label": "화물열차", "within": False, "freight": True},
                       {"label": "2019년 발생", "within": False, "date_basis": "accident", "date_from": "2019-01-01", "date_to": "2019-12-31"}]}
    c, notes = clean(raw, _CAT)
    assert c["subsets"][0]["cond"] == {"freight": True, "date_basis": "published", "date_from": "2020-01-01"}
    assert c["subsets"][1]["cond"]["date_basis"] == "accident" and any("이어받음" in n for n in notes)


def test_recommendation_required_filters_same_report_and_carries():
    """edge-11: "권고가 나온 사고"는 같은 보고서에 권고가 있는 사고만. 이어 묻기·둘째 집합에도 넘어간다(slots-v7)."""
    from app.text2cypher.slots import build_cypher, carry_view, clean
    raw = {"target": "incidents", "recommendation_required": True, "date_basis": "published",
           "date_from": "2018-01-01", "date_to": "2018-12-31",
           "subsets": [{"label": "그중 탈선", "within": True, "accident_type": "탈선", "recommendation_required": True}]}
    c, _ = clean(raw, _CAT)
    assert carry_view(c)["recommendation_required"] is True
    assert c["subsets"][0]["cond"]["recommendation_required"] is True
    cy, _ = build_cypher(c, "2018-12-31")
    assert "EXISTS { MATCH (rep)-[:ISSUED]->(:Recommendation) }" in cy and "rep.published_date <= $as_of" in cy
    assert "EXISTS" not in build_cypher({"target": "incidents"}, None)[0]
    # 글자 "false"를 참으로 읽지 않는다
    c2, _ = clean({"target": "incidents", "recommendation_required": "false"}, _CAT)
    assert c2["recommendation_required"] is False and "EXISTS" not in build_cypher(c2, None)[0]


def test_separate_sets_with_shared_scope_promote_first_subset():
    """new-separate-02: [공통 기간, 탈선(별개), 충돌(별개)] → [탈선, 충돌(별개)]. 묻지 않은 전체 수를 첫째로 두지 않는다."""
    from app.text2cypher.slots import build_cypher, clean
    cat = {**_CAT, "accident_types": {"탈선", "충돌", "탈선·충돌"}}
    period = {"date_basis": "accident", "date_from": "2023-01-01"}
    raw = {"target": "incidents", **period, "subsets": [
        {"label": "탈선", "within": False, **period, "accident_type": "탈선"},
        {"label": "충돌", "within": False, **period, "accident_type": "충돌"}]}
    c, notes = clean(raw, cat)
    assert c["accident_type"] == "탈선" and c["date_from"] == "2023-01-01" and c["date_basis"] == "accident"
    assert [s["label"] for s in c["subsets"]] == ["충돌"] and any("올림" in n for n in notes)
    cy, params = build_cypher(c, None)
    assert params == {"date_from": "2023-01-01", "accident_type": "탈선"}
    # "그중"이 섞이거나, 첫째 칸에 원소에 없는 조건이 있으면 첫째 수를 물은 것이라 그대로 둔다
    raw2 = {**raw, "subsets": [{**raw["subsets"][0], "within": True}, raw["subsets"][1]]}
    assert clean(raw2, cat)[0].get("accident_type") is None
    raw3 = {**raw, "freight": True}
    assert len(clean(raw3, cat)[0]["subsets"]) == 2


def test_structure_issue_flags_composite_type_and_missing_subsets():
    """new-separate-01: "탈선 사고와 충돌 사고는 각각"을 복합 값 '탈선·충돌' 하나로 적으면 다시 묻는다."""
    from app.text2cypher.slots import question_of, structure_issue
    q = "2020년부터 2022년까지 발생한 탈선 사고와 충돌 사고는 각각 몇 건인가요?"
    assert question_of("[기준일]\n2026-12-07\n\n[질문]\n" + q) == q
    msg = structure_issue({"target": "incidents", "accident_type": "탈선·충돌"}, q)
    assert "복합 값" in msg and "각각" in msg
    assert structure_issue({"target": "incidents", "accident_type": "탈선·충돌"}, "탈선·충돌 사고는 몇 건?") is None
    ok = {"target": "incidents", "accident_type": "탈선",
          "subsets": [{"label": "충돌", "within": False, "cond": {"accident_type": "충돌"}}]}
    assert structure_issue(ok, q) is None


def test_check_and_retry_asks_again_on_structure_issue():
    from app.text2cypher import slots
    answers = iter(['{"target": "incidents", "accident_type": "탈선·충돌"}',
                    '{"target": "incidents", "accident_type": "탈선", "subsets": '
                    '[{"label": "충돌", "within": false, "accident_type": "충돌"}]}'])
    seen = []

    class Gen:
        def __call__(self, *a, **k):
            raise AssertionError

    def fake_call(gen, system, user):
        seen.append(user)
        return {"raw": next(answers), "seconds": 0.0}

    orig = slots._call
    slots._call = fake_call
    try:
        cat = {**_CAT, "accident_types": {"탈선", "충돌", "탈선·충돌"}}
        r = slots.check_and_retry(Gen(), "sys", "[질문]\n탈선 사고와 충돌 사고는 각각 몇 건?", cat)
    finally:
        slots._call = orig
    assert r["retried"] and r["mismatch"] is None and len(seen) == 2 and "복합 값" in seen[1]
    assert r["cond"]["accident_type"] == "탈선" and r["cond"]["subsets"][0]["cond"]["accident_type"] == "충돌"


def test_inherit_common_type_for_separate_sets():
    from app.text2cypher.slots import inherit_common
    sub = lambda line, **cond: {"label": line, "within": False, "cond": {"lines": ["한국철도공사 " + line], **cond}, "raw": {"lines": ["한국철도공사 " + line]}}
    c = {"accident_type": "탈선", "lines": ["중앙선"], "subsets": [sub("경부선")]}
    got, _ = inherit_common(c, "중앙선과 경부선에서 난 탈선 사고는 각각 몇 건인가요?")
    assert got["subsets"][0]["cond"]["accident_type"] == "탈선"
    got, _ = inherit_common({**c, "subsets": [sub("호남선")]}, "중앙선 탈선 사고와 호남선 탈선 사고를 따로따로")
    assert got["subsets"][0]["cond"]["accident_type"] == "탈선"
    got, _ = inherit_common({**c, "subsets": [sub("호남선")]}, "중앙선 탈선 사고와 호남선 사고 전체는 각각 몇 건")
    assert "accident_type" not in got["subsets"][0]["cond"]
    got, _ = inherit_common({**c, "subsets": [sub("호남선", accident_type="충돌")]}, "중앙선 탈선과 호남선 충돌 사고는 각각")
    assert got["subsets"][0]["cond"]["accident_type"] == "충돌"


def test_inherit_common_fixes_first_set_and_freight():
    from app.text2cypher.slots import inherit_common
    sub = lambda key, name, **cond: {"label": name, "within": False, "cond": {key: [name], **cond}, "raw": {key: [name], **cond}}
    c = {"freight": True, "lines": ["한국철도공사 태백선", "한국철도공사 영동선"], "subsets": [sub("lines", "한국철도공사 영동선", freight=True)]}
    got, _ = inherit_common(c, "태백선과 영동선의 화물열차 사고는 각각 몇 건인가요?")
    assert got["lines"] == ["한국철도공사 태백선"]
    c = {"accident_type": "충돌", "places": ["대구역"], "subsets": [sub("places", "서울역")]}
    got, _ = inherit_common(c, "충돌 사고 가운데 대구역과 서울역에서 난 것은 각각 몇 건이에요?")
    assert got["subsets"][0]["cond"]["accident_type"] == "충돌"
    c = {"freight": True, "lines": ["한국철도공사 영동선"], "subsets": [sub("lines", "한국철도공사 동해남부선", freight=False)]}
    got, _ = inherit_common(c, "영동선에서 난 화물열차 사고 건수와, 동해남부선에서 난 사고 전체 건수를 알려 주세요.")
    assert "freight" not in got["subsets"][0]["cond"]
    got, _ = inherit_common(c, "영동선 화물열차 사고와 동해남부선 여객열차 사고는 각각")
    assert got["subsets"][0]["cond"]["freight"] is False
