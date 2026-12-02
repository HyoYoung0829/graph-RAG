"""Validate the temporal research fixtures and SQLite snapshot invariants.

Run: uv run --with pymupdf python docs/research/temporal_probe.py
This is a data diagnostic, not an implementation of the application.
"""
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "docs/research/temporal_pairs.csv"
CASES = ROOT / "evaluation/datasets/rail_temporal_dev.jsonl"
DOWNLOADS = ROOT / "data/raw"

# One observable substring for each evidence page. This checks page provenance,
# not whether the complete expected answer is semantically correct.
NEEDLES = {
    ("245743", 16): "아직확정되지않았다",
    ("246235", 41): "기관사가전도주시",
    ("245181", 19): "아직확정되지않았다",
    ("246234", 44): "공기를관통하지않아서",
    ("241417", 42): "아직확정되지않았다",
    ("243404", 46): "1차스프링이경화된차량",
    ("245743", 1): "2020년6월11일",
    ("246235", 1): "2020년6월11일",
}


def normalize(text):
    return re.sub(r"\s+", "", text)


def main():
    with MANIFEST.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines()]
    by_id = {row["board_id"]: row for row in rows}
    assert len(by_id) == len(rows) == 8

    for row in rows:
        path = DOWNLOADS / row["filename"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], path.name

    for case in cases:
        available = set(case["available_board_ids"])
        for board_id in available:
            row = by_id[board_id]
            assert row["incident_id"] == case["incident"]
            assert row["board_registered_date"] <= case["as_of"]
        for evidence in case["evidence"]:
            board_id, page = evidence["board_id"], evidence["pdf_page"]
            assert board_id in available
            with pymupdf.open(DOWNLOADS / by_id[board_id]["filename"]) as document:
                actual = normalize(document[page - 1].get_text())
            assert NEEDLES[(board_id, page)] in actual, (case["id"], board_id, page)

    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript("""
        CREATE TABLE incident (id TEXT PRIMARY KEY);
        CREATE TABLE document (
            board_id TEXT PRIMARY KEY,
            incident_id TEXT NOT NULL REFERENCES incident(id),
            registered_date TEXT NOT NULL,
            stage TEXT NOT NULL
        );
    """)
    for row in rows:
        with connection:
            connection.execute("INSERT OR IGNORE INTO incident VALUES (?)", (row["incident_id"],))
            connection.execute(
                "INSERT OR IGNORE INTO document VALUES (?, ?, ?, ?)",
                (row["board_id"], row["incident_id"], row["board_registered_date"], row["stage"]),
            )
    before = connection.execute("SELECT count(*) FROM document").fetchone()[0]
    with connection:
        for row in rows:
            connection.execute(
                "INSERT OR IGNORE INTO document VALUES (?, ?, ?, ?)",
                (row["board_id"], row["incident_id"], row["board_registered_date"], row["stage"]),
            )
    assert connection.execute("SELECT count(*) FROM document").fetchone()[0] == before == 8
    assert connection.execute("SELECT count(*) FROM incident").fetchone()[0] == 4

    snapshots = [("2021-07-15", 1, "중간"), ("2021-08-04", 2, "최종")]
    for as_of, expected_documents, latest_stage in snapshots:
        found = connection.execute(
            "SELECT stage FROM document WHERE incident_id = ? AND registered_date <= ? ORDER BY registered_date",
            ("sanggye", as_of),
        ).fetchall()
        assert len(found) == expected_documents and found[-1][0] == latest_stage

    try:
        with connection:
            connection.execute("INSERT INTO incident VALUES (?)", ("rollback-probe",))
            raise RuntimeError("simulated failure")
    except RuntimeError:
        pass
    assert connection.execute(
        "SELECT count(*) FROM incident WHERE id = ?", ("rollback-probe",)
    ).fetchone()[0] == 0
    print(f"Verified {len(rows)} PDF hashes, {len(cases)} temporal fixtures, 4 incident IDs.")
    print("SQLite diagnostic: two dated snapshots, duplicate replay, and transaction rollback passed.")


if __name__ == "__main__":
    main()
