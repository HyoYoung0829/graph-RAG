"""그래프 적재: 사고·원인·권고·기관을 Neo4j에 넣는다. 기존 문서 계층(Report→ReportVersion→Section→Chunk)에 붙인다.

스키마 (3.2 그래프 스키마)
    (:Report)-[:ABOUT]->(:Incident)
    (:Report)-[:FOUND_CAUSE]->(:Cause)-[:EVIDENCE]->(:Chunk)
    (:Report)-[:ISSUED]->(:Recommendation)-[:EVIDENCE]->(:Chunk)
    (:Recommendation)-[:TO {raw_name, note}]->(:Organization)
    (:Recommendation)-[:ADDRESSES {basis}]->(:Cause)
Report에는 공개일·발생일·보고서 종류를, Incident에는 발생일·종류·화물 여부·노선·장소를 둔다.

같은 입력으로 다시 돌리면 그래프가 바뀌지 않는다. 보고서마다 이전 원인·권고를 지우고 다시 만든다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.load
"""
from __future__ import annotations

import json
import re
import sys

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from . import meta, orgs
from .extract import EXTRACTED, PROMPT_VERSION

SCHEMA = [
    "CREATE CONSTRAINT incident_id IF NOT EXISTS FOR (n:Incident) REQUIRE n.incident_id IS UNIQUE",
    "CREATE CONSTRAINT cause_id IF NOT EXISTS FOR (n:Cause) REQUIRE n.cause_id IS UNIQUE",
    "CREATE CONSTRAINT rec_id IF NOT EXISTS FOR (n:Recommendation) REQUIRE n.rec_id IS UNIQUE",
    "CREATE CONSTRAINT org_name IF NOT EXISTS FOR (n:Organization) REQUIRE n.name IS UNIQUE",
]


def front_text(drv) -> tuple[dict[str, str], dict[str, str]]:
    with drv.session() as s:
        rows = s.run("""
            MATCH (r:Report)-[:HAS_VERSION]->()-[:HAS_SECTION|HAS_SUBSECTION|HAS_CHUNK*1..]->(c:Chunk)
            WITH r, c ORDER BY c.order WITH r, collect(c.text)[..8] AS ts
            RETURN r.report_id AS b, r.title AS t, ts""").data()
    return ({r["b"]: re.sub(r"\s+", " ", " ".join(r["ts"])) for r in rows}, {r["b"]: r["t"] for r in rows})


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    drv = driver()
    try:
        with drv.session() as s:
            for q in SCHEMA:
                s.run(q)
        front, titles = front_text(drv)
        reports, incidents = meta.build(front, titles)
        extracted = {json.loads(l)["board_id"]: json.loads(l) for l in
                     EXTRACTED.read_text(encoding="utf-8").splitlines() if l}
        with drv.session() as s:
            s.run("""
                UNWIND $rows AS i
                MERGE (n:Incident {incident_id: i.incident_id})
                SET n.accident_date = i.accident_date, n.accident_type = i.accident_type, n.freight = i.freight,
                    n.line = i.line, n.places = i.places, n.title = i.title, n.has_final = i.has_final,
                    n.first_published = i.first_published
            """, rows=meta.to_rows(incidents))
            s.run("""
                UNWIND $rows AS r
                MATCH (rep:Report {report_id: r.board_id})
                SET rep.report_kind = r.report_kind, rep.published_date = r.published_date,
                    rep.published_basis = r.published_basis, rep.accident_date = r.accident_date,
                    rep.accident_date_source = r.accident_date_source
                WITH rep, r
                OPTIONAL MATCH (rep)-[old:ABOUT]->(:Incident)
                DELETE old
                WITH DISTINCT rep, r
                MATCH (i:Incident {incident_id: r.incident_id})
                MERGE (rep)-[:ABOUT]->(i)
            """, rows=meta.to_rows(reports))
            s.run("MATCH (i:Incident) WHERE NOT (i)<-[:ABOUT]-() DETACH DELETE i")
            n_rec = n_cause = n_link = 0
            for b, x in sorted(extracted.items()):
                causes = [{"cause_id": f"{b}:{c['id']}", "kind": c["kind"], "text": c["text"], "page": c["page"],
                           "chunk_id": c["chunk_id"]} for c in x["causes"]]
                recs = []
                for i, r in enumerate(x["recommendations"], 1):
                    to = []
                    for raw in r["recipients"]:
                        name, note = orgs.normalize(raw)
                        to.append({"name": name, "raw": raw, "note": note})
                    recs.append({"rec_id": f"{b}:R{i}", "local": r["id"], "number": r.get("number") or "",
                                 "text": r["text"], "parts": r.get("parts", [r["text"]]), "urgent": bool(r.get("urgent")), "page": r["page"],
                                 "chunk_id": r["chunk_id"], "to": to})
                local = {r["local"]: r["rec_id"] for r in recs}
                links = [{"rec_id": local[l["rec"]], "cause_id": f"{b}:{l['cause']}", "basis": l.get("basis", "")}
                         for l in x["links"]]
                s.execute_write(_write_report, b, causes, recs, links)
                n_rec, n_cause, n_link = n_rec + len(recs), n_cause + len(causes), n_link + len(links)
            s.run("MATCH (o:Organization) WHERE NOT (o)<-[:TO]-() DELETE o")
        print(f"사고 {len(incidents)} · 보고서 {len(reports)} · 원인 {n_cause} · 권고 {n_rec} · 권고→원인 {n_link}")
    finally:
        drv.close()


def _write_report(tx, board_id: str, causes: list, recs: list, links: list) -> None:
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        OPTIONAL MATCH (rep)-[:FOUND_CAUSE|ISSUED]->(n) DETACH DELETE n
    """, b=board_id)
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        UNWIND $causes AS c
        CREATE (n:Cause {cause_id: c.cause_id, kind: c.kind, text: c.text, page: c.page, extractor: $v})
        CREATE (rep)-[:FOUND_CAUSE]->(n)
        WITH n, c MATCH (ch:Chunk {chunk_id: c.chunk_id}) CREATE (n)-[:EVIDENCE]->(ch)
    """, b=board_id, causes=causes, v=PROMPT_VERSION)
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        UNWIND $recs AS r
        CREATE (n:Recommendation {rec_id: r.rec_id, number: r.number, text: r.text, parts: r.parts, urgent: r.urgent,
                                  page: r.page, extractor: $v})
        CREATE (rep)-[:ISSUED]->(n)
        WITH n, r
        CALL (n, r) { MATCH (ch:Chunk {chunk_id: r.chunk_id}) CREATE (n)-[:EVIDENCE]->(ch) }
        WITH n, r UNWIND r.to AS t
        MERGE (o:Organization {name: t.name})
        CREATE (n)-[:TO {raw_name: t.raw, note: t.note}]->(o)
    """, b=board_id, recs=recs, v=PROMPT_VERSION)
    tx.run("""
        UNWIND $links AS l
        MATCH (r:Recommendation {rec_id: l.rec_id}), (c:Cause {cause_id: l.cause_id})
        CREATE (r)-[:ADDRESSES {basis: l.basis}]->(c)
    """, links=links)


if __name__ == "__main__":
    main()
