from app.graph.extract import Piece, verify
from app.graph.meta import accident_date_from_text, places
from app.graph.orgs import normalize
from app.graph.summary import problems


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


def test_places_operator_and_line():
    from app.graph import places
    assert places.operator("분석 한국철도공사 경부선 부산역구내 KTX고속열차 충돌사고") == "한국철도공사"
    assert places.operator("서울메트로 4호선 당고개역 전동열차 탈선사고") == "서울교통공사"
    assert places.operator("서울 7호선 수락산역 ～ 도봉산역간 전동열차 탈선사고") == "서울교통공사"
    assert places.operator("서울9호선 김포공항역 구내 레일연마차 탈선사고") == "서울시메트로9호선"
    assert places.operator("중앙선 원덕역～양평역간 시험운전열차 충돌사고 조사보고서") == "한국철도공사"
    assert places.operator("(주)에스알 경부고속선 대전조차장역 구내 SRT열차 탈선사고") == "에스알"
    assert places.line_name("제2호선") == "2호선"
    assert places.line_name("부산교통공사1호선") == "1호선"
    assert places.line_name("탈선") is None
    _, pl, li = places.build([
        {"incident_id": "I1", "title": "서울메트로 제2호선 신도림역 전동열차 탈선사고", "line": "제2호선"},
        {"incident_id": "I2", "title": "부산교통공사1호선 시청역구내 전동열차 화재사고", "line": "부산교통공사1호선"}])
    assert {l["line_id"] for l in li} == {"서울교통공사 2호선", "부산교통공사 1호선"}
    assert [p["place"] for p in pl] == ["시청역", "신도림역"]


def test_vehicle_class_rules():
    from app.graph.facts import vehicle_class
    assert vehicle_class("EL8508호", "기관차(EL8508호) + 화물 20량", "화물") == "8500호대 기관차"
    assert vehicle_class("KTX-산천Ⅱ형식", "", "고속") == "KTX-산천"
    assert vehicle_class("RM0053", "RM0053+ 장대 트롤리 15량", "작업·장비") is None
    assert vehicle_class("", "", "화물") is None


def test_facts_verify_drops_unsupported():
    from app.graph.extract import Piece
    from app.graph.facts import verify
    ps = [Piece("c1", 1, "개요", "제3223호 화물열차(EL8508호+시멘트 빈차 20량)가 용산역 구내로 진입하던 중 탈선하였다.")]
    causes = [{"id": "C1", "kind": "주원인", "text": "빈 화차가 급곡선을 운행하며 차륜이 레일을 타고 오른 것"}]
    out = {"vehicles": [
        {"id": "V1", "role": "사고 열차", "train_no": "3223", "train_type": "화물", "model": "EL8508호", "formation": "",
         "text": "제3223호 화물열차(EL8508호+시멘트 빈차 20량)가 용산역 구내로 진입하던 중", "chunk": 9},
        {"id": "V2", "role": "충돌 상대", "train_no": "1", "train_type": "고속", "model": "", "formation": "",
         "text": "지어낸 문장이 원문에 없다", "chunk": 1}],
        "cause_types": [{"cause": "C1", "types": ["선로", "엉뚱한 유형"], "equipment": ["차륜", "없는 설비"]}]}
    clean, dropped = verify(out, ps, causes)
    assert [v["id"] for v in clean["vehicles"]] == ["V1"]
    assert clean["vehicles"][0]["chunk"] == 1 and clean["vehicles"][0]["vehicle_class"] == "8500호대 기관차"
    assert clean["cause_types"] == [{"cause": "C1", "types": ["선로"], "equipment": ["차륜"]}]
    assert len(dropped) == 2


def test_facts_verify_repairs_reworded_evidence_by_train_no():
    from app.graph.extract import Piece
    from app.graph.facts import verify
    ps = [Piece("c1", 1, "개요", "2019년 3월 14일 철암역을 출발한 제3398호 화물열차(이하 '사고열차')가 운행 중 탈선하였다.")]
    out = {"vehicles": [{"id": "V1", "role": "사고 열차", "train_no": "3398", "train_type": "화물", "model": "",
                         "formation": "디젤기관차(DL7412) + 화차", "text": "철암역을 출발하여 운행 중이던 제3398호 화물열차가 탈선", "chunk": 1}],
           "cause_types": []}
    clean, _ = verify(out, ps, [])
    v = clean["vehicles"][0]
    assert "제3398호" in v["text"] and v["text"] in ps[0].text
    assert v["formation"] == "" and v["model"] == ""  # DL7412는 원문에 없으므로 살리지 않는다


def test_range_start_station_gets_suffix():
    from app.graph.places import range_starts
    assert range_starts("한국철도공사 중앙선 북영천-화산역 사이 화물열차 탈선사고") == {"북영천역"}
    assert range_starts("서울메트로 전동열차 과천선 범계～금정역간 탈선") == {"범계역"}
    assert range_starts("한국철도공사 경부선 용산역 구내 화물열차 탈선") == set()


def _rep(board_id, kind, date, places, accident_type="탈선", freight=False, line="경부선"):
    from app.graph.meta import ReportMeta
    return ReportMeta(board_id=board_id, title=board_id, report_kind=kind, report_no=None, published_date="2025-01-01",
                      published_basis="게시판 등록일", accident_date=date, accident_date_source="", accident_type=accident_type,
                      freight=freight, line=line, places=places)


