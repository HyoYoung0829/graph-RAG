"""API 조회. 그래프(Neo4j)를 읽기만 한다. 목록은 규모가 작아(사고 142, 보고서 158, 권고 766) 한 번에 읽고 거른다."""
from __future__ import annotations

from ..graph_search.similar import similar_to_incident
from ..graph_search.temporal import rec_status
from . import schemas as S

INCIDENTS = """
MATCH (i:Incident)
OPTIONAL MATCH (i)<-[:ABOUT]-(r:Report)
WITH i, collect(DISTINCT r) AS reps
OPTIONAL MATCH (i)<-[:ABOUT]-(:Report)-[:ISSUED]->(x:Recommendation)
WITH i, reps, count(DISTINCT x) AS n_rec
WHERE $ids IS NULL OR i.incident_id IN $ids
RETURN i {.*} AS i, size(reps) AS n_rep, n_rec
"""

REPORTS = """
MATCH (r:Report)
WHERE $ids IS NULL OR r.report_id IN $ids
OPTIONAL MATCH (r)-[:ABOUT]->(i:Incident)
OPTIONAL MATCH (r)-[:HAS_VERSION]->(v:ReportVersion)
RETURN r {.*} AS r, i.incident_id AS incident_id, v.page_count AS page_count,
       COUNT { (v)-[:HAS_SECTION|HAS_SUBSECTION*1..]->(:Section)-[:HAS_CHUNK]->(:Chunk) } AS n_chunk
"""

CAUSES = """
MATCH (r:Report)-[:FOUND_CAUSE]->(c:Cause) WHERE r.report_id IN $reports
OPTIONAL MATCH (c)-[:OF_TYPE]->(t:CauseType)
OPTIONAL MATCH (c)-[:EVIDENCE]->(ch:Chunk)
RETURN r.report_id AS report_id, c {.*} AS c, collect(DISTINCT t.name) AS types, collect(DISTINCT ch.chunk_id) AS ev
ORDER BY c.cause_id
"""

RECS = """
MATCH (r:Report)-[:ISSUED]->(x:Recommendation) WHERE $reports IS NULL OR r.report_id IN $reports
WITH r, x WHERE $recs IS NULL OR x.rec_id IN $recs
OPTIONAL MATCH (r)-[:ABOUT]->(i:Incident)
OPTIONAL MATCH (x)-[t:TO]->(o:Organization)
WITH r, x, i, collect(DISTINCT {name: o.name, raw_name: t.raw_name}) AS recips
OPTIONAL MATCH (x)-[:ADDRESSES]->(c:Cause)
WITH r, x, i, recips, collect(DISTINCT c.cause_id) AS causes
OPTIONAL MATCH (x)-[:EVIDENCE]->(ch:Chunk)
RETURN r.report_id AS report_id, r.report_no AS report_no, r.published_date AS published_date,
       i.incident_id AS incident_id, i.title AS incident_title, i.accident_type AS accident_type,
       x {.*} AS x, recips, causes, collect(DISTINCT ch.chunk_id) AS ev
ORDER BY x.rec_id
"""

VEHICLES = """
MATCH (r:Report)-[:INVOLVED]->(v:Vehicle) WHERE r.report_id IN $reports
OPTIONAL MATCH (v)-[:OF_CLASS]->(k:VehicleClass)
RETURN r.report_id AS report_id, v {.*} AS v, k.name AS cls ORDER BY v.vehicle_id
"""

REPORT_CHUNKS = """
MATCH (:Report {report_id: $id})-[:HAS_VERSION]->(v)-[:HAS_SECTION|HAS_SUBSECTION*1..]->(s:Section)-[:HAS_CHUNK]->(c:Chunk)
RETURN DISTINCT c.chunk_id AS chunk_id, c.order AS ord, c.page_start AS ps, c.page_end AS pe, s.path AS path,
       c.kind AS kind, c.text AS text
ORDER BY ord
"""

CHUNKS_BY_ID = """
MATCH (c:Chunk) WHERE c.chunk_id IN $ids
OPTIONAL MATCH (s:Section)-[:HAS_CHUNK]->(c)
RETURN c.chunk_id AS chunk_id, c.order AS ord, c.page_start AS ps, c.page_end AS pe, s.path AS path,
       c.kind AS kind, c.text AS text
"""


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _bool(v) -> bool:
    return v is True or str(v).lower() == "true"


def incident_rows(drv, ids: list[str] | None = None) -> list[S.IncidentRow]:
    with drv.session() as s:
        rows = s.run(INCIDENTS, ids=ids).data()
    out = []
    for r in rows:
        i = r["i"]
        out.append(S.IncidentRow(
            incident_id=i["incident_id"], title=i.get("title") or "", accident_date=i.get("accident_date"),
            accident_type=i.get("accident_type"), freight=i.get("freight"), line=i.get("line"),
            places=list(i.get("places") or []), operator=i.get("operator"), has_final=_bool(i.get("has_final")),
            first_published=i.get("first_published"), report_count=r["n_rep"], recommendation_count=r["n_rec"]))
    return out


