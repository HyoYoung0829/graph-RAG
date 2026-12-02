"""Measure native-text coverage in the frozen 24-report board sample.

uv run --with pymupdf python docs/research/extraction_quality_probe.py
Counts are screening indicators, not OCR quality scores. Blank pages, photos,
tables and text-layer errors can all produce a low count for different reasons.
"""
import csv
import hashlib
import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "evaluation/results/extraction_quality_v0.csv"


def main():
    snapshots = json.loads((ROOT / "evaluation/datasets/corpus_snapshots.json").read_text(encoding="utf-8"))
    ids = set(snapshots["araib-board-2024-2026-v0"]["board_ids"])
    with (ROOT / "docs/research/report_inventory.csv").open(encoding="utf-8-sig", newline="") as source:
        inventory = list(csv.DictReader(source))
    results = []
    for row in inventory:
        if row["게시물ID"] not in ids:
            continue
        path = ROOT / "data/raw" / row["다운로드파일명"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Hash mismatch: {path.name}")
        with pymupdf.open(path) as document:
            counts = []
            for page in document:
                text = page.get_text()
                counts.append((len(text.strip()), len(re.findall(r"[가-힣]", text))))
        results.append({"board_id": row["게시물ID"], "pages": len(counts),
                        "zero_text_pages": sum(n == 0 for n, _ in counts),
                        "under_20_hangul_pages": sum(h < 20 for _, h in counts),
                        "hangul_total": sum(h for _, h in counts), "sha256": row["sha256"]})
    results.sort(key=lambda value: value["board_id"])
    with DEST.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    print(f"Wrote {len(results)} reports: {DEST}")
    for row in sorted(results, key=lambda value: value["under_20_hangul_pages"] / value["pages"], reverse=True)[:6]:
        print(f"{row['board_id']}: {row['under_20_hangul_pages']}/{row['pages']} pages under 20 Hangul, {row['zero_text_pages']} zero text")


if __name__ == "__main__":
    main()
