"""그래프 적재: 사고·원인·권고·기관을 Neo4j에 넣는다. 기존 문서 계층(Report→ReportVersion→Section→Chunk)에 붙인다.

스키마 (3.2 그래프 스키마)
    (:Report)-[:ABOUT]->(:Incident)
    (:Report)-[:FOUND_CAUSE]->(:Cause)-[:EVIDENCE]->(:Chunk)
    (:Report)-[:ISSUED]->(:Recommendation)-[:EVIDENCE]->(:Chunk)
    (:Recommendation)-[:TO {raw_name, note}]->(:Organization)
    (:Recommendation)-[:ADDRESSES {basis}]->(:Cause)
    (:Incident)-[:AT]->(:Place)                     5단계 보강: 장소·노선(규칙, places.py)
    (:Incident)-[:ON_LINE]->(:Line)-[:OPERATED_BY]->(:Organization)
    (:Report)-[:INVOLVED]->(:Vehicle)-[:EVIDENCE]->(:Chunk)   차량(Luna, facts.py)
    (:Vehicle)-[:OF_CLASS]->(:VehicleClass)         차량 계열(규칙)
    (:Cause)-[:OF_TYPE {rank}]->(:CauseType)        원인 유형(Luna, 정해진 목록)
원인·권고의 short_name은 화면 표시용 한 줄 요약(summary.py, Luna)이다. 검색·답변에는 쓰지 않는다.
Report에는 공개일·발생일·보고서 종류를, Incident에는 발생일·종류·화물 여부·노선·장소를 둔다.

같은 입력으로 다시 돌리면 그래프가 바뀌지 않는다. 보고서마다 이전 원인을 지우고 다시 만들고, 권고는 rec_id로 남겨
사내 문서→권고 연결(ADDRESSES_REC)을 지키며 보고서 쪽 관계만 다시 만든다(2026-12-08, `_write_report`).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.load
    cd backend && uv run --env-file ../.env python -m app.graph.load --reports 249653 227156   # 보고서 몇 건만 다시 씀
"""
from __future__ import annotations

import json
import re
import sys

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from . import meta, orgs, places, rec_fixes, summary
from .extract import EXTRACTED, PROMPT_VERSION
from .facts import FACTS, PROMPT_VERSION as FACTS_VERSION

