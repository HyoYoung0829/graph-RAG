"""158건 전체의 텍스트 층 상태 검사.

쪽마다 추출되는 글자 수를 세어 OCR이 필요한 문서를 찾는다. 글자가 30자 미만인 쪽을
'글자 없는 쪽'으로 보고, 그런 쪽이 절반 이상이면 이미지 PDF로 분류한다.
OCR·LLM은 쓰지 않는다.

실행 (저장소 루트):
    uv run --project backend --group research --env-file .env python docs/research/text_layer_scan.py

산출물 (Git 제외): data/processed/structure_probe/text_layer.csv
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).parent))
from structure_probe import OUT, fetch, load_manifest, storage_client  # noqa: E402

LOW_CHARS = 30
IMAGE_PDF_RATIO = 0.5


def measure(path: Path, meta: dict, rank: int) -> dict:
    doc = fitz.open(path)
    chars = [len(p.get_text().strip()) for p in doc]
    low = sum(1 for c in chars if c < LOW_CHARS)
    return {
        "rank": rank,
        "board_id": meta["board_id"],
        "pages": len(chars),
        "low_text_pages": low,
        "low_ratio": round(low / len(chars), 3) if chars else 1.0,
        "image_pdf": bool(chars) and low / len(chars) >= IMAGE_PDF_RATIO,
        "creator": (doc.metadata.get("creator") or "").strip()[:40],
        "producer": (doc.metadata.get("producer") or "").strip()[:40],
        "created": (doc.metadata.get("creationDate") or "")[2:10],
        "filename": meta["filename"],
    }


def main() -> None:
    client, base, bucket = storage_client()
    files = sorted(load_manifest(client, base, bucket)["files"].values(), key=lambda f: int(f["board_id"]))
    with ThreadPoolExecutor(max_workers=6) as pool:
        paths = list(pool.map(lambda f: fetch(client, base, bucket, f), files))
    rows = [measure(p, f, i + 1) for i, (p, f) in enumerate(zip(paths, files))]
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "text_layer.csv").open("w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    img = [r for r in rows if r["image_pdf"]]
    partial = [r for r in rows if not r["image_pdf"] and r["low_ratio"] >= 0.1]
    print(f"전체 {len(rows)}건 {sum(r['pages'] for r in rows)}쪽")
    print(f"이미지 PDF {len(img)}건 {sum(r['pages'] for r in img)}쪽 (그중 글자 없는 쪽 {sum(r['low_text_pages'] for r in img)})")
    print("이미지 PDF 만든 도구:", Counter(r["creator"] or r["producer"] for r in img).most_common())
    print("이미지 PDF 게시 순번:", [r["rank"] for r in img])
    print("이미지 PDF 생성연도:", sorted(Counter(r["created"][:4] for r in img).items()))
    print(f"부분적으로 글자 없는 쪽이 10% 이상인 텍스트 PDF {len(partial)}건:",
          [(r["rank"], r["board_id"], r["low_ratio"]) for r in partial])
    print("전체 만든 도구:", Counter(r["creator"] or r["producer"] for r in rows).most_common(12))


if __name__ == "__main__":
    main()
