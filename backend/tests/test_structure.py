from app.ingest.stages.chunk import _sentences
from app.ingest.stages.structure import _accept, _clean_heading, normalize_report_no


def test_accept_numbering():
    assert _accept((1,), ())
    assert _accept((1, 1), (1,))  # 하위
    assert _accept((1, 5, 13), (1, 5, 12))  # 같은 수준 다음
    assert _accept((1, 5, 14), (1, 5, 12))  # 제목 1개 누락 허용
    assert _accept((2,), (1, 8))  # 상위 수준 다음
    assert _accept((2, 2, 7, 1), (2, 2, 7))
    assert not _accept((12, 8), (2, 2, 2, 1))  # 본문에 인용된 기준 조항
    assert not _accept((1, 5, 20), (1, 5, 12))
    assert not _accept((3, 1), (1, 2))


def test_clean_heading():
    assert _clean_heading("연결기 높이 및 가드암9) 거리") == "연결기 높이 및 가드암 거리"
    assert _clean_heading("신규 사유화차 제작감독14)") == "신규 사유화차 제작감독"
    assert _clean_heading("차 례") == "차례"
    assert _clean_heading("(주) 성신양회에 대하여") == "(주) 성신양회에 대하여"


def test_report_no():
    assert normalize_report_no("보고서 번호: ARAIB/R 2026-5") == "ARAIB/R 2026-5"
    assert normalize_report_no("ARAIB/ R '08 - 08") == "ARAIB/R 2008-8"
    assert normalize_report_no("ARAIB/R 07-03") == "ARAIB/R 2007-3"
    assert normalize_report_no(None) is None


def test_sentences_keep_dates():
    s = _sentences("2025. 8. 15. 사고가 났다. 원인은 마모판이다. 끝")
    assert s == ["2025. 8. 15. 사고가 났다.", "원인은 마모판이다.", "끝"]


def test_select_headings_recovers_from_quoted_number():
    from app.ingest.stages.structure import select_headings
    # 269328: 2.1.x 뒤 본문에 인용된 `3. 과업의 특별지침`(본문 항목)이 우연히 이어진다
    cands = [((1,), True), ((2,), True), ((2, 1), True), ((2, 1, 1), True),
             ((3,), False),                     # 인용 문서 번호 (오탐)
             ((2, 1, 2), True), ((2, 2), True), ((3,), True), ((3, 2), True),
             ((4,), True), ((4, 1), False)]
    chosen = select_headings(cands)
    assert 4 not in chosen
    assert {5, 6, 7, 8, 9, 10} <= chosen


def test_select_headings_skips_quoted_clause():
    from app.ingest.stages.structure import select_headings
    cands = [((1,), True), ((2,), True), ((2, 2), True), ((2, 2, 2), True), ((2, 2, 2, 1), True),
             ((12, 8), True), ((2, 2, 2, 2), True), ((3,), True)]
    assert select_headings(cands) == {0, 1, 2, 3, 4, 6, 7}


def test_select_headings_does_not_skip_body_for_longer_appendix():
    from app.ingest.stages.structure import select_headings
    # 258420: 본문 끝(3.2 → 4 → 4.1)을 건너뛰고 번호를 새로 매긴 부록(3.1.1 → … → 4.1)으로 새면 안 된다
    cands = [((1,), True), ((2,), True), ((3,), True), ((3, 1), True),
             ((3, 2), True), ((4,), True), ((4, 1), True),           # 본문 끝
             ((3, 1, 1), True), ((3, 1, 2), True), ((3, 1, 3), True), ((4,), True), ((4, 1), True)]  # 부록
    assert select_headings(cands) == {0, 1, 2, 3, 4, 5, 6}
    # 본문 4.1이 목록 항목이면 부록 4.1(제목)이 이긴다(258421). 이 경우는 `[붙임]` 표지로 부록을 후보에서 뺀다
    cands[6] = ((4, 1), False)
    assert 11 in select_headings(cands)


