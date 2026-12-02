"""Validate frozen corpus membership, local file hashes and development evidence pages.

Run from any directory: uv run --with pymupdf python docs/research/validate_corpus.py
This verifies structural consistency, not whether an answer follows from its sources.
"""
import csv
import hashlib
import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def main():
    inventory = rows(ROOT / "docs/research/report_inventory.csv")
    metadata = rows(ROOT / "docs/research/incident_metadata.csv")
    board = rows(ROOT / "docs/research/board_2024_2026.csv")
    by_id = {row["게시물ID"]: row for row in inventory}
    assert len(by_id) == len(inventory), "duplicate inventory board ID"
    assert len({row["게시물ID"] for row in metadata}) == len(metadata)
    assert set(by_id) == {row["게시물ID"] for row in metadata}
    assert len({row["게시물ID"] for row in board}) == len(board)
    snapshots = json.loads((ROOT / "evaluation/datasets/corpus_snapshots.json").read_text(encoding="utf-8"))
    for name, snapshot in snapshots.items():
        ids = snapshot["board_ids"]
        assert len(ids) == len(set(ids)) and set(ids) <= set(by_id), name
    assert len(snapshots["rail-11-v0"]["board_ids"]) == 11
    assert len(snapshots["rail-18-v0"]["board_ids"]) == 18
    assert set(snapshots["rail-11-v0"]["board_ids"]) < set(snapshots["rail-18-v0"]["board_ids"])
    assert set(snapshots["araib-board-2024-2026-v0"]["board_ids"]) == {row["게시물ID"] for row in board}
    assert len(board) == 24
    for row in inventory:
        path = ROOT / "data/raw" / row["다운로드파일명"]
        assert path.is_file(), path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], path
        with pymupdf.open(path) as document:
            assert len(document) == int(row["PDF페이지수"]), path
    for row in board:
        assert row["sha256"] == by_id[row["게시물ID"]]["sha256"]
        assert row["게시판등록일"][:4] in {"2024", "2025", "2026"}
    cases = [json.loads(line) for line in (ROOT / "evaluation/datasets/rail_survey_dev.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert len({case["id"] for case in cases}) == len(cases)
    for case in cases:
        allowed = set(snapshots[case["corpus_id"]]["board_ids"])
        for evidence in case["evidence"]:
            doc_id, page = evidence["board_id"], evidence["pdf_page"]
            assert doc_id in allowed, (case["id"], doc_id)
            assert 1 <= page <= int(by_id[doc_id]["PDF페이지수"]), (case["id"], page)
    case9 = next(case for case in cases if case["id"] == "dev-09")
    selected = {row["게시물ID"] for row in board if row["게시판등록일"].startswith("2024") and row["사고발생일_확인분"].startswith("2023")}
    assert selected == set(case9["expected_board_ids"]), selected
    case10 = next(case for case in cases if case["id"] == "dev-10")
    selected10 = {row["게시물ID"] for row in metadata
                  if row["게시물ID"] in snapshots[case10["corpus_id"]]["board_ids"]
                  and row["발생일"].startswith("2024")
                  and "한국철도공사" in row["권고수신기관_확인분"].split(";")}
    assert selected10 == set(case10["expected_board_ids"]), selected10
    print(f"OK: {len(inventory)} hashes/page counts, {len(board)} board rows, {len(snapshots)} snapshots, {len(cases)} development cases")
    print(f"OK: dev-09 metadata selection has {len(selected)} board records; factual and visual review still required")
    print(f"OK: dev-10 metadata selection has {len(selected10)} board records; factual and visual review still required")


if __name__ == "__main__":
    main()
