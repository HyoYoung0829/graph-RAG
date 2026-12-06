"""10. 적재: 문서 계층을 Neo4j에 MERGE로 넣는다. 트랜잭션 단위는 문서 1건이다.

같은 sha256 · 같은 단계 버전으로 다시 실행하면 그래프가 바뀌지 않는다(멱등). 이 문서 버전의 절·청크 중
이번 실행에 없는 것(예: 청커 버전이 바뀌어 ID가 달라진 이전 청크)은 지운다.
"""
from __future__ import annotations

from neo4j import Driver, GraphDatabase, ManagedTransaction

from ..config import env
from .chunk import EMBED_FORMAT, Chunk
from .structure import Structured

VECTOR_INDEX = "chunk_embedding"
DIM = 2048

SCHEMA = [
    "CREATE CONSTRAINT report_id IF NOT EXISTS FOR (n:Report) REQUIRE n.report_id IS UNIQUE",
    "CREATE CONSTRAINT report_version_sha IF NOT EXISTS FOR (n:ReportVersion) REQUIRE n.sha256 IS UNIQUE",
    "CREATE CONSTRAINT section_id IF NOT EXISTS FOR (n:Section) REQUIRE n.section_id IS UNIQUE",
    "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (n:Chunk) REQUIRE n.chunk_id IS UNIQUE",
    f"""CREATE VECTOR INDEX {VECTOR_INDEX} IF NOT EXISTS FOR (c:Chunk) ON c.embedding
        OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine'}}}}""",
]


def driver() -> Driver:
    return GraphDatabase.driver(env("NEO4J_URI", "bolt://127.0.0.1:7687"),
                                auth=(env("NEO4J_USER", "neo4j"), env("NEO4J_PASSWORD")))


def ensure_schema(drv: Driver) -> None:
    with drv.session() as s:
        for q in SCHEMA:
            s.run(q)


def _write(tx: ManagedTransaction, report: dict, version: dict, sections: list[dict], chunks: list[dict]) -> None:
    tx.run("""
        MERGE (r:Report {report_id: $r.report_id})
        SET r.title = $r.title, r.report_no_raw = $r.report_no_raw, r.report_no = $r.report_no
        MERGE (v:ReportVersion {sha256: $v.sha256})
        SET v += $v
        MERGE (r)-[:HAS_VERSION]->(v)
    """, r=report, v=version)
    # 이전 실행에서 남은 절·청크 정리
    tx.run("""
        MATCH (v:ReportVersion {sha256: $sha})-[:HAS_SECTION|HAS_SUBSECTION|HAS_CHUNK*1..]->(n)
        WHERE (n:Section AND NOT n.section_id IN $sids) OR (n:Chunk AND NOT n.chunk_id IN $cids)
        DETACH DELETE n
    """, sha=version["sha256"], sids=[s["section_id"] for s in sections], cids=[c["chunk_id"] for c in chunks])
    tx.run("""
        UNWIND $sections AS s
        MERGE (n:Section {section_id: s.section_id})
        SET n.number = s.number, n.heading = s.heading, n.level = s.level, n.path = s.path,
            n.kind = s.kind, n.order = s.order, n.page = s.page
        WITH n, s
        CALL (n, s) {
          WITH n, s WHERE s.parent IS NULL
          MATCH (v:ReportVersion {sha256: $sha}) MERGE (v)-[:HAS_SECTION]->(n)
        }
        CALL (n, s) {
          WITH n, s WHERE s.parent IS NOT NULL
          MATCH (p:Section {section_id: s.parent}) MERGE (p)-[:HAS_SUBSECTION]->(n)
        }
    """, sections=sections, sha=version["sha256"])
    tx.run("""
        UNWIND $chunks AS c
        MERGE (n:Chunk {chunk_id: c.chunk_id})
        SET n.text = c.text, n.kind = c.kind, n.order = c.order, n.page_start = c.page_start,
            n.page_end = c.page_end, n.printed_pages = c.printed_pages, n.header_text = c.header_text,
            n.from_ocr = c.from_ocr, n.chunker_version = c.chunker_version,
            n.embedding_model = c.embedding_model, n.embed_format_version = c.embed_format_version
        WITH n, c
        CALL db.create.setNodeVectorProperty(n, 'embedding', c.embedding)
        WITH n, c
        MATCH (s:Section {section_id: c.section_id})
        MERGE (s)-[:HAS_CHUNK]->(n)
    """, chunks=chunks)
    tx.run("""
        UNWIND range(0, size($ids) - 2) AS i
        MATCH (a:Chunk {chunk_id: $ids[i]}), (b:Chunk {chunk_id: $ids[i + 1]})
        MERGE (a)-[:NEXT]->(b)
    """, ids=[c["chunk_id"] for c in sorted(chunks, key=lambda c: c["order"])])


def load(drv: Driver, *, board_id: str, sha256: str, storage_path: str, collected_at: str, page_count: int,
         parser_backend: str, ocr_pages: list[int], st: Structured, chunks: list[Chunk],
         vectors: dict[str, list[float]], embedding_model: str) -> dict:
    keep = {s.section_id for s in st.sections if not s.toc}
    sections = [{k: v for k, v in s.__dict__.items() if k != "toc"} for s in st.sections if s.section_id in keep]
    rows = [{**c.to_dict(), "embedding": vectors[c.chunk_id], "embedding_model": embedding_model,
             "embed_format_version": EMBED_FORMAT} for c in chunks]
    report = {"report_id": board_id, "title": st.title, "report_no_raw": st.report_no_raw, "report_no": st.report_no}
    version = {"sha256": sha256, "storage_path": storage_path, "collected_at": collected_at,
               "page_count": page_count, "parse_status": "ok", "parser_backend": parser_backend,
               "ocr_pages": ocr_pages}
    ensure_schema(drv)
    with drv.session() as s:
        s.execute_write(_write, report, version, sections, rows)
        counts = s.run("""
            MATCH (v:ReportVersion {sha256: $sha})
            OPTIONAL MATCH (v)-[:HAS_SECTION|HAS_SUBSECTION*1..]->(sec:Section)
            WITH v, count(DISTINCT sec) AS sections
            OPTIONAL MATCH (v)-[:HAS_SECTION|HAS_SUBSECTION|HAS_CHUNK*1..]->(c:Chunk)
            RETURN sections, count(DISTINCT c) AS chunks
        """, sha=sha256).single()
    return dict(counts)
