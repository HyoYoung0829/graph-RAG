"""Compare vector and RRF on previously written questions with incident IDs in their gold answers."""
from __future__ import annotations

import json
import re
from collections import Counter

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .evaluate import CANDIDATES, K
from .hybrid import rrf
from .keyword import KeywordIndex, place_names
from .vector import VectorSearch

FILES = ("rail_typeset_v1.jsonl", "rail_typeset_new.jsonl", "rail_typeset_new2.jsonl")
OUT = ROOT / "evaluation/results/retrieval_incident_comparison_2026-12-09.jsonl"


def main() -> None:
    rows = []
    for name in FILES:
        path = ROOT / "evaluation/datasets" / name
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            ids = sorted(set(re.findall(r"\[(I\d+)\]", " ".join(row.get("answer_items", [])))))
            if ids:
                rows.append((name, row, ids))
    drv = driver()
    try:
        with drv.session() as session:
            chunks = session.run("MATCH (r:Report)-[:HAS_VERSION]->(:ReportVersion)-[:HAS_SECTION|HAS_SUBSECTION*1..]->(s:Section)-[:HAS_CHUNK]->(c:Chunk) RETURN DISTINCT r.report_id AS report, r.title AS title, s.path AS path, c.chunk_id AS id, c.text AS text, c.embedding_model AS model ORDER BY id").data()
            reports = session.run("MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS report, i.incident_id AS incident, r.published_date AS published").data()
        owner = {c["id"]: c["report"] for c in chunks}
        titles = {c["report"]: c["title"] for c in chunks}
        model = sorted({c["model"] for c in chunks if c["model"]})
        mapping = {r["report"]: (r["incident"], str(r["published"] or "")) for r in reports}
        kw = KeywordIndex([c["id"] for c in chunks], [f"[{c['title']}] {c['path']}\n{c['text']}" for c in chunks], place_names(list(titles.values())))
        vec = VectorSearch(drv)
        results = []
        for name, row, ids in rows:
            available = {incident for report, (incident, date) in mapping.items() if report in titles and date and date <= row["as_of"]}
            if not set(ids) <= available:
                raise ValueError(f"{row['id']}: 정답 사고의 공개 보고서가 없음: {set(ids) - available}")
            exclude = frozenset(cid for cid, report in owner.items() if report not in mapping or not mapping[report][1] or mapping[report][1] > row["as_of"])
            query = " ".join(filter(None, (row.get("context"), row["question"])))
            bm = kw.search(query, CANDIDATES, exclude)
            ve = vec.search(query, CANDIDATES, exclude)
            rankings = {"vector": ve[:K], "rrf": rrf(bm, ve, k=K)}
            result = {"source": name, "id": row["id"], "type": row["type"], "as_of": row["as_of"], "query": query, "gold_incidents": ids}
            for method, hits in rankings.items():
                incident_ranks = {incident: next((h.rank for h in hits if mapping[owner[h.chunk_id]][0] == incident), None) for incident in ids}
                result[method] = {"ranks": incident_ranks, "chunks": [h.chunk_id for h in hits]}
            results.append(result)
            print(f"{len(results)}/{len(rows)} {row['id']}", flush=True)
    finally:
        drv.close()
    config = {"files": FILES, "questions": len(results), "reports": len(titles), "chunks": len(chunks), "model": model, "k": K, "candidates": CANDIDATES, "rrf_k": 60, "criterion": "gold answer_items incident IDs; any available report chunk for incident", "query": "context + question", "corpus": "Neo4j report chunks and section paths"}
    OUT.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [{"config": config}, *results]) + "\n", encoding="utf-8")
    for method in ("vector", "rrf"):
        ranks = [rank for row in results for rank in row[method]["ranks"].values()]
        print(method, "questions", len(results), "incidents", len(ranks), "hits", sum(rank is not None for rank in ranks), "mrr", round(sum(1/rank for rank in ranks if rank) / len(ranks), 3))
    print("types", dict(Counter(row["type"] for row in results)))
    print(OUT)


if __name__ == "__main__":
    main()
