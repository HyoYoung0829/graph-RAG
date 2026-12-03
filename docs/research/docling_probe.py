"""Docling 파싱 품질 측정 (텍스트 PDF 표본).

구조 분석 표본 10건 중 텍스트 PDF 8건에, 나머지 텍스트 PDF에서 게시 순서로 고르게
12건을 더해 20건을 Docling(OCR 끔, 표 구조 ACCURATE)으로 파싱한다. 같은 문서를
PyMuPDF로도 읽어 글자 보존율, 절 제목, 표·그림 수, 머리글 분리를 비교한다.

실행 (저장소 루트):
    uv run --project backend --group research --env-file .env python docs/research/docling_probe.py [board_id ...]

산출물 (Git 제외):
    data/processed/docling_probe/{board_id}.md     Docling 마크다운
    data/processed/docling_probe/{board_id}.json   DoclingDocument
    data/processed/docling_probe/results.jsonl     문서별 측정값 (이미 있는 문서는 건너뜀)
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).parent))
from structure_probe import HEADING, OUT as PROBE_OUT, ROOT, edge_lines, fetch, load_manifest, pick_spread, storage_client  # noqa: E402

OUT = ROOT / "data/processed/docling_probe"
EXTRA = 12
NONSPACE = re.compile(r"\S")
TABLE_CAP = re.compile(r"[\[<〈]\s*표\s*(\d+(?:[-.]\d+)?)\s*[\]>〉]")
FIGURE_CAP = re.compile(r"[\[<〈]\s*(?:그림|사진)\s*(\d+(?:[-.]\d+)?)\s*[\]>〉]")
TOP_SECTIONS = ("사실정보", "분석", "결론", "안전권고")


def pick_sample(files: list[dict]) -> list[dict]:
    flags = {r["board_id"]: r["image_pdf"] == "True"
             for r in csv.DictReader((PROBE_OUT / "text_layer.csv").open(encoding="utf-8-sig"))}
    base = [f for f in pick_spread(files, 10) if not flags[f["board_id"]]]
    taken = {f["board_id"] for f in base}
    rest = [f for f in sorted(files, key=lambda f: int(f["board_id"]))
            if not flags[f["board_id"]] and f["board_id"] not in taken]
    extra = pick_spread(rest, EXTRA)
    return sorted(base + extra, key=lambda f: int(f["board_id"]))


def converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
    opts.table_structure_options.mode = TableFormerMode.ACCURATE
    opts.table_structure_options.do_cell_matching = True
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def pymupdf_side(path: Path) -> dict:
    doc = fitz.open(path)
    text = "".join(p.get_text() for p in doc)
    tops = Counter()
    for page in doc:
        tops.update(set(edge_lines(page)[0]))
    running = [s for s, k in tops.most_common(5) if k >= max(3, len(doc) * 0.3)]
    headings = [ln for ln in text.splitlines() if HEADING.match(ln) and len(ln.strip()) <= 40]
    return {
        "pages": len(doc),
        "chars": len(NONSPACE.findall(text)),
        "numbered_lines": len(headings),
        "table_caps": len(set(TABLE_CAP.findall(text))),
        "figure_caps": len(set(FIGURE_CAP.findall(text))),
        "running_headers": running,
    }


def docling_side(doc, running: list[str]) -> dict:
    from docling_core.types.doc import ContentLayer, DocItemLabel, TableItem, TextItem

    labels, body_chars, furn_chars = Counter(), 0, 0
    headers, tables, leaks = [], [], 0
    run_res = [re.compile(re.escape(r).replace("\\#", r"\d+").replace("\\ ", r"\s*")) for r in running]
    layers = {ContentLayer.BODY, ContentLayer.FURNITURE}
    for item, _ in doc.iterate_items(included_content_layers=layers):
        furniture = getattr(item, "content_layer", None) == ContentLayer.FURNITURE
        labels[(item.label.value, "furniture" if furniture else "body")] += 1
        if isinstance(item, TableItem):
            cells = item.data.table_cells
            n = len(NONSPACE.findall("".join(c.text for c in cells)))
            if furniture:
                furn_chars += n
                continue
            body_chars += n
            grid = item.data.num_rows * item.data.num_cols
            tables.append({
                "page": item.prov[0].page_no if item.prov else None,
                "rows": item.data.num_rows,
                "cols": item.data.num_cols,
                "spanned_cells": sum(1 for c in cells if c.row_span > 1 or c.col_span > 1),
                "empty_ratio": round(1 - sum(1 for c in cells if c.text.strip()) / grid, 2) if grid else None,
            })
        elif isinstance(item, TextItem):
            n = len(NONSPACE.findall(item.text))
            if furniture:
                furn_chars += n
                continue
            body_chars += n
            if item.label in (DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE):
                headers.append(item.text.strip())
            norm = " ".join(re.sub(r"\d+", "#", item.text).split())
            if any(r.fullmatch(norm) for r in run_res):
                leaks += 1
    numbered = [h for h in headers if re.match(r"^\d+(\.\d+)*\.?\s*\S", h)]
    return {
        "body_chars": body_chars,
        "furniture_chars": furn_chars,
        "labels": {f"{k}/{l}": v for (k, l), v in sorted(labels.items())},
        "section_headers": len(headers),
        "numbered_headers": len(numbered),
        "max_depth": max((h.split()[0].rstrip(".").count(".") + 1 for h in numbered), default=0),
        "top_sections_found": [s for s in TOP_SECTIONS if any(re.sub(r"\s", "", h).endswith(s) for h in headers)],
        "tables": len(tables),
        "tables_with_spans": sum(1 for t in tables if t["spanned_cells"]),
        "table_detail": tables,
        "pictures": labels[("picture", "body")],
        "running_header_leaks": leaks,
        "headers_sample": headers[:40],
    }


def main() -> None:
    client, base, bucket = storage_client()
    files = list(load_manifest(client, base, bucket)["files"].values())
    sample = pick_sample(files)
    if len(sys.argv) > 1:
        sample = [f for f in files if f["board_id"] in sys.argv[1:]]
    OUT.mkdir(parents=True, exist_ok=True)
    results = OUT / "results.jsonl"
    done = {json.loads(l)["board_id"] for l in results.open(encoding="utf-8")} if results.exists() else set()
    conv = converter()
    for f in sample:
        if f["board_id"] in done:
            continue
        path = fetch(client, base, bucket, f)
        mu = pymupdf_side(path)
        t0 = time.perf_counter()
        doc = conv.convert(path).document
        secs = time.perf_counter() - t0
        (OUT / f"{f['board_id']}.md").write_text(doc.export_to_markdown(), encoding="utf-8")
        doc.save_as_json(OUT / f"{f['board_id']}.json")
        dl = docling_side(doc, mu["running_headers"])
        row = {"board_id": f["board_id"], "filename": f["filename"], "seconds": round(secs, 1),
               "sec_per_page": round(secs / mu["pages"], 2),
               "char_ratio": round(dl["body_chars"] / mu["chars"], 3) if mu["chars"] else None,
               "pymupdf": mu, "docling": dl}
        with results.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{f['board_id']} {mu['pages']}쪽 {secs:.0f}s 글자비 {row['char_ratio']} 표 {dl['tables']}/{mu['table_caps']}캡션 "
              f"제목 {dl['section_headers']} 머리글누수 {dl['running_header_leaks']}", flush=True)


if __name__ == "__main__":
    main()
