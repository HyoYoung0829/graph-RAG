"""인제스트 설계 전 보고서 구조 분석.

Storage에 적재된 158건 중 게시물 ID 순서(=게시 순서)에 고르게 퍼진 10건을 골라
내려받고, 페이지별 텍스트 층·이미지·표·머리글·목차 상태를 PyMuPDF로 측정한다.

실행 (저장소 루트):
    uv run --project backend --group research --env-file .env python docs/research/structure_probe.py

산출물 (Git 제외):
    data/raw/archive/{게시물ID}/{sha256}.pdf
    data/processed/structure_probe/pages.jsonl   페이지 단위 측정값
    data/processed/structure_probe/docs.csv      문서 단위 요약
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import fitz  # PyMuPDF
import httpx

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/archive"
OUT = ROOT / "data/processed/structure_probe"
MANIFEST = ROOT / "data/processed/railway_archive.json"
SAMPLE_SIZE = 10

HANGUL = re.compile(r"[가-힣]")
LETTER = re.compile(r"[가-힣A-Za-z]")
PUA = re.compile(r"[-�]")
HEADING = re.compile(r"^\s*(제\s*\d+\s*[장절]|\d+(\.\d+)*\.?\s+\S|[가-하]\.\s+\S|[IVX]+\.\s+\S)")


def storage_client() -> tuple[httpx.Client, str, str]:
    base = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SECRET_KEY"]
    headers = {"Authorization": f"Bearer {key}", "apikey": key}
    return httpx.Client(timeout=120, headers=headers), base, os.environ["SUPABASE_STORAGE_BUCKET"]


def load_manifest(client: httpx.Client, base: str, bucket: str) -> dict:
    if not MANIFEST.exists():
        r = client.get(f"{base}/storage/v1/object/{bucket}/manifests/railway_archive.json")
        r.raise_for_status()
        MANIFEST.write_text(r.text, encoding="utf-8")
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def pick_spread(files: list[dict], n: int) -> list[dict]:
    """게시물 ID 순으로 정렬한 뒤 처음부터 끝까지 같은 간격으로 n건을 고른다."""
    ordered = sorted(files, key=lambda f: int(f["board_id"]))
    idx = [round(i * (len(ordered) - 1) / (n - 1)) for i in range(n)]
    return [ordered[i] | {"rank": i + 1, "of": len(ordered)} for i in idx]


def fetch(client: httpx.Client, base: str, bucket: str, f: dict) -> Path:
    path = RAW / f["board_id"] / f"{f['sha256']}.pdf"
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != f["sha256"]:
        r = client.get(f"{base}/storage/v1/object/{bucket}/{f['object_path']}")
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != f["sha256"]:
            raise ValueError(f"해시 불일치: {f['board_id']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    return path


def edge_lines(page: fitz.Page, band: float = 0.08) -> tuple[list[str], list[str]]:
    """페이지 위·아래 띠 영역의 텍스트 줄(숫자는 #으로 바꿔 쪽번호 차이를 무시)."""
    h = page.rect.height
    top, bottom = [], []
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        line = re.sub(r"\d+", "#", " ".join(text.split()))
        if not line:
            continue
        if y1 <= h * band:
            top.append(line)
        elif y0 >= h * (1 - band):
            bottom.append(line)
    return top, bottom


def analyze_page(page: fitz.Page) -> dict:
    text = page.get_text("text")
    letters = LETTER.findall(text)
    area = page.rect.width * page.rect.height
    images = page.get_image_info()
    covered = max((abs(fitz.Rect(i["bbox"]) & page.rect) / area for i in images), default=0.0)
    try:
        tables = len(page.find_tables().tables)
    except Exception:
        tables = -1
    headings = [ln.strip() for ln in text.splitlines() if HEADING.match(ln) and len(ln.strip()) <= 40]
    return {
        "page": page.number + 1,
        "chars": len(text.strip()),
        "hangul_ratio": round(len(HANGUL.findall(text)) / len(letters), 3) if letters else None,
        "broken_chars": len(PUA.findall(text)),
        "images": len(images),
        "max_image_cover": round(covered, 3),
        "tables": tables,
        "drawings": len(page.get_drawings()),
        "headings": headings[:6],
    }


def classify(p: dict) -> str:
    if p["chars"] < 30 and p["max_image_cover"] > 0.6:
        return "scan"
    if p["chars"] < 30:
        return "empty_or_figure"
    if p["hangul_ratio"] is not None and p["hangul_ratio"] < 0.3:
        return "garbled_or_latin"
    return "text"


def analyze_doc(path: Path, meta: dict) -> tuple[dict, list[dict]]:
    doc = fitz.open(path)
    pages, tops, bottoms = [], Counter(), Counter()
    for page in doc:
        p = analyze_page(page)
        p["kind"] = classify(p)
        p["board_id"] = meta["board_id"]
        pages.append(p)
        t, b = edge_lines(page)
        tops.update(set(t))
        bottoms.update(set(b))
    n = len(pages)
    repeated = lambda c: [s for s, k in c.most_common(5) if k >= max(3, n * 0.3)]
    kinds = Counter(p["kind"] for p in pages)
    summary = {
        "rank": f"{meta['rank']}/{meta['of']}",
        "board_id": meta["board_id"],
        "filename": meta["filename"],
        "mb": round(meta["bytes"] / 1e6, 1),
        "pages": n,
        "text_pages": kinds["text"],
        "scan_pages": kinds["scan"],
        "empty_or_figure_pages": kinds["empty_or_figure"],
        "garbled_pages": kinds["garbled_or_latin"],
        "broken_chars": sum(p["broken_chars"] for p in pages),
        "images": sum(p["images"] for p in pages),
        "pages_with_images": sum(1 for p in pages if p["images"]),
        "tables": sum(max(p["tables"], 0) for p in pages),
        "pages_with_tables": sum(1 for p in pages if p["tables"] > 0),
        "toc_entries": len(doc.get_toc()),
        "repeated_header": " | ".join(repeated(tops))[:120],
        "repeated_footer": " | ".join(repeated(bottoms))[:120],
        "producer": (doc.metadata.get("producer") or "")[:40],
        "creator": (doc.metadata.get("creator") or "")[:40],
    }
    return summary, pages


def main() -> None:
    client, base, bucket = storage_client()
    manifest = load_manifest(client, base, bucket)
    sample = pick_spread(list(manifest["files"].values()), SAMPLE_SIZE)
    OUT.mkdir(parents=True, exist_ok=True)
    summaries = []
    with (OUT / "pages.jsonl").open("w", encoding="utf-8") as pf:
        for meta in sample:
            path = fetch(client, base, bucket, meta)
            summary, pages = analyze_doc(path, meta)
            summaries.append(summary)
            for p in pages:
                pf.write(json.dumps(p, ensure_ascii=False) + "\n")
            print(f"[{summary['rank']}] {meta['board_id']} {summary['pages']}쪽 완료", file=sys.stderr)
    with (OUT / "docs.csv").open("w", encoding="utf-8-sig", newline="") as cf:
        w = csv.DictWriter(cf, fieldnames=list(summaries[0]))
        w.writeheader()
        w.writerows(summaries)
    print(json.dumps(summaries, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