def report_rows(drv, ids: list[str] | None = None) -> list[S.ReportRow]:
    with drv.session() as s:
        rows = s.run(REPORTS, ids=ids).data()
    return [S.ReportRow(report_id=r["r"]["report_id"], report_no=r["r"].get("report_no"), title=r["r"].get("title") or "",
                        report_kind=r["r"].get("report_kind"), published_date=r["r"].get("published_date"),
                        published_basis=r["r"].get("published_basis"), accident_date=r["r"].get("accident_date"),
                        incident_id=r["incident_id"], page_count=_int(r["page_count"]), chunk_count=r["n_chunk"])
            for r in rows]


def causes(drv, reports: list[str]) -> list[S.Cause]:
    with drv.session() as s:
        rows = s.run(CAUSES, reports=reports).data()
    return [S.Cause(cause_id=r["c"]["cause_id"], report_id=r["report_id"], kind=r["c"].get("kind"), text=r["c"].get("text") or "",
                    page=_int(r["c"].get("page")), types=r["types"], equipment=list(r["c"].get("equipment") or []),
                    evidence_chunk_ids=r["ev"]) for r in rows]


def _rec(r: dict) -> S.Recommendation:
    x = r["x"]
    return S.Recommendation(rec_id=x["rec_id"], report_id=r["report_id"], number=x.get("number"), text=x.get("text") or "",
                            page=_int(x.get("page")), urgent=_bool(x.get("urgent")),
                            recipients=[S.Recipient(**p) for p in r["recips"] if p.get("name")],
                            addresses_cause_ids=r["causes"], evidence_chunk_ids=r["ev"])


def rec_raw(drv, reports: list[str] | None = None, recs: list[str] | None = None) -> list[dict]:
    with drv.session() as s:
        return s.run(RECS, reports=reports, recs=recs).data()


def recommendations(drv, reports: list[str]) -> list[S.Recommendation]:
    return [_rec(r) for r in rec_raw(drv, reports=reports)]


def statuses(drv, rec_ids: list[str], as_of: str | None) -> dict[str, S.RecommendationStatus]:
    if not rec_ids:
        return {}
    res = rec_status(drv, recs=rec_ids, as_of=as_of)
    notes = res.notes
    return {c.key: S.RecommendationStatus(as_of=as_of, status=c.data["status"],
                                          timeline=[S.TimelineDoc(**t) for t in c.data["timeline"]], notes=notes)
            for c in res.candidates}


def recommendation_rows(drv, as_of: str | None = None, rec_ids: list[str] | None = None,
                        with_status: bool = False) -> list[S.RecommendationRow]:
    rows = rec_raw(drv, recs=rec_ids)
    st = statuses(drv, [r["x"]["rec_id"] for r in rows], as_of) if with_status else {}
    out = []
    for r in rows:
        rec = _rec(r)
        out.append(S.RecommendationRow(
            rec_id=rec.rec_id, number=rec.number, text=rec.text, urgent=rec.urgent, recipients=rec.recipients,
            report_id=rec.report_id, report_no=r["report_no"], published_date=r["published_date"],
            incident_id=r["incident_id"], incident_title=r["incident_title"], accident_type=r["accident_type"],
            status=st.get(rec.rec_id)))
    return out


def vehicles(drv, reports: list[str]) -> list[S.Vehicle]:
    with drv.session() as s:
        rows = s.run(VEHICLES, reports=reports).data()
    return [S.Vehicle(vehicle_id=r["v"]["vehicle_id"], report_id=r["report_id"], role=r["v"].get("role") or None,
                      train_type=r["v"].get("train_type") or None, train_no=r["v"].get("train_no") or None,
                      formation=r["v"].get("formation") or None, model=r["v"].get("model") or None, vehicle_class=r["cls"])
            for r in rows]


def _chunk(r: dict) -> S.Chunk:
    return S.Chunk(chunk_id=r["chunk_id"], order=_int(r["ord"]) or 0, page_start=_int(r["ps"]), page_end=_int(r["pe"]),
                   section_path=r["path"], kind=r["kind"], text=r["text"] or "")


def report_chunks(drv, report_id: str) -> list[S.Chunk]:
    with drv.session() as s:
        return [_chunk(r) for r in s.run(REPORT_CHUNKS, id=report_id).data()]


def chunks_by_id(drv, ids: list[str]) -> list[S.Chunk]:
    with drv.session() as s:
        got = {r["chunk_id"]: _chunk(r) for r in s.run(CHUNKS_BY_ID, ids=ids).data()}
    return [got[i] for i in ids if i in got]


def incident_detail(drv, incident_id: str) -> S.IncidentDetail | None:
    rows = incident_rows(drv, [incident_id])
    if not rows:
        return None
    with drv.session() as s:
        reps = [r["id"] for r in s.run("MATCH (r:Report)-[:ABOUT]->(:Incident {incident_id: $id}) RETURN r.report_id AS id",
                                       id=incident_id)]
    sims = []
    try:
        for r in similar_to_incident(drv, incident_id, k=5):
            sims.append(S.SimilarIncident(incident_id=r["incident"], title=r.get("title") or "", accident_date=r.get("date"),
                                          score=round(float(r["score"]), 3), shared=list(r.get("shared") or [])))
    except KeyError:
        pass
    reports = sorted(report_rows(drv, reps), key=lambda x: x.published_date or "")
    return S.IncidentDetail(incident=rows[0], reports=reports, causes=causes(drv, reps),
                            recommendations=recommendations(drv, reps), vehicles=vehicles(drv, reps), similar=sims)


