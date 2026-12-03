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
