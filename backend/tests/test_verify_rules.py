import json

from app.answer import prompt as P
from app.verify import rules as R

ISSUE_TEXT = ("따라서 항공․철도사고조사위원회는 항공･철도 사고조사에 관한 법률 제26조에 따라 국토교통부에 3건, "
              "한국철도공사에 3건, 국가철도공단에 3건 의 안전권고를 발행한다.")


def _ev():
    return [P.Evidence("graph:metapath:0", "그래프", "그래프 조회 결과(metapath)", "2026-09-01", "", "가지 결과", "권고 목록"),
            P.Evidence("c1", "269328", "남성현-청도 사상사고", "2026-08-14", "p.110", "3.2 사고원인", ISSUE_TEXT),
            P.Evidence("c2", "269328", "남성현-청도 사상사고", "2026-08-14", "p.112", "4.2", "① 설비 ② 협의 ③ 작업 방법"),
            P.Evidence("c3", "258420", R.OTHER_PREFIX + " I258420] 영천삼각선 탈선", "2023-01-01", "p.5", "원인", "베어링")]


def _answer(claims, note=None):
    raw = {"action": "answer", "claims": claims, "pending": [], "clarify_question": ""}
    if note is not None:
        raw["note"] = note
    return json.dumps(raw, ensure_ascii=False)


WRONG = [{"text": "원인은 이동 경로 설정이다.", "citations": [2]},
         {"text": "안전권고는 국토교통부 3건, 한국철도공사 9건, 국가철도공단 3건이다.", "citations": [2, 3]}]
RIGHT = [{"text": "원인은 이동 경로 설정이다.", "citations": [2]},
         {"text": "안전권고는 국토교통부 3건, 한국철도공사 3건, 국가철도공단 3건이다.", "citations": [2, 3]}]


def test_stated_counts_reads_issue_sentences_and_aliases():
    assert R.stated_counts(ISSUE_TEXT) == {"국토교통부": {3}, "한국철도공사": {3}, "국가철도공단": {3}}
    s = "한국철도공사(이 하 '공사'이라한다.)에 2건, 한국철도시설공단(이하 '공단'이라한다.)에 1건, 의 안전권고를 발행한다."
    assert R.stated_counts(s) == {"한국철도공사": {2}, "국가철도공단": {1}}
    assert R.stated_counts("국토교통부에 1건, 성신양회(주)에 3건의 안전권고를 발행한다.") == {"국토교통부": {1}, "성신양회": {3}}
    assert R.stated_counts("공사에 5건의 안전권고를 발행한다.") is None          # 무엇인지 모르는 줄임말은 읽지 않는다
    assert R.stated_counts("한국철도공사에 1건의 긴급권고를 발행하였다.") is None   # 긴급권고 문장은 따로
    assert R.stated_counts("권고 3.1을 보라") is None


def test_answer_counts():
    assert R.answer_counts("안전권고는 국토교통부 3건, 한국철도공사 9건, 국가철도공단 3건이다.") == \
        {"국토교통부": 3, "한국철도공사": 9, "국가철도공단": 3}
    assert R.answer_counts("코레일에 대한 권고는 3건이다.") == {"한국철도공사": 3}
    assert R.answer_counts("2024년 화재 사고는 1건이다.") == {}   # 권고 문장이 아니면 보지 않는다


def test_rec_count_flags_only_a_clear_mismatch():
    ev = _ev()
    wrong = P.parse(_answer(WRONG), ev)
    probs = R.problems("권고 건수 정리해 줘", wrong, ev)
    assert [(p["type"], p["org"], p["said"], p["stated"], p["evidence"]) for p in probs] == \
        [("rec_count", "한국철도공사", 9, 3, 2)]
    assert R.problems("권고 건수 정리해 줘", P.parse(_answer(RIGHT), ev), ev) == []
    # 근거에 건수가 둘(긴급·최종 등 다른 문장)이면 판정하지 않는다
    ev2 = ev + [P.Evidence("c9", "269328", "남성현-청도 사상사고", "2026-08-14", "p.7", "요약", "한국철도공사에 9건의 안전권고를 발행한다.")]
    assert R.problems("q", P.parse(_answer(WRONG), ev2), ev2) == []