SCHEMA = [
    "CREATE CONSTRAINT incident_id IF NOT EXISTS FOR (n:Incident) REQUIRE n.incident_id IS UNIQUE",
    "CREATE CONSTRAINT cause_id IF NOT EXISTS FOR (n:Cause) REQUIRE n.cause_id IS UNIQUE",
    "CREATE CONSTRAINT rec_id IF NOT EXISTS FOR (n:Recommendation) REQUIRE n.rec_id IS UNIQUE",
    "CREATE CONSTRAINT org_name IF NOT EXISTS FOR (n:Organization) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT place_name IF NOT EXISTS FOR (n:Place) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT line_id IF NOT EXISTS FOR (n:Line) REQUIRE n.line_id IS UNIQUE",
    "CREATE CONSTRAINT vehicle_id IF NOT EXISTS FOR (n:Vehicle) REQUIRE n.vehicle_id IS UNIQUE",
    "CREATE CONSTRAINT vehicle_class IF NOT EXISTS FOR (n:VehicleClass) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT cause_type IF NOT EXISTS FOR (n:CauseType) REQUIRE n.name IS UNIQUE",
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
        facts = {json.loads(l)["board_id"]: json.loads(l) for l in
                 FACTS.read_text(encoding="utf-8").splitlines() if l} if FACTS.exists() else {}
        at, place_rows, line_rows = places.build(
            [{"incident_id": i.incident_id, "title": i.title, "line": i.line or ""} for i in incidents])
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
            s.run("""
                UNWIND $lines AS l
                MERGE (n:Line {line_id: l.line_id}) SET n.name = l.name
                MERGE (o:Organization {name: l.operator})
                MERGE (n)-[:OPERATED_BY]->(o)
            """, lines=line_rows)
            s.run("""
                UNWIND $places AS p
                MERGE (n:Place {name: p.place}) SET n.kind = p.kind
            """, places=place_rows)
            s.run("""
                UNWIND $rows AS r
                MATCH (i:Incident {incident_id: r.incident_id})
                OPTIONAL MATCH (i)-[old:AT|ON_LINE]->()
                DELETE old
                WITH DISTINCT i, r
                SET i.operator = r.operator
                FOREACH (p IN r.places | MERGE (pl:Place {name: p}) MERGE (i)-[:AT]->(pl))
                WITH i, r WHERE r.line_id IS NOT NULL
                MATCH (l:Line {line_id: r.line_id})
                MERGE (i)-[:ON_LINE]->(l)
            """, rows=at)
            n_rec = n_cause = n_link = n_cut = 0
            for b, x in sorted(extracted.items()):
                causes, recs, links = report_rows(b, x)
                n_cut += s.execute_write(_write_report, b, causes, recs, links)
                f = facts.get(b, {})
                vehicles = [{"vehicle_id": f"{b}:{v['id']}", **{k: v.get(k) for k in (
                    "role", "train_no", "train_type", "model", "formation", "vehicle_class", "page", "chunk_id")}}
                    for v in f.get("vehicles", [])]
                types = [{"cause_id": f"{b}:{c['cause']}", "types": c["types"], "equipment": c["equipment"]}
                         for c in f.get("cause_types", [])]
                s.execute_write(_write_facts, b, vehicles, types)
                n_rec, n_cause, n_link = n_rec + len(recs), n_cause + len(causes), n_link + len(links)
            # 사내 문서(BY)·조직 단위(PART_OF)만 가리키는 기관도 남긴다(예전에는 지워져 합성 자료 연결이 끊길 수 있었다)
            s.run("MATCH (o:Organization) WHERE NOT (o)<-[:TO|OPERATED_BY|BY|PART_OF]-() DETACH DELETE o")
            s.run("MATCH (n) WHERE (n:VehicleClass OR n:CauseType OR n:Place OR n:Line) AND NOT (n)<--() DETACH DELETE n")
            n_short = summary.apply(s)  # 원인·권고를 다시 만들었으니 화면용 요약(summary.py 출력)을 다시 붙인다
        print(f"화면용 요약 {n_short}개")
        print(f"사고 {len(incidents)} · 보고서 {len(reports)} · 원인 {n_cause} · 권고 {n_rec} · 권고→원인 {n_link}")
        if n_cut:
            print(f"본문이 바뀐 권고의 사내 문서 연결 {n_cut}개를 끊음: followup.load --links-only로 다시 이을 것")
    finally:
        drv.close()


def rewrite(ids: list[str]) -> None:
    """보고서 몇 건의 원인·권고·차량·원인 유형만 다시 쓴다(사고·장소 등 나머지는 그대로). 권고 보정 등 추출 뒤 규칙만
    바뀌었을 때 전체를 다시 적재하지 않으려고 쓴다. 사내 문서→권고 연결은 _write_report가 지킨다."""
    extracted = {json.loads(l)["board_id"]: json.loads(l) for l in EXTRACTED.read_text(encoding="utf-8").splitlines() if l}
    facts = {json.loads(l)["board_id"]: json.loads(l) for l in
             FACTS.read_text(encoding="utf-8").splitlines() if l} if FACTS.exists() else {}
    drv = driver()
    try:
        with drv.session() as s:
            for b in ids:
                causes, recs, links = report_rows(b, extracted[b])
                cut = s.execute_write(_write_report, b, causes, recs, links)
                f = facts.get(b, {})
                vehicles = [{"vehicle_id": f"{b}:{v['id']}", **{k: v.get(k) for k in (
                    "role", "train_no", "train_type", "model", "formation", "vehicle_class", "page", "chunk_id")}}
                    for v in f.get("vehicles", [])]
                types = [{"cause_id": f"{b}:{c['cause']}", "types": c["types"], "equipment": c["equipment"]}
                         for c in f.get("cause_types", [])]
                s.execute_write(_write_facts, b, vehicles, types)
                print(f"{b}: 원인 {len(causes)} · 권고 {len(recs)} · 권고→원인 {len(links)} · 끊은 사내 문서 연결 {cut}")
            s.run("MATCH (o:Organization) WHERE NOT (o)<-[:TO|OPERATED_BY|BY|PART_OF]-() DETACH DELETE o")
            s.run("MATCH (n) WHERE (n:VehicleClass OR n:CauseType) AND NOT (n)<--() DETACH DELETE n")
            print(f"화면용 요약 {summary.apply(s)}개")
    finally:
        drv.close()


def report_rows(b: str, x: dict) -> tuple[list, list, list]:
    """추출 결과 한 줄 → 적재할 원인·권고·권고→원인 행."""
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
    splits = rec_fixes.split_ids(recs)
    recs = rec_fixes.apply(recs)   # 번호 빠진 권고에 추정 번호, 세부 항목은 상위 권고에 붙임, 묶인 권고는 나눔
    kept = {r["rec_id"] for r in recs}
    links = [{"rec_id": rid, "cause_id": f"{b}:{l['cause']}", "basis": l.get("basis", "")}
             for l in x["links"]
             for rid in splits.get(local[l["rec"]], [rec_fixes.SUB_ITEMS.get(local[l["rec"]], local[l["rec"]])])]
    links = [l for l in {(l["rec_id"], l["cause_id"]): l for l in links if l["rec_id"] in kept}.values()]
    return causes, recs, links


def _write_report(tx, board_id: str, causes: list, recs: list, links: list) -> int:
    """보고서 하나의 원인·권고를 다시 쓴다. 돌려주는 값: 본문이 바뀌어 끊은 사내 문서 연결 수.

    2026-12-08: 예전에는 권고 노드를 지우고 새로 만들어, 같은 보고서를 다시 넣으면 사내 문서→권고 연결
    (ADDRESSES_REC, 이행 기록)이 모두 사라졌다(재입력 멱등성 깨짐). 권고는 rec_id로 MERGE해 노드를 남기고,
    보고서 쪽에서 오는 관계(EVIDENCE·TO·ADDRESSES)만 다시 만든다. 이번 입력에 없는 권고와, 본문이 바뀐 권고로 오는
    사내 문서 연결은 지운다(번호가 다른 권고를 가리키게 되므로 followup.load --links-only로 다시 잇는다).
    """
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        OPTIONAL MATCH (rep)-[:FOUND_CAUSE]->(n) DETACH DELETE n
    """, b=board_id)
    tx.run("""
        MATCH (rep:Report {report_id: $b})-[:ISSUED]->(x:Recommendation)
        WHERE NOT x.rec_id IN $ids
        DETACH DELETE x
    """, b=board_id, ids=[r["rec_id"] for r in recs])
    tx.run("""
        MATCH (rep:Report {report_id: $b})-[:ISSUED]->(x:Recommendation)-[e:EVIDENCE|TO|ADDRESSES]->()
        DELETE e
    """, b=board_id)
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        UNWIND $causes AS c
        CREATE (n:Cause {cause_id: c.cause_id, kind: c.kind, text: c.text, page: c.page, extractor: $v})
        CREATE (rep)-[:FOUND_CAUSE]->(n)
        WITH n, c MATCH (ch:Chunk {chunk_id: c.chunk_id}) CREATE (n)-[:EVIDENCE]->(ch)
    """, b=board_id, causes=causes, v=PROMPT_VERSION)
    cut = tx.run("""
        UNWIND $recs AS r
        MATCH (n:Recommendation {rec_id: r.rec_id})<-[e:ADDRESSES_REC]-()
        WHERE n.text <> r.text
        DELETE e
        RETURN count(e) AS n
    """, recs=recs).single()["n"]
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        UNWIND $recs AS r
        MERGE (n:Recommendation {rec_id: r.rec_id})
        SET n.number = r.number, n.number_note = r.number_note, n.issued = r.issued, n.report_note = r.report_note, n.report_note_chunk = r.report_note_chunk, n.text = r.text, n.parts = r.parts, n.urgent = r.urgent, n.page = r.page, n.extractor = $v
        MERGE (rep)-[:ISSUED]->(n)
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
    return cut


