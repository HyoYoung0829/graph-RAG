"""선택한 OCR 방식(Docling + RapidOCR, 한국어, 팽창 끔, 글자 방향 분류기 끔, 영역 방향 감지 켬)을 이미지 PDF 1건 전체에 돌려 보는 점검.

10쪽 비교([ocr_engine_comparison.md])의 수치가 문서 전체에서도 유지되는지 본다.
문서 전체의 정답은 없으므로 두 가지로 대신한다.

    한글 비율   쪽별 (한글 글자 수) / (공백·숫자·기호를 뺀 글자 수). 언어 설정 오류나 깨진 쪽을 찾는다.
    유실 후보   같은 쪽을 RapidOCR 단독(팽창 끔, 10쪽 비교에서 본문 줄 유실 3.5%)으로 읽은 줄 중
                Docling 결과(본문+머리글층)에 없는 줄(부분 일치율 60 미만, 5자 이상).
                줄 위치가 Docling이 그림으로 분류한 영역 안이면 '그림 안', 아니면 '본문'으로 나눈다.

실행 (저장소 루트):
    uv run --project backend --group research --with rapidfuzz python docs/research/ocr_fulldoc_check.py 162930 [cls]
"""
from __future__ import annotations

import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/archive"
OUT = ROOT / "data/processed/ocr_fulldoc"
SCALE = 2
# 글자 방향 분류기. 켜면 바로 선 줄을 180도로 잘못 돌려 읽고 깨진 결과를 신뢰도 기준으로 버린다.
# 분류기 대신 Docling의 영역 방향 감지(detect_orientation)로 90·180·270도 회전된 쪽을 다시 읽는다.
# 처음 점검(분류기 켬, 방향 감지 끔)과 비교하려면 두 번째 인자로 cls를 준다.
USE_CLS = len(sys.argv) > 2 and sys.argv[2] == "cls"


def norm(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def hangul_ratio(s: str) -> float | None:
    letters = [c for c in s if c.isalpha()]
    return round(sum("가" <= c <= "힣" for c in letters) / len(letters), 3) if letters else None


def docling_pages(pdf: Path):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling_core.types.doc import ContentLayer, PictureItem, TableItem

    ocr = RapidOcrOptions(lang=["korean"], force_full_page_ocr=True, use_cls=USE_CLS, detect_orientation=not USE_CLS,
                          rapidocr_params={"Det.use_dilation": False})
    opts = PdfPipelineOptions(do_ocr=True, do_table_structure=True, ocr_options=ocr)
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    t = time.perf_counter()
    doc = conv.convert(pdf).document
    sec = time.perf_counter() - t
    (OUT / f"{pdf.parent.name}{'_cls' if USE_CLS else ''}.json").write_text(json.dumps(doc.export_to_dict(), ensure_ascii=False), encoding="utf-8")

    pages: dict[int, dict] = {}
    for item, _ in doc.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}):
        for prov in item.prov:
            pg = pages.setdefault(prov.page_no, {"body": [], "furniture": [], "pictures": [], "tables": 0})
            if isinstance(item, PictureItem):
                h = doc.pages[prov.page_no].size.height
                pg["pictures"].append(prov.bbox.to_top_left_origin(h).as_tuple())
            elif isinstance(item, TableItem):
                pg["tables"] += 1
                pg["body"] += [c.text for c in item.data.table_cells]
            elif getattr(item, "text", None):
                layer = "furniture" if item.content_layer == ContentLayer.FURNITURE else "body"
                pg[layer].append(item.text)
    return pages, sec, len(doc.pages)


def rapid_lines(pdf: Path, n: int):
    import pypdfium2 as pdfium
    from rapidocr import RapidOCR
    from rapidocr.utils.typings import LangRec, ModelType, OCRVersion

    eng = RapidOCR(params={
        "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE,
        "Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE, "Det.use_dilation": False,
    })
    pdf_doc = pdfium.PdfDocument(pdf)
    out = {}
    for i in range(n):
        r = eng(pdf_doc[i].render(scale=SCALE).to_pil().convert("RGB"), use_cls=False)
        # 상자 중심을 PDF 좌표(pt, 왼쪽 위 원점)로
        out[i + 1] = [(t, (sum(x for x, _ in b) / 4 / SCALE, sum(y for _, y in b) / 4 / SCALE))
                      for t, b in zip(r.txts or [], r.boxes if r.boxes is not None else [])]
    return out


def main(board_id: str) -> None:
    from rapidfuzz import fuzz

    OUT.mkdir(parents=True, exist_ok=True)
    pdf = next((RAW / board_id).glob("*.pdf"))
    pages, sec, n = docling_pages(pdf)
    ref = rapid_lines(pdf, n)

    rows = []
    for p in range(1, n + 1):
        pg = pages.get(p, {"body": [], "furniture": [], "pictures": [], "tables": 0})
        text = "\n".join(pg["body"])
        hyp = norm(text + "".join(pg["furniture"]))
        lost_body, lost_pic = [], []
        for t, (cx, cy) in ref[p]:
            if len(norm(t)) < 5 or fuzz.partial_ratio(norm(t), hyp) >= 60:
                continue
            in_pic = any(l <= cx <= r and tp <= cy <= b for l, tp, r, b in pg["pictures"])
            (lost_pic if in_pic else lost_body).append(t)
        ref_n = sum(len(norm(t)) >= 5 for t, _ in ref[p])
        rows.append({
            "page": p, "chars": len(norm(text)), "ref_chars": len(norm("".join(t for t, _ in ref[p]))),
            "hangul": hangul_ratio(text), "ref_lines": ref_n, "pictures": len(pg["pictures"]), "tables": pg["tables"],
            "lost_body": lost_body, "lost_pic": lost_pic,
        })
    tag = "_cls" if USE_CLS else ""
    (OUT / f"{board_id}{tag}_pages.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{board_id}: {n}쪽, Docling 변환 {sec:.0f}초 (쪽당 {sec / n:.1f}초)")
    print(f"{'쪽':>3} {'글자':>5} {'단독':>5} {'한글':>5} {'그림':>3} {'표':>2} {'본문유실':>4} {'그림안':>4}")
    for r in rows:
        print(f"{r['page']:3} {r['chars']:5} {r['ref_chars']:5} {r['hangul'] if r['hangul'] is not None else '-':>5} "
              f"{r['pictures']:3} {r['tables']:2} {len(r['lost_body']):4}/{r['ref_lines']:<3} {len(r['lost_pic']):4}")
    tot = sum(r["ref_lines"] for r in rows)
    lb = sum(len(r["lost_body"]) for r in rows)
    lp = sum(len(r["lost_pic"]) for r in rows)
    print(f"단독 기준 줄 {tot}: 본문 유실 후보 {lb} ({lb / tot:.1%}), 그림 안 {lp} ({lp / tot:.1%})")


if __name__ == "__main__":
    main(sys.argv[1])
