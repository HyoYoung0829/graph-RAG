"""Exploratory page-level BM25 over the downloaded survey PDFs.

Run: uv run --with pymupdf python docs/research/page_search_probe.py
This diagnostic does not evaluate answer accuracy.
"""
import csv
import hashlib
import math
import re
from collections import Counter
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "docs/research/report_inventory.csv"
PDF_DIR = ROOT / "data/raw"
SURVEY_11 = {"264913", "268424", "267917", "266189", "261010", "267356",
             "251535", "258420", "263036", "236759", "269582"}
QUERIES = {
    "북영천화산 원인": "북영천 화산 차축 베어링 사고원인",
    "도담 성신양회 권고": "도담 성신양회 안전권고",
    "구로 긴급 권고 조치": "구로 긴급 권고 한국철도공사 시행",
    "동대구 경주 차륜 CCTV 권고": "동대구 경주 차륜 CCTV 안전권고",
}


def bigrams(text):
    text = re.sub(r"\s+", "", text)
    return [text[index:index + 2] for index in range(len(text) - 1)]


def main():
    pages = []
    with MANIFEST.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row["게시물ID"] not in SURVEY_11:
                continue
            path = PDF_DIR / row["다운로드파일명"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError(f"PDF hash mismatch: {path.name}")
            with pymupdf.open(path) as document:
                for index, page in enumerate(document):
                    tokens = bigrams(page.get_text())
                    if tokens:
                        pages.append((row["게시물ID"], index + 1, Counter(tokens), len(tokens)))

    frequencies = Counter()
    for _, _, counts, _ in pages:
        frequencies.update(counts.keys())
    total = len(pages)
    average_length = sum(length for _, _, _, length in pages) / total

    for label, question in QUERIES.items():
        scores = []
        for doc_id, page, counts, length in pages:
            score = 0.0
            for token in set(bigrams(question)):
                count = counts[token]
                if count:
                    inverse_frequency = math.log(1 + (total - frequencies[token] + 0.5) / (frequencies[token] + 0.5))
                    score += inverse_frequency * count * 2.2 / (count + 1.2 * (0.25 + 0.75 * length / average_length))
            scores.append((score, doc_id, page))
        print(label, sorted(scores, reverse=True)[:5])
    print("indexed pages:", total)


if __name__ == "__main__":
    main()
