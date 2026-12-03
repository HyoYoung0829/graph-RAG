"""2. 텍스트 층 검사: pypdfium2로 쪽별 글자 수를 세어 OCR 대상을 고른다. 내용은 뽑지 않는다."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pypdfium2 as pdfium

VERSION = "inspect-v1"
MIN_CHARS = 30  # 이보다 적으면 글자 없는 쪽
IMAGE_PDF_SHARE = 0.5  # 글자 없는 쪽이 이 비율 이상이면 이미지 PDF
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
    version: str = VERSION

    def to_dict(self) -> dict:
        return asdict(self)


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
    return Inspection(
        page_count=len(chars), page_chars=chars, empty_pages=empty,
        is_image_pdf=len(empty) >= IMAGE_PDF_SHARE * len(chars),
        hangul_ratio=hangul_ratio("".join(texts)),
    )
