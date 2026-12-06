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
    cy = build_cypher(c, "2026-12-04")
    assert "rep.published_date >= '2026-07-01'" in cy and "i.accident_date" not in cy
    assert "c.kind = '주원인'" in cy and "rep.published_date <= '2026-12-04'" in cy
    c2, _ = clean({"target": "x", "date_from": "2020-01-01"}, cat)
    assert c2["target"] == "reports" and c2["date_basis"] == "accident"
    assert "O\\'Neil" in build_cypher({"target": "recs", "rec_orgs": ["O'Neil"]}, None)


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