def report_detail(drv, report_id: str) -> S.ReportDetail | None:
    rows = report_rows(drv, [report_id])
    if not rows:
        return None
    rep = rows[0]
    inc = incident_rows(drv, [rep.incident_id])[0] if rep.incident_id else None
    return S.ReportDetail(report=rep, incident=inc, chunks=report_chunks(drv, report_id),
                          causes=causes(drv, [report_id]), recommendations=recommendations(drv, [report_id]),
                          vehicles=vehicles(drv, [report_id]))


def report_pdf_source(drv, report_id: str) -> tuple[bool, str | None, int | None]:
    """(보고서 있음, Storage 경로, 쪽 수). 버전이 여럿이면 가장 최근에 수집한 것."""
    with drv.session() as s:
        r = s.run("""MATCH (r:Report {report_id: $id})
                     OPTIONAL MATCH (r)-[:HAS_VERSION]->(v:ReportVersion)
                     WITH r, v ORDER BY v.collected_at DESC LIMIT 1
                     RETURN v.storage_path AS path, v.page_count AS pages""", id=report_id).single()
    return (False, None, None) if r is None else (True, r["path"] or None, r["pages"])


def visible_on(published_date: str | None, as_of: str | None) -> bool:
    """기준일이 있으면 그날까지 공개된 것만(같은 날 포함). 공개일이 없는 자료는 기준일이 있을 때 보이지 않는다."""
    return as_of is None or (bool(published_date) and published_date <= as_of)


def recommendation_detail(drv, rec_id: str, as_of: str | None) -> S.RecommendationDetail | None:
    """기준일에 아직 공개되지 않은 권고는 없는 것으로 본다(None → 404)."""
    rows = recommendation_rows(drv, as_of, [rec_id], with_status=True)
    if not rows or not visible_on(rows[0].published_date, as_of):
        return None
    raw = rec_raw(drv, recs=[rec_id])[0]
    cs = [c for c in causes(drv, [rows[0].report_id]) if c.cause_id in raw["causes"]]
    return S.RecommendationDetail(recommendation=rows[0], causes=cs, evidence_chunks=chunks_by_id(drv, raw["ev"]))


def organization_counts(drv) -> list[S.OrganizationCount]:
    with drv.session() as s:
        rows = s.run("""MATCH (o:Organization)<-[:TO]-(x:Recommendation)<-[:ISSUED]-(:Report)-[:ABOUT]->(i:Incident)
                        RETURN o.name AS name, count(DISTINCT x) AS n_rec, count(DISTINCT i) AS n_inc
                        ORDER BY n_rec DESC, name""").data()
    return [S.OrganizationCount(name=r["name"], recommendation_count=r["n_rec"], incident_count=r["n_inc"]) for r in rows]


def stats(drv) -> S.Stats:
    with drv.session() as s:
        r = s.run("""RETURN COUNT { (:Incident) } AS i, COUNT { (:Report) } AS r, COUNT { (:Cause) } AS c,
                            COUNT { (:Recommendation) } AS x, COUNT { (:Organization) } AS o, COUNT { (:InternalDoc) } AS d,
                            COUNT { (c:Chunk) WHERE c.source IS NULL } AS ch""").single()
        latest = s.run("MATCH (r:Report) RETURN max(r.published_date) AS m").single()["m"]
    return S.Stats(incidents=r["i"], reports=r["r"], causes=r["c"], recommendations=r["x"], organizations=r["o"],
                   internal_docs=r["d"], report_chunks=r["ch"], latest_published=latest)


def facets(drv) -> S.Facets:
    with drv.session() as s:
        def col(q):
            return sorted({str(v) for v in (x["v"] for x in s.run(q)) if v})
        return S.Facets(
            accident_types=col("MATCH (i:Incident) RETURN i.accident_type AS v"),
            lines=col("MATCH (i:Incident) RETURN i.line AS v"),
            operators=col("MATCH (i:Incident) RETURN i.operator AS v"),
            organizations=col("MATCH (o:Organization) RETURN o.name AS v"),
            places=col("MATCH (:Incident)-[:AT]->(p:Place) RETURN p.name AS v"),
            incident_years=col("MATCH (i:Incident) RETURN substring(i.accident_date, 0, 4) AS v"),
            report_years=col("MATCH (r:Report) RETURN substring(r.published_date, 0, 4) AS v"),
            report_kinds=col("MATCH (r:Report) RETURN r.report_kind AS v"),
            cause_types=col("MATCH (t:CauseType) RETURN t.name AS v"),
            rec_statuses=list(S.RecStatus.__args__))
