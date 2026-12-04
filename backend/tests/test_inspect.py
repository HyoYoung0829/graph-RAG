from app.ingest.stages.inspect import MIN_TEXT_HANGUL, Inspection, hangul_ratio, is_garbled


def test_garbled_text_layer():
    assert is_garbled(False, 0.04)  # 228710: 글꼴 대응표가 깨진 텍스트 층
    assert is_garbled(False, 0.23)  # 264913: 한글만 빠진 텍스트 층
    assert is_garbled(False, None)  # 글자가 있는데 문자는 없다
    assert not is_garbled(False, 0.89)  # 정상 텍스트 PDF의 최저값
    assert not is_garbled(True, 0.0)  # 이미지 PDF는 이미 OCR 대상
    assert 0.23 < MIN_TEXT_HANGUL < 0.89


def test_needs_ocr():
    base = dict(page_count=2, page_chars=[100, 100], empty_pages=[], hangul_ratio=0.9)
    assert not Inspection(**base, is_image_pdf=False, garbled_text_layer=False).needs_ocr
    assert Inspection(**base, is_image_pdf=True, garbled_text_layer=False).needs_ocr
    ins = Inspection(**base, is_image_pdf=False, garbled_text_layer=True)
    assert ins.needs_ocr and ins.to_dict()["needs_ocr"]


def test_hangul_ratio_ignores_digits():
    assert hangul_ratio("2016 9 , 1 , . KTX") == 0.0
    assert hangul_ratio("사고 KTX") == 2 / 5
