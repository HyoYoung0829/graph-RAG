"""3. 파싱: Docling으로 문서를 읽는다.

- 이미지 PDF와 텍스트 층이 깨진 PDF는 RapidOCR로 쪽 전체를 OCR한다 (docs/research/ocr_engine_comparison.md).
- 텍스트 PDF는 OCR 없이 읽고, 한글 비율이 텍스트 층보다 크게 낮으면 pypdfium2 백엔드로 다시 읽는다
  (docs/research/docling_parsing_comparison.md: ezUniHFT 폰트 문서는 기본 백엔드에서 한글이 깨진다).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from docling_core.types.doc import DoclingDocument

from .. import cache
from .inspect import Inspection, hangul_ratio

VERSION = "parse-v1"
GARBLED_SHARE = 0.5  # Docling 한글 비율이 텍스트 층의 이 비율 미만이면 깨짐
OCR_MIN_HANGUL = 0.5  # OCR 결과 한글 비율이 이보다 낮으면 언어 설정 오류 의심
log = logging.getLogger(__name__)


@dataclass
class Parsed:
    doc: DoclingDocument
    parser_backend: str  # docling_parse | pypdfium2
    ocr: bool
    hangul_ratio: float | None
    warnings: list[str]


def _converter(ocr: bool, pypdfium: bool):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions(do_ocr=ocr, do_table_structure=True)
    opts.table_structure_options.mode = TableFormerMode.ACCURATE
    if ocr:
        opts.ocr_options = RapidOcrOptions(
            lang=["korean"], force_full_page_ocr=True,
            use_cls=False,  # 바로 선 줄을 180도로 잘못 돌려 읽고 버린다
            detect_orientation=True,  # 대신 잘 안 읽힌 영역만 돌려 다시 읽는다
            rapidocr_params={"Det.use_dilation": False},  # 줄 간격이 좁으면 두 줄을 한 상자로 묶는다
        )
    fmt = PdfFormatOption(pipeline_options=opts)
    if pypdfium:
        from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
        fmt = PdfFormatOption(pipeline_options=opts, backend=PyPdfiumDocumentBackend)
    return DocumentConverter(format_options={InputFormat.PDF: fmt})


def _text(doc: DoclingDocument) -> str:
    return "".join(t.text for t in doc.texts)


def parse(pdf: Path, sha256: str, ins: Inspection) -> Parsed:
    meta_key = "parse_meta"
    meta = cache.load_json(sha256, meta_key, VERSION)
    doc_path = cache.path(sha256, "parse", VERSION)
    ocr = ins.needs_ocr
    if meta and doc_path.exists() and meta["ocr"] == ocr:  # OCR 판정이 바뀌면 다시 읽는다
        return Parsed(DoclingDocument.load_from_json(doc_path), **meta)

    warnings: list[str] = []
    if ins.garbled_text_layer:
        warnings.append(f"텍스트 층 한글 비율 {ins.hangul_ratio} — 깨진 것으로 보고 OCR")
    backend = "docling_parse"
    doc = _converter(ocr, pypdfium=False).convert(pdf).document
    ratio = hangul_ratio(_text(doc))
    if ocr:
        if ratio is None or ratio < OCR_MIN_HANGUL:
            warnings.append(f"OCR 결과 한글 비율 {ratio} — 언어 설정 확인 필요")
    elif ins.hangul_ratio and (ratio is None or ratio < GARBLED_SHARE * ins.hangul_ratio):
        log.info("한글 비율 %s < 텍스트 층 %s: pypdfium2 백엔드로 다시 파싱", ratio, ins.hangul_ratio)
        warnings.append(f"기본 백엔드 한글 비율 {ratio}, 텍스트 층 {ins.hangul_ratio:.2f} — pypdfium2로 재파싱")
        backend = "pypdfium2"
        doc = _converter(ocr, pypdfium=True).convert(pdf).document
        ratio = hangul_ratio(_text(doc))

    doc.save_as_json(doc_path)
    meta = {"parser_backend": backend, "ocr": ocr, "hangul_ratio": ratio, "warnings": warnings}
    cache.save_json(sha256, meta_key, VERSION, meta)
    return Parsed(doc, **meta)
