"""Contrast a metadata count with the coverage of top-k lexical pages.

uv run --with pymupdf python docs/research/aggregation_probe.py
Curated metadata is an input, not an independently verified ground truth.
Each board record is counted once; record-to-incident identity is not proven.
"""
import csv
import hashlib
import json
import sqlite3
from pathlib import Path

import pymupdf
import header_probe

ROOT = Path(__file__).resolve().parents[2]


def main():
    snapshot = json.loads((ROOT / "evaluation/datasets/corpus_snapshots.json").read_text(encoding="utf-8"))
    allowed = set(snapshot["araib-board-2024-2026-v0"]["board_ids"])
    with (ROOT / "docs/research/incident_metadata.csv").open(encoding="utf-8-sig", newline="") as file:
        metadata = list(csv.DictReader(file))
    with (ROOT / "docs/research/report_inventory.csv").open(encoding="utf-8-sig", newline="") as file:
        inventory = list(csv.DictReader(file))
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE report(board_id TEXT PRIMARY KEY, incident_date TEXT NOT NULL);
        CREATE TABLE recipient(board_id TEXT NOT NULL, name TEXT NOT NULL,
                               PRIMARY KEY(board_id, name));
    """)
    for row in metadata:
        ident = row["게시물ID"]
        if ident not in allowed:
            continue
        db.execute("INSERT INTO report VALUES (?, ?)", (ident, row["발생일"]))
        for organization in row["권고수신기관_확인분"].split(";"):
            if organization != "미검증":
                db.execute("INSERT INTO recipient VALUES (?, ?)", (ident, organization))
    found = db.execute("""
        SELECT DISTINCT r.board_id FROM report r
        JOIN recipient s ON s.board_id = r.board_id
        WHERE r.incident_date >= ? AND r.incident_date < ? AND s.name = ?
        ORDER BY r.board_id
    """, ("2024-01-01", "2025-01-01", "한국철도공사")).fetchall()
    expected = {r[0] for r in found}
    pages = []
    for row in inventory:
        ident = row["게시물ID"]
        if ident not in allowed:
            continue
        path = ROOT / "data/raw" / row["다운로드파일명"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Hash mismatch: {ident}")
        with pymupdf.open(path) as document:
            for index, page in enumerate(document):
                text = page.get_text()
                if text:
                    pages.append((ident, index + 1, text))
    header_probe.QUERY = "2024년 한국철도공사 사고 안전권고"
    ranked = header_probe.scores(pages)
    coverage = {}
    for k in (5, 10, 20, 50):
        retrieved = {ident for ident, _, _ in ranked[:k]}
        coverage[str(k)] = {"matching_reports": len(retrieved & expected),
                            "matching_ids": sorted(retrieved & expected),
                            "other_reports": len(retrieved - expected)}
    print(json.dumps({"query": header_probe.QUERY, "metadata_report_count": len(expected),
                      "expected_board_ids": sorted(expected), "top_k_coverage": coverage},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