def test_check_and_fix_revises_then_replaces_if_still_wrong():
    ev = _ev()
    calls = []

    def fixed(system, user):
        calls.append(user)
        return {"raw": _answer(RIGHT), "seconds": 0}

    res = R.check_and_fix(fixed, "권고 건수", ev, "sys", "user", P.parse(_answer(WRONG), ev))
    assert res["revised"] and not res["replaced"] and res["remaining"] == []
    assert "한국철도공사 3건" in res["final"]["text"] and "[검토 의견]" in calls[0] and "한국철도공사에 3건" in calls[0]

    def stubborn(system, user):
        return {"raw": _answer(WRONG), "seconds": 0}

    res = R.check_and_fix(stubborn, "권고 건수", ev, "sys", "user", P.parse(_answer(WRONG), ev))
    assert res["replaced"] and res["remaining"] == []
    texts = [c["text"] for c in res["final"]["claims"]]
    assert texts == ["원인은 이동 경로 설정이다.",
                     "보고서에 적힌 안전권고 발행 건수는 국토교통부 3건, 한국철도공사 3건, 국가철도공단 3건이다."]
    assert res["final"]["claims"][1]["citations"] == [2] and "9건" not in res["final"]["text"]

    def never(system, user):
        raise AssertionError("문제가 없으면 다시 쓰지 않는다")

    ok = R.check_and_fix(never, "권고 건수", ev, "sys", "user", P.parse(_answer(RIGHT), ev))
    assert not ok["revised"] and ok["problems"] == [] and ok["final"]["text"] == P.parse(_answer(RIGHT), ev)["text"]


def test_other_accident_and_count_scope():
    ev = _ev()
    out = P.parse(_answer([{"text": "원인은 베어링 과열이다.", "citations": [4]}]), ev)
    assert [p["type"] for p in R.problems("q", out, ev)] == ["other_accident"]
    out = P.parse(_answer([{"text": "다른 사고인 영천삼각선 탈선은 베어링 과열이 원인이었다.", "citations": [4]}]), ev)
    assert R.problems("q", out, ev) == []

    agg = [P.Evidence("graph:aggregate:0", "그래프", "그래프 조회 결과(aggregate)", "2025-06-01", "", "가지 결과", "대상 사고 1건")]
    bare = P.parse(_answer([{"text": "사고 발생일 기준 2024년 화재 사고는 1건이다.", "citations": [1]}]), agg)
    scoped = P.parse(_answer([{"text": "기준일까지 보고서가 공개된 사고 기준으로 2024년 화재 사고는 1건이다.",
                               "citations": [1]}]), agg)
    assert [p["type"] for p in R.problems("2024년 화재 사고 몇 건이야?", bare, agg)] == ["count_scope"]
    assert R.problems("2024년 화재 사고 몇 건이야?", scoped, agg) == []
    assert R.problems("작년에 공표된 보고서 몇 건이야?", bare, agg) == []   # 공개 건수를 묻는 질문
    assert R.problems("권고 몇 건이야?", bare, agg) == []


def test_tidy_moves_uncited_claims_and_drops_uncited_v5_note():
    ev = _ev()
    out = P.parse(_answer([{"text": "원인은 이동 경로 설정이다.", "citations": [2]},
                           {"text": "이행 여부는 확인할 수 없다.", "citations": []}],
                          note={"text": "보고서는 2026-08-14 공개됐다.", "citations": []}), ev)
    assert out["note_citations"] == []
    log = R.tidy(out, ev)
    assert [x["type"] for x in log] == ["uncited_claim", "uncited_note"]
    assert [c["text"] for c in out["claims"]] == ["원인은 이동 경로 설정이다."]
    assert out["pending"][0]["item"] == "이행 여부는 확인할 수 없다." and out["note"] == ""
    assert "참고" not in out["text"] and "확인할 수 없는 것: 이행 여부는" in out["text"]

    cited = P.parse(_answer(RIGHT, note={"text": "다른 사고인 영천삼각선 탈선은 베어링이 원인이었다.", "citations": [4]}), ev)
    assert R.tidy(cited, ev) == [] and cited["citations"] == [2, 3, 4]
    assert "참고(답과 별개): 다른 사고인" in cited["text"] and "보고서 258420 p.5" in cited["basis"]
    v3_note = P.parse(_answer(RIGHT, note="글로만 된 참고"), ev)   # v3 글 note는 번호 칸이 없어 건드리지 않는다
    assert R.tidy(v3_note, ev) == [] and v3_note["note"] == "글로만 된 참고"


def test_v5_prompt_keeps_v3_rules_and_adds_the_new_ones():
    v5 = P.SYSTEMS["answer-v5"].format(as_of="2026-01-01")
    v3 = P.SYSTEMS["answer-v3"].format(as_of="2026-01-01")
    assert "찾지 못한 것을" in v5 and "①②③ 같은 세부 항목은 따로 세지 않는다" in v5 and '"note": {"text"' in v5
    assert "찾지 못한 것을" not in v3 and len(v5) > len(v3)
