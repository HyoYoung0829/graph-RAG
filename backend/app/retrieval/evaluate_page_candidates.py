"""Compare retrieval candidates on pre-existing page-labelled questions, without changing the live path."""
from __future__ import annotations

import json
import sys
import argparse
from collections import Counter

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .diagnose_rrf import unique_reports, weighted_rrf
from .evaluate import CANDIDATES, K, _queries
from .hybrid import rrf
from .keyword import Hit, KeywordIndex, place_names
from .vector import VectorSearch

OUT = ROOT / "evaluation/results/retrieval_page_candidates_2026-12-09.jsonl"
METHODS = ("vector", "rrf", "weighted", "vector_unique", "weighted_unique", "vector_cap2", "weighted_cap2")


def cap_reports(hits, owner, limit):
    counts = Counter()
    kept = []
    for hit in hits:
        report = owner[hit.chunk_id]
        if counts[report] < limit:
            counts[report] += 1
            kept.append(Hit(hit.chunk_id, hit.score, len(kept) + 1))
    return kept


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="새로 만든 질문만 평가")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    base = ROOT / "evaluation/datasets"
    datasets = {}
    for name, file in (("dev", "rail_survey_dev.jsonl"), ("variant", "rail_variant_dev.jsonl"), ("final", "rail_scenario_final.jsonl")):
        datasets[name] = [json.loads(line) for line in (base / file).read_text(encoding="utf-8").splitlines() if line.strip()]
    final_queries = _queries(datasets["final"], "context")
    if args.fresh:
        rows = [json.loads(line) for line in (base / "retrieval_fresh_20261209.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        datasets = {split: [r for r in rows if r["split"] == split] for split in ("dev", "check")}
    drv = driver()
    try:
        with drv.session() as session:
            chunks = session.run("MATCH (r:Report)-[:HAS_VERSION]->(:ReportVersion)-[:HAS_SECTION|HAS_SUBSECTION*1..]->(s:Section)-[:HAS_CHUNK]->(c:Chunk) RETURN DISTINCT r.report_id AS report, r.title AS title, r.published_date AS published, s.path AS path, c.chunk_id AS id, c.text AS text, c.page_start AS lo, c.page_end AS hi ORDER BY id").data()
        owner = {c["id"]: c["report"] for c in chunks}
        by_id = {c["id"]: c for c in chunks}
        titles = {c["report"]: c["title"] for c in chunks}
        kw = KeywordIndex([c["id"] for c in chunks], [f"[{c['title']}] {c['path']}\n{c['text']}" for c in chunks], place_names(list(titles.values())))
        vec = VectorSearch(drv)
        out = []
        for name, rows in datasets.items():
            for row in rows:
                query = final_queries[row["id"]] if name == "final" else row["question"]
                excluded_boards = set(row.get("unavailable_board_ids", []))
                hidden = frozenset(c["id"] for c in chunks if c["report"] in excluded_boards)
                b = kw.search(query, CANDIDATES, hidden)
                v = vec.search(query, CANDIDATES, hidden)
                w = weighted_rrf(b, v, 0.5)
                ranks = {"vector": v[:K], "rrf": rrf(b, v, k=K), "weighted": w[:K],
                         "vector_unique": unique_reports(v, owner)[:K], "weighted_unique": unique_reports(w, owner)[:K],
                         "vector_cap2": cap_reports(v, owner, 2)[:K], "weighted_cap2": cap_reports(w, owner, 2)[:K]}
                evidence = row["evidence"] + (row.get("supporting_evidence", []) if name == "final" else [])
                targets = []
                for e in evidence:
                    target = {"board_id": e["board_id"], "page": e["pdf_page"]}
                    for method, hits in ranks.items():
                        target[method] = next((h.rank for h in hits if by_id[h.chunk_id]["report"] == e["board_id"] and by_id[h.chunk_id]["lo"] <= e["pdf_page"] <= by_id[h.chunk_id]["hi"]), None)
                    targets.append(target)
                out.append({"dataset": name, "id": row["id"], "category": row.get("category", row.get("answerability")), "query": query, "targets": targets,
                            "chunks": {m: [h.chunk_id for h in hits] for m, hits in ranks.items()}})
                print(name, row["id"], flush=True)
    finally:
        drv.close()
    config = {"datasets": {k: len(v) for k, v in datasets.items()}, "chunks": len(chunks), "reports": len(titles), "candidate_count": CANDIDATES, "k": K,
              "rrf_k": 60, "bm25_weight": 0.5, "query": "final: context + earlier questions + question; others: question", "source": "real report chunks"}
    output = OUT.with_name("retrieval_fresh_candidates_2026-12-09.jsonl") if args.fresh else OUT
    output.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [{"config": config}, *out]) + "\n", encoding="utf-8")
    for name in datasets:
        targets = [e for row in out if row["dataset"] == name for e in row["targets"]]
        print(name, "targets", len(targets), {m: sum(e[m] is not None for e in targets) for m in METHODS})
    print(output)


if __name__ == "__main__":
    main()
