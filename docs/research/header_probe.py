"""Probe one known misleading running header using page-level character BM25.

uv run --with pymupdf python docs/research/header_probe.py
The intervention removes only a visually checked header from two pages. It is
not a general header removal algorithm or an independent retrieval benchmark.
"""
import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
QUERY = "도안 증평 화물열차 탈선 사고 안전권고"


def tokens(text):
    value = re.sub(r"\s+", "", text)
    return [value[i:i + 2] for i in range(len(value) - 1)]


def scores(pages):
    counts = [Counter(tokens(page[2])) for page in pages]
    frequency = Counter()
    for count in counts:
        frequency.update(count.keys())
    total = len(counts)
    average = sum(sum(count.values()) for count in counts) / total
    results = []
    for page, count in zip(pages, counts):
        length = sum(count.values())
        score = 0.0
        for token in set(tokens(QUERY)):
            tf = count[token]
            if tf:
                idf = math.log(1 + (total - frequency[token] + 0.5) / (frequency[token] + 0.5))
                score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length / average))
        results.append((page[0], page[1], score))
    return sorted(results, key=lambda item: item[2], reverse=True)


def main():
    snapshots = json.loads((ROOT / "evaluation/datasets/corpus_snapshots.json").read_text(encoding="utf-8"))
    ids = set(snapshots["araib-board-2024-2026-v0"]["board_ids"])
    with (ROOT / "docs/research/report_inventory.csv").open(encoding="utf-8-sig", newline="") as file:
        inventory = list(csv.DictReader(file))
    before, after = [], []
    for row in inventory:
        ident = row["게시물ID"]
        if ident not in ids:
            continue
        path = ROOT / "data/raw" / row["다운로드파일명"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Hash mismatch: {ident}")
        with pymupdf.open(path) as document:
            for index, page in enumerate(document):
                text = page.get_text()
                cleaned = text
                if ident == "263035" and index + 1 in (45, 46):
                    blocks = page.get_text("blocks")
                    header = [block[4] for block in blocks if block[1] < 75 and "도안" in block[4]]
                    if len(header) != 1:
                        raise ValueError(f"Expected one matching header on page {index + 1}")
                    cleaned = text.replace(header[0], "", 1)
                if text:
                    before.append((ident, index + 1, text))
                    after.append((ident, index + 1, cleaned))
    result = {}
    for mode, pages in (("native", before), ("two_headers_removed", after)):
        ranked = scores(pages)
        ranks = {f"{ident}:{page}": next(i for i, value in enumerate(ranked, 1) if value[:2] == (ident, page))
                 for ident, page in [("261009", 37), ("263035", 45), ("263035", 46)]}
        result[mode] = {"ranks": ranks, "top_5": [[a, b, round(c, 3)] for a, b, c in ranked[:5]]}
    print(json.dumps({"query": QUERY, "pages": len(before), "result": result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