def test_group_reports_merges_interim_and_final_only():
    from app.graph.meta import group_reports, mismatches
    ids = lambda gs: [[r.board_id for r in g] for g in gs]
    # 중간+최종: 같은 날, 장소가 겹치면 한 사고
    assert ids(group_reports([_rep("1", "중간", "2021-05-01", ["발산역"]), _rep("2", "최종", "2021-05-01", ["발산역", "5호선"])])) == [["1", "2"]]
    # 같은 역 다른 날은 다른 사고
    assert ids(group_reports([_rep("1", "최종", "2021-05-01", ["발산역"]), _rep("2", "최종", "2022-01-01", ["발산역"])])) == [["1"], ["2"]]
    # 같은 날 같은 역이라도 최종보고서가 둘이면 별개 사고
    assert ids(group_reports([_rep("1", "최종", "2021-05-01", ["발산역"]), _rep("2", "최종", "2021-05-01", ["발산역"])])) == [["1"], ["2"]]
    # 지금 규칙의 한계: 장소를 못 뽑은 중간보고서는 따로 남는다(자료에 없음. 생기면 같은 사고를 두 번 센다)
    assert ids(group_reports([_rep("1", "중간", "2021-05-01", []), _rep("2", "최종", "2021-05-01", ["발산역"])])) == [["1"], ["2"]]
    # 묶인 보고서끼리 속성이 다르면 경고
    g = group_reports([_rep("1", "중간", "2021-05-01", ["발산역"], line="중앙선"), _rep("2", "최종", "2021-05-01", ["발산역"], line="경의중앙선")])
    assert mismatches(g) == ["1·2의 line가 다르다: ['경의중앙선', '중앙선']"]


def test_summary_problems_flag_facts_not_in_source():
    src = "관제사가 미전신호소 N21호 분기기를 경부선방면으로 전환하지 않은 상태에서 차단작업을 승인한 것."
    assert problems("N21호 분기기 미전환 상태 차단작업 승인", src) == []
    assert problems("", src) == ["빈 값"]
    assert any("숫자" in p for p in problems("N22호 분기기 미전환", src))
    assert any("영문" in p for p in problems("ATS 미확인", src))
    assert any("기관" in p for p in problems("한국철도공사 관제사 승인 잘못", src))
    assert problems("배수시설 공사 위험성 평가 미흡", "배수시설 설치공사의 위험성 평가가 미흡") == []  # 건설 공사는 기관 아님
    assert problems("횡단 공사 시 담당자 입회", "횡단 시설물 시공 시 담당자가 입회") == []
    assert any("기관" in p for p in problems("국가철도공단 감독 강화", "시공사 감독을 강화할 것"))
    assert any("길이" in p for p in problems("가" * 31, src))


def test_rec_fixes_fill_numbers_and_fold_sub_items():
    from app.graph.rec_fixes import apply
    r = lambda i, n, t: {"rec_id": f"249653:R{i}", "number": n, "text": t, "parts": [t]}
    out = apply([r(5, "4.1.5", "아래 내용이 잘 지켜지도록 할 것"), r(6, "", "작업 전 안전교육"), r(7, "", "선로차단작업 보고")])
    assert [x["rec_id"] for x in out] == ["249653:R5"]
    assert out[0]["parts"] == ["아래 내용이 잘 지켜지도록 할 것", "작업 전 안전교육", "선로차단작업 보고"]
    out = apply([{"rec_id": "215514:R1", "number": "", "text": "부상자 이송", "parts": ["부상자 이송"]}])
    assert out[0]["number"] == "4.1" and "추정" in out[0]["number_note"]
    out = apply([{"rec_id": "261009:R1", "number": "", "text": "긴급", "parts": ["긴급"]}])   # 긴급권고는 그대로
    assert out[0]["number"] == "" and "number_note" not in out[0]


def test_rec_fixes_split_and_add():
    from app.graph.rec_fixes import apply, split_ids
    r = {"rec_id": "229654:R1", "number": "4.1", "text": "a b c d", "parts": ["a", "b", "c", "d"], "urgent": False}
    assert split_ids([r]) == {"229654:R1": ["229654:R1", "229654:R2", "229654:R3", "229654:R4"]}
    out = apply([r])
    assert [(x["rec_id"], x["number"], x["text"]) for x in out] == [
        ("229654:R1", "4.1.1", "a"), ("229654:R2", "4.1.2", "b"), ("229654:R3", "4.1.3", "c"), ("229654:R4", "4.1.4", "d")]
    out = apply([{"rec_id": f"269328:R{i}", "number": "4.1.1", "text": "t", "parts": ["t"], "urgent": False} for i in range(1, 10)])
    assert out[-1]["rec_id"] == "269328:R10" and out[-1]["urgent"] and "1528" in out[-1]["report_note"]


def test_printed_page_accepts_en_dash():
    from app.ingest.stages.structure import PRINTED_PAGE
    assert PRINTED_PAGE.match("– 35 –").group(1) == "35" and PRINTED_PAGE.match("- 37 –").group(1) == "37"
