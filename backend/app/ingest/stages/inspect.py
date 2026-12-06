"""2. 텍스트 층 검사: pypdfium2로 쪽별 글자 수와 한글 비율을 세어 OCR 대상을 고른다. 내용은 뽑지 않는다.

OCR 대상은 두 가지다.
- 이미지 PDF: 글자 없는 쪽이 절반 이상.
- 텍스트 층 깨짐: 글자는 있지만 한글 비율이 낮다. 글꼴 대응표가 깨져 엉뚱한 문자가 나오거나(228710),
  한글만 빠지고 숫자·기호만 남는다(264913). 158건에서 텍스트 PDF의 한글 비율은 이 두 건(0.04, 0.23)을
  빼면 모두 0.89 이상이었다.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pypdfium2 as pdfium

VERSION = "inspect-v2"
MIN_CHARS = 30  # 이보다 적으면 글자 없는 쪽
IMAGE_PDF_SHARE = 0.5  # 글자 없는 쪽이 이 비율 이상이면 이미지 PDF
MIN_TEXT_HANGUL = 0.5  # 텍스트 층 한글 비율이 이보다 낮으면 깨진 것으로 보고 OCR한다
HANGUL = re.compile(r"[가-힣]")


def hangul_ratio(text: str) -> float | None:
    letters = [c for c in text if c.isalpha()]
    return sum(bool(HANGUL.match(c)) for c in letters) / len(letters) if letters else None


@dataclass
class Inspection:
    page_count: int
    page_chars: list[int]
    empty_pages: list[int]  # 1부터
    is_image_pdf: bool
    hangul_ratio: float | None  # 텍스트 층 전체. 파싱 결과의 글자 깨짐 비교 기준
    garbled_text_layer: bool  # 이미지 PDF가 아닌데 텍스트 층 한글 비율이 MIN_TEXT_HANGUL 미만
    version: str = VERSION

    def to_dict(self) -> dict:
        return asdict(self) | {"needs_ocr": self.needs_ocr}

    @property
    def needs_ocr(self) -> bool:
        return self.is_image_pdf or self.garbled_text_layer


def inspect(pdf: Path) -> Inspection:
    doc = pdfium.PdfDocument(pdf)
    texts = []
    for page in doc:
        tp = page.get_textpage()
        texts.append(tp.get_text_range())
        tp.close()
        page.close()
    doc.close()
    chars = [len(re.sub(r"\s", "", t)) for t in texts]
    empty = [i + 1 for i, c in enumerate(chars) if c < MIN_CHARS]
    image = len(empty) >= IMAGE_PDF_SHARE * len(chars)
    ratio = hangul_ratio("".join(texts))
    return Inspection(
        page_count=len(chars), page_chars=chars, empty_pages=empty, is_image_pdf=image,
        hangul_ratio=ratio, garbled_text_layer=is_garbled(image, ratio),
    )


def is_garbled(image_pdf: bool, ratio: float | None) -> bool:
    return not image_pdf and (ratio is None or ratio < MIN_TEXT_HANGUL)