def test_appendix_marker():
    from app.ingest.stages.structure import APPENDIX
    for t in ["[붙임]", "[붙임1] 차륜규격 EN 13262 발췌", "[ 붙 임 3 ]", "부록", "붙임 2"]:
        assert APPENDIX.match(t), t
    for t in ["6. 분석결과:붙임과 같음", "붙임 1과 같이 측정하였다", "부록에 실은 자료"]:
        assert not APPENDIX.match(t), t


def test_select_headings_skips_restarted_quoted_list():
    from app.ingest.stages.structure import select_headings
    # 219349: 분석 중간에 인용된 `1. 형상관찰 … 4. Report`(Docling 제목)가 진짜 `3. 결론`·`4. 안전권고`를 막으면 안 된다
    cands = [((1,), True), ((1, 1), True), ((2,), True), ((2, 1), True), ((2, 1, 1), True),
             ((1,), True), ((2,), True), ((3,), True), ((4,), True),   # 인용된 번호 목록
             ((2, 1, 2), True), ((3,), True), ((3, 1), True), ((4,), True), ((4, 1), True)]
    chosen = select_headings(cands)
    assert not {5, 6, 7, 8} & chosen
    assert {9, 10, 11, 12, 13} <= chosen


def test_select_headings_cover_one_is_not_a_restart():
    from app.ingest.stages.structure import select_headings
    # 225275: 표지의 `1호선`(본문) 뒤 개요 목록 `2 높은 습도…`(목록) 다음의 진짜 `1.사실정보`를 약하게 보면 안 된다
    cands = [((1,), False), ((2,), False), ((1,), True), ((1, 1), True), ((2,), True), ((3,), True), ((4,), True)]
    assert {2, 3, 4, 5, 6} <= select_headings(cands)


def test_numbered_with_spaces_and_bare_number():
    from app.ingest.stages.structure import BARE_NUMBER, NUMBERED, ROMAN_HEADING
    m = NUMBERED.match("1 . 사고개요")
    assert m.group(1) == "1" and m.group(2) == "사고개요"
    m = NUMBERED.match("4. 1 부산진 ↔ 부산역간 운전구간")
    assert m.group(1).replace(" ", "") == "4.1"
    assert not NUMBERED.match("2025. 8. 15. 사고가 났다")
    assert BARE_NUMBER.match("2") and BARE_NUMBER.match("3.") and not BARE_NUMBER.match("3.1")
    assert ROMAN_HEADING.match("Ⅴ 안전권고").group(2) == "안전권고"
    assert ROMAN_HEADING.match("Ⅲ. 본문") and not ROMAN_HEADING.match("Ⅳ .")


def test_title_prefix():
    from app.ingest.stages.structure import TITLE_PREFIX
    assert TITLE_PREFIX.sub("", "사실정보 한국철도공사 경부선 구로역") == "한국철도공사 경부선 구로역"
    assert TITLE_PREFIX.sub("", "사실 정보 한국철도공사") == "한국철도공사"
    assert TITLE_PREFIX.sub("", "개요서 작성") == "개요서 작성"


def test_select_headings_skips_quoted_upper_heading():
    """225623: 1.6 뒤에 인용된 Docling 제목 `2.안전관리조직`이 1.7 … 진짜 2장을 막지 않는다."""
    from app.ingest.stages.structure import select_headings
    H, B = True, False
    cands = [((1,), H), ((1, 1), H), ((1, 2), H), ((2,), H), ((3,), B), ((1, 3), H), ((1, 4), H),
             ((2,), H), ((2, 1), H), ((2, 2), H), ((4,), H), ((2, 3), H), ((3,), H), ((3, 1), H),
             ((4,), H), ((4, 1), H)]
    chosen = select_headings(cands)
    assert {5, 6, 7, 11, 12, 14} <= chosen
    assert not {3, 4, 10} & chosen
