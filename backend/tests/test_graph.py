from app.graph.extract import Piece, verify
from app.graph.meta import accident_date_from_text, places
from app.graph.orgs import normalize


def test_places_cuts_glued_words_and_skips_derail():
    assert places("서울4호선 상계역구내 전동열차 충돌사고 중간 보고서") == {"서울4호선", "상계역"}
    assert "탈선" not in " ".join(places("중앙선 도담역 구내 화물열차 탈선사고"))
    assert places("경전선 완사역∼진주역간 화물열차 탈선사고") >= {"완사역", "진주역", "경전선"}


def test_accident_date_prefers_weekday_time_and_skips_later_dates():
    # 표지의 발생 일시가 본문의 앞선 사건(전날 매연 발생)보다 먼저 나온다(222948)
    text = "2015. 04. 17. 열차탈선사고 2014. 4. 3.(목) 5시 12분경 위원회 2014년 4월 2일(수) 11:48경 매연"
    assert accident_date_from_text(text, "2015-04-20") == ("2014-04-03", "본문 발생 일시")
    assert accident_date_from_text("사고(2013. 8. 31) 2013. 12. 31.", "2013-12-31")[0] == "2013-08-31"
    assert accident_date_from_text("2026년 9월 11일(금) 10시", "2026-09-11") == (None, "")


def test_org_aliases_go_to_current_name():
    assert normalize("한국철도시설공단에 대하여")[0] == "국가철도공단"
    assert normalize("(주)성신양회")[0] == "성신양회"
    assert normalize("서울메트로")[0] == "서울교통공사"
    assert normalize("국토해양부")[0] == "국토교통부"


def test_verify_drops_invented_text_and_fixes_chunk_number():
    ps = [Piece("c1", 5, "3.2 사고원인", "사고 원인은 제한속도를 넘어 운행한 것으로 결정하였다."),
          Piece("c2", 6, "4.1 공사에 대하여", "4.1.1 속도 관리 방안을 마련할 것")]
    out, dropped = verify({
        "causes": [{"id": "C1", "kind": "주원인", "text": "제한속도를 넘어 운행한 것", "chunk": 2},
                   {"id": "C2", "kind": "기여요인", "text": "기관사가 졸았던 점이 확인됨", "chunk": 1}],
        "recommendations": [{"id": "R1", "number": "4.1.1", "recipients": ["한국철도공사"],
                             "text": "속도 관리 방안을 마련할 것", "chunk": 2}],
        "links": [{"rec": "R1", "cause": "C1", "basis": "속도"}, {"rec": "R1", "cause": "C2", "basis": "x"}]}, ps)
    assert [c["id"] for c in out["causes"]] == ["C1"] and out["causes"][0]["chunk_id"] == "c1"
    assert len(out["links"]) == 1 and any("C2" in d for d in dropped)


def test_verify_merges_sub_items_with_same_number():
    ps = [Piece("c1", 9, "4.안전권고 > 4.2 한국철도공사에 대하여", "4.2.1 다음을 개선할 것 ① 출입문을 설치할 것 ② 경보를 강화할 것"),
          Piece("c2", 8, "3.2 사고원인", "원인은 이동 경로 설정이 부적정한 것으로 결정")]
    out, _ = verify({
        "causes": [{"id": "C1", "kind": "주원인", "text": "이동 경로 설정이 부적정한 것", "chunk": 2}],
        "recommendations": [
            {"id": "R1", "number": "4.2.1", "recipients": ["한국철도공사"], "text": "① 출입문을 설치할 것", "chunk": 1},
            {"id": "R2", "number": "4.2.1", "recipients": ["한국철도공사"], "text": "② 경보를 강화할 것", "chunk": 1}],
        "links": [{"rec": "R1", "cause": "C1", "basis": "a"}, {"rec": "R2", "cause": "C1", "basis": "b"}]}, ps)
    assert len(out["recommendations"]) == 1 and len(out["recommendations"][0]["parts"]) == 2
    assert out["links"] == [{"rec": "R1", "cause": "C1", "basis": "a"}]
