"""Exploratory lexical, vector and RRF retrieval on a frozen PDF sample.

uv run --with pymupdf --with sentence-transformers python docs/research/retrieval_probe.py
This is a development diagnostic, not a benchmark or production pipeline.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pymupdf
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]
DOWNLOADS = ROOT / "data/raw"
MANIFEST = ROOT / "docs/research/report_inventory.csv"
SURVEY_11 = {"264913", "268424", "267917", "266189", "261010", "267356",
             "251535", "258420", "263036", "236759", "269582"}
QUERIES = [
    ("원인 직접", "북영천 화산 차축 베어링 사고원인", [("261010", 63)]),
    ("기관 권고", "도담 성신양회 안전권고", [("268424", 67)]),
    ("각주 조치", "구로 긴급 권고 한국철도공사 시행", [("266189", 79)]),
    ("두 사고 비교", "북영천 금호 화산 화물열차 공통 사고 원인 기여요인 차이",
     [("258420", 47), ("261010", 63)]),
    ("CCTV 권고", "동대구 경주 차륜 CCTV 안전권고", [("264913", 72)]),
]
MODEL = "intfloat/multilingual-e5-small"
MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
WINDOW = 500
OVERLAP = 100


def grams(value):
    value = re.sub(r"\s+", "", value)
    return [value[i:i + 2] for i in range(len(value) - 1)]


def make_chunks(ocr_page=None):
    chunks = []
    with MANIFEST.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row["게시물ID"] not in SURVEY_11:
                continue
            path = DOWNLOADS / row["다운로드파일명"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError(f"Hash mismatch: {path.name}")
            with pymupdf.open(path) as document:
                for page_index, page in enumerate(document):
                    text = page.get_text()
                    if ocr_page is not None and row["게시물ID"] == "264913" and page_index == 71:
                        text = ocr_page
                    text = re.sub(r"\s+", " ", text).strip()
                    for offset in range(0, len(text), WINDOW - OVERLAP):
                        value = text[offset:offset + WINDOW]
                        if value:
                            chunks.append({"id": row["게시물ID"], "page": page_index + 1,
                                           "offset": offset, "text": value})
    return chunks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ocr-page", type=Path, help="Output of ocr_probe.py for board 264913 PDF page 72; local only")
    args = parser.parse_args()
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    ocr_page = None
    if args.ocr_page:
        raw = args.ocr_page.read_text(encoding="utf-8")
        if "=== OCR ===" not in raw or "page: 72" not in raw:
            raise ValueError("Expected ocr_probe.py output for PDF page 72")
        ocr_page = raw.split("=== OCR ===", 1)[1].strip()
        if not ocr_page:
            raise ValueError("OCR text is empty")
    print("page_72_mode:", "OCR replacement" if ocr_page else "native", flush=True)
    chunks = make_chunks(ocr_page)
    print("chunks:", len(chunks), flush=True)
    model = SentenceTransformer(MODEL, revision=MODEL_REVISION, device="cpu")
    import torch
    torch.set_num_threads(4)
    token_lengths = [len(ids) for ids in model.tokenizer(
        ["passage: " + x["text"] for x in chunks], truncation=False
    )["input_ids"]]
    print("model_max_tokens:", model.max_seq_length,
          "truncated_chunks:", sum(n > model.max_seq_length for n in token_lengths), flush=True)
    started = time.perf_counter()
    vectors = model.encode(
        ["passage: " + x["text"] for x in chunks],
        batch_size=16, normalize_embeddings=True, show_progress_bar=True,
    )
    print("embedding_seconds:", round(time.perf_counter() - started, 1), flush=True)

    counts = [Counter(grams(chunk["text"])) for chunk in chunks]
    document_frequency = Counter()
    for count in counts:
        document_frequency.update(count.keys())
    average_length = sum(sum(c.values()) for c in counts) / len(counts)
    total = len(counts)

    for label, query, expected in QUERIES:
        query_vector = model.encode(["query: " + query], normalize_embeddings=True)[0]
        vector_scores = np.matmul(vectors, query_vector)
        lexical_scores = []
        for count in counts:
            length = sum(count.values())
            score = 0.0
            for token in set(grams(query)):
                frequency = count[token]
                if frequency:
                    idf = math.log(1 + (total - document_frequency[token] + 0.5) /
                                   (document_frequency[token] + 0.5))
                    score += idf * frequency * 2.2 / (frequency + 1.2 * (0.25 + 0.75 * length / average_length))
            lexical_scores.append(score)
        lexical_rank = sorted(range(total), key=lambda i: lexical_scores[i], reverse=True)
        vector_rank = np.argsort(-vector_scores).tolist()
        fused = defaultdict(float)
        for ranked in (lexical_rank[:20], vector_rank[:20]):
            for rank, index in enumerate(ranked, 1):
                fused[index] += 1 / (60 + rank)
        fused_rank = sorted(fused, key=fused.get, reverse=True)

        def page_ranks(ranking):
            pages = []
            for index in ranking:
                page = (chunks[index]["id"], chunks[index]["page"])
                if page not in pages:
                    pages.append(page)
            return {f"{doc}:{page}": (pages.index((doc, page)) + 1 if (doc, page) in pages else None)
                    for doc, page in expected}, pages[:5]

        print(json.dumps({"label": label, "question": query, "expected": expected,
                          "lexical": page_ranks(lexical_rank),
                          "vector": page_ranks(vector_rank),
                          "rrf_top20": page_ranks(fused_rank)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
