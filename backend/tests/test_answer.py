import json

from app.answer import prompt as P


def _ev():
    return [P.Evidence("graph:aggregate:0", "그래프", "그래프 조회 결과(aggregate)", "2021-06-30", "", "가지 결과", "건수"),
            P.Evidence("c1", "245181", "발산역 탈선(중간)", "2021-05-31", "p.3", "개요", "..."),
            P.Evidence("c2", "245181", "발산역 탈선(중간)", "2021-05-31", "p.5", "경위", "..."),
            P.Evidence("d1", "W-12", "사내 문서(합성 자료) 작업 일지", "2021-06-10", "", "작업 일지 문서", "...")]


def test_v2_prompt_text_is_unchanged_and_v3_adds_claims():
    v2 = P.SYSTEMS["answer-v2"]
    assert v2.startswith("너는 철도 회사") and '"basis": 답에 쓴 근거 조각의 보고서와 쪽' in v2 and "claims" not in v2
    v3 = P.SYSTEMS["answer-v3"]
    assert v3.startswith(P._RULES) and '"claims"' in v3 and '"pending"' in v3
    assert P.SYSTEM == P.SYSTEMS[P.PROMPT_VERSION]
    system, _ = P.build("2021-06-30", "", [], "q", _ev(), version="answer-v2")
    assert "기준일은 2021-06-30" in system and "claims" not in system


def test_parse_v3_claims_pending_and_basis():
    raw = json.dumps({"action": "answer",
                      "claims": [{"text": "중간보고서 기준 탈선은 차량 결함으로 추정된다.", "citations": [2, 3, 9]},
                                 {"text": "후속 점검이  있었다.", "citations": ["4", 2]}, {"text": " "}],
                      "pending": [{"item": "최종 원인", "reason": "최종보고서가 근거에 없다", "needed": "최종 조사보고서"},
                                  {"item": ""}],
                      "note": "", "clarify_question": ""}, ensure_ascii=False)
    out = P.parse(raw, _ev())
    assert [c["citations"] for c in out["claims"]] == [[2, 3], [4, 2]]   # 범위 밖(9) 버림
    assert out["claims"][1]["text"] == "후속 점검이 있었다."
    assert out["citations"] == [2, 3, 4]
    assert out["basis"] == "보고서 245181 p.3, p.5, 사내 문서 W-12"
    assert out["answer"].startswith("중간보고서 기준") and len(out["pending"]) == 1
    assert "확인할 수 없는 것: 최종 원인 (이유: 최종보고서가 근거에 없다) (확인하려면: 최종 조사보고서)" in out["text"]
    assert out["text"].splitlines()[-1] == "근거: 보고서 245181 p.3, p.5, 사내 문서 W-12"


def test_parse_v3_nothing_answerable_and_clarify_and_v2():
    only_pending = P.parse(json.dumps({"action": "answer", "claims": [], "pending": [
        {"item": "원인", "reason": "보고서 없음", "needed": "조사보고서"}]}), _ev())
    assert only_pending["action"] == "answer" and only_pending["answer"] == "확인할 수 없다."
    assert only_pending["basis"] == "없음" and only_pending["citations"] == []
    clarify = P.parse(json.dumps({"action": "clarify", "claims": [], "pending": [], "clarify_question": "어느 사고인가요?"}))
    assert clarify["text"] == "어느 사고인가요?" and clarify["claims"] == []
    assert P.parse(json.dumps({"action": "answer", "claims": [], "pending": []}))["action"] == "invalid"
    v2 = P.parse(json.dumps({"action": "answer", "answer": "답", "basis": "보고서 1", "citations": [1, "2", "x"]}))
    assert v2["citations"] == [1, 2] and v2["text"] == "답: 답\n근거: 보고서 1" and "claims" not in v2
    assert P.basis_of([1], _ev()) == "그래프 조회 결과" and P.basis_of([2], None) == "근거 조각 2"


def test_unbacked_claim_and_note_are_not_returned_as_facts():
    raw = json.dumps({"action": "answer", "claims": [{"text": "근거 없는 주장", "citations": [99]}],
                      "pending": [], "note": "근거 없는 참고"}, ensure_ascii=False)
    out = P.parse(raw, [])
    assert out['action'] == 'answer' and out['claims'] == [] and out['citations'] == []
    assert '근거 없는 주장' not in out['text'] and '근거 없는 참고' not in out['text']
    assert len(out['pending']) == 2


def test_official_report_number_is_given_to_the_model():
    ev = P.Evidence('c', '258420', '북영천 사고', '2024-03-20', 'p.47', '', '원인', 'ARAIB/R 2024-1')
    _, user = P.build('2026-12-07', '', [], '2024-1 보고서의 원인?', [ev])
    assert '공식 보고서 번호 ARAIB/R 2024-1' in user


def test_serving_retriever_does_not_build_unused_keyword_index(monkeypatch):
    from app.answer import evaluate
    monkeypatch.setattr(evaluate, '_corpus', lambda drv: ([], {}, {}, 'model'))
    monkeypatch.setattr(evaluate, 'VectorSearch', lambda drv: object())
    def unexpected(*args, **kwargs):
        raise AssertionError('서빙에서 키워드 색인을 만들면 안 된다')
    monkeypatch.setattr(evaluate, 'KeywordIndex', unexpected)
    retriever = evaluate.Retriever(object(), keyword=False)
    assert retriever.kw is None


def test_claim_marks_from_cited_reports_and_followups():
    from app.route.manual import Runner, claim_marks
    r = Runner.__new__(Runner)
    r.internal = {"d1": {"date": "2021-09-01", "doc_no": "W-12", "kind": "작업 일지"}}
    r.reports = {"245181": {"inc": "I245181", "kind": "중간"}, "246234": {"inc": "I245181", "kind": "최종"},
                 "300": {"inc": "I300", "kind": "최종"}}
    published = {"245181": "2021-05-31", "246234": "2021-08-03", "300": "2020-01-01"}
    ev = [P.Evidence("c1", "245181", "t", "", "p.3", "", ""), P.Evidence("c2", "246234", "t", "", "p.4", "", ""),
          P.Evidence("c3", "300", "t", "", "p.1", "", ""), P.Evidence("d1", "W-12", "t", "", "", "", "")]
    before = claim_marks(r, [1], ev, "2021-06-30", published)   # 최종보고서 공개 전
    assert before["incident_ids"] == ["I245181"] and [t["kind"] for t in before["tags"]] == ["interim"]
    assert "2021.06.30" in before["tags"][0]["detail"]
    after = claim_marks(r, [2, 1], ev, "2021-08-10", published)
    assert [t["kind"] for t in after["tags"]] == ["updated"] and "2021.05.31" in after["tags"][0]["detail"]
    assert claim_marks(r, [1], ev, "2021-08-10", published)["tags"] == []   # 최종이 나온 뒤 중간보고서 인용은 표시 없음
    plain = claim_marks(r, [3, 4, 7], ev, "2021-12-31", published)
    assert plain["incident_ids"] == ["I300"] and [t["kind"] for t in plain["tags"]] == ["followup"]
