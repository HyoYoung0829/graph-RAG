"""적재한 158건의 처리 결과를 캐시에서 다시 읽어 보고서별 품질 표를 만든다.

사용: python docs/research/ingest_quality.py
출력: docs/research/ingest_quality.csv (보고서별 한 줄), 요약은 표준 출력

캐시(data/processed/ingest/)만 읽는다. PDF를 다시 파싱하거나 API를 부르지 않는다.
"""
import collections
import csv
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/processed/ingest"
OUT = ROOT / "docs/research/ingest_quality.csv"
STRUCTURE = "structure-v3"  # backend/app/ingest/stages/structure.py의 VERSION


def load(path):
    return json.load(open(path, encoding="utf-8")) if path.exists() else None


def hangul_ratio(text):
    h = len(re.findall(r"[가-힣]", text))
    a = len(re.findall(r"\S", text))
    return h / a if a else None


def row(board_id, sha):
    ins = load(CACHE / f"inspect/{sha}.inspect-v2.json") or load(CACHE / f"inspect/{sha}.inspect-v1.json")
    pm = load(CACHE / f"parse_meta/{sha}.parse-v1.json")
    st = load(CACHE / f"structure/{sha}.{STRUCTURE}.json")
    chunk_file = CACHE / f"chunk/{sha}.chunk-v1.jsonl"
    chunks = [json.loads(l) for l in chunk_file.read_text(encoding="utf-8").splitlines()] if chunk_file.exists() else []
    secs = st["sections"] if st else []
    blocks = st["blocks"] if st else []
    bk = collections.Counter(b["kind"] for b in blocks)
    ck = collections.Counter(c["kind"] for c in chunks)
    kinds = collections.Counter(s["kind"] for s in secs)
    text_chunks = [c for c in chunks if c["kind"] == "text"]
    lens = [len(c["text"]) for c in text_chunks]
    notes = st["notes"] if st else []
    return {
        "board_id": board_id,
        "title": (st or {}).get("title") or "",
        "report_no": (st or {}).get("report_no") or "",
        "pages": ins["page_count"] if ins else "",
        "image_pdf": ins["is_image_pdf"] if ins else "",
        "text_layer_hangul": round(ins["hangul_ratio"], 2) if ins and ins.get("hangul_ratio") is not None else "",
        "ocr": pm["ocr"] if pm else "",
        "parser_backend": pm["parser_backend"] if pm else "",
        "parsed_hangul": round(pm["hangul_ratio"], 2) if pm and pm.get("hangul_ratio") is not None else "",
        "chunk_hangul": round(hangul_ratio(" ".join(c["text"] for c in text_chunks)) or 0, 2),
        "sections": len(secs),
        "numbered_sections": sum(1 for s in secs if s.get("number")),
        "has_recommendation_section": kinds.get("recommendation", 0) > 0,
        "appendix_sections": kinds.get("appendix", 0),
        "rejected_heading_candidates": sum(1 for n in notes if "번호가 이어지지 않아" in n),
        "other_notes": sum(1 for n in notes if "번호가 이어지지 않아" not in n),
        "tables": bk.get("table", 0),
        "figures": bk.get("figure", 0),
        "chunks": len(chunks),
        "text_chunks": ck.get("text", 0),
        "table_chunks": ck.get("table", 0),
        "figure_chunks": ck.get("figure", 0),
        "ocr_chunks": sum(1 for c in chunks if c.get("from_ocr")),
        "chunks_without_page": sum(1 for c in chunks if not c.get("page_start")),
        "text_chunk_median_chars": int(statistics.median(lens)) if lens else 0,
        "text_chunk_max_chars": max(lens) if lens else 0,
        "parse_warnings": " | ".join(pm.get("warnings", [])) if pm else "",
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    files = json.load(open(CACHE / "manifest.json", encoding="utf-8"))["files"]
    rows = [row(v["board_id"], v["sha256"]) for v in files.values()]
    rows.sort(key=lambda r: r["board_id"])
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    n = len(rows)
    total = lambda k: sum(r[k] for r in rows)  # noqa: E731
    print(f"보고서 {n}건, 쪽 {total('pages')}, 절 {total('sections')}, 청크 {total('chunks')}"
          f" (본문 {total('text_chunks')}, 표 {total('table_chunks')}, 그림 {total('figure_chunks')})")
    print(f"이미지 PDF {sum(r['image_pdf'] for r in rows)}, OCR {sum(r['ocr'] for r in rows)}, "
          f"백엔드 {collections.Counter(r['parser_backend'] for r in rows)}")
    print(f"보고서 번호 없음 {sum(not r['report_no'] for r in rows)}, 제목 없음 {sum(not r['title'] for r in rows)}, "
          f"권고 절 없음 {sum(not r['has_recommendation_section'] for r in rows)}, "
          f"번호 있는 절 3개 미만 {sum(r['numbered_sections'] < 3 for r in rows)}")
    print(f"쪽 없는 청크 {total('chunks_without_page')}, 청크 한글 비율 0.5 미만 "
          f"{[r['board_id'] for r in rows if r['chunk_hangul'] < 0.5]}")
    print(f"→ {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