def _write_facts(tx, board_id: str, vehicles: list, types: list) -> None:
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        OPTIONAL MATCH (rep)-[:INVOLVED]->(v:Vehicle) DETACH DELETE v
    """, b=board_id)
    tx.run("""
        MATCH (rep:Report {report_id: $b})
        UNWIND $vs AS v
        CREATE (n:Vehicle {vehicle_id: v.vehicle_id, role: v.role, train_no: v.train_no, train_type: v.train_type,
                           model: v.model, formation: v.formation, page: v.page, extractor: $fv})
        CREATE (rep)-[:INVOLVED]->(n)
        WITH n, v
        CALL (n, v) { MATCH (ch:Chunk {chunk_id: v.chunk_id}) CREATE (n)-[:EVIDENCE]->(ch) }
        WITH n, v WHERE v.vehicle_class IS NOT NULL
        MERGE (k:VehicleClass {name: v.vehicle_class})
        CREATE (n)-[:OF_CLASS]->(k)
    """, b=board_id, vs=vehicles, fv=FACTS_VERSION)
    tx.run("""
        UNWIND $ts AS t
        MATCH (c:Cause {cause_id: t.cause_id})
        SET c.equipment = t.equipment, c.types = t.types
        WITH c, t
        UNWIND range(0, size(t.types) - 1) AS i
        MERGE (k:CauseType {name: t.types[i]})
        CREATE (c)-[:OF_TYPE {rank: i + 1}]->(k)
    """, ts=types)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--reports":   # python -m app.graph.load --reports 249653 227156 …
        sys.stdout.reconfigure(encoding="utf-8")
        rewrite(sys.argv[2:])
    else:
        main()
