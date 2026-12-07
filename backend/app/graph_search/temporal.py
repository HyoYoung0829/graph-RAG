"""가지 3: 시점 추적. 날짜가 다른 사내 문서를 이어 "그날 기준으로 어디까지 왔나", "그날 누가 맡았나"를 답한다.

두 가지 질문 모양을 다룬다. 둘 다 기준일(as_of) 뒤 문서는 보지 않는다(미래 정보 차단).

1. 권고 이행 상태 (rec_status): 권고 → 그 권고를 다룬 사내 문서(ADDRESSES_REC) → 그 문서를 이어받은 뒤 문서들(FOLLOWS를
   거꾸로 따라감)을 날짜순으로 늘어놓고, 마지막 문서로 상태를 정한다.
   - 기록 없음: 권고를 다룬 사내 문서가 없다. 이행 여부를 알 수 없다.
   - 계획만 있음: 계획서·규정 공문만 있고 작업·점검 기록이 없다.
   - 작업 기록, 점검 전: 작업 일지는 있지만 그 뒤 점검표가 없다.
   - 미흡 판정: 마지막 점검표가 미흡이고 그 뒤 작업 기록이 없다.
   - 재조치 중: 미흡 판정 뒤 작업 기록은 있지만 재점검이 없다.
   - 점검 적합(점검 범위만 확인): 마지막 점검표가 적합이다. 점검표는 "점검 대상"에 적은 범위(예: 화차 12량,
     시범 구간)만 확인하므로 권고 전체가 끝났다는 뜻이 아니다. 범위는 timeline의 scope로 함께 낸다.
     (2026-12-06까지 이름은 "점검 적합"이었다. 답 쓰기가 이를 "이행 완료"로 읽은 일(s3-4)이 있어 바꿨다.)
2. 담당자 (responsible): 장소 → 그 장소를 관할하는 단위(COVERS) → 기준일까지 가장 늦게 배치된 책임자·담당자(ASSIGNED).
   업무분장표·비상연락망·인사발령 가운데 기준일 이전의 가장 늦은 기록이 그날의 담당이다.

결과는 공통 형식(result.py)의 BranchResult다.
"""
from __future__ import annotations

from .result import BranchResult, Candidate

SOURCES = ("synthetic-v0", "synthetic-v1")

REC_DOCS = """
MATCH (rep:Report)-[:ISSUED]->(x:Recommendation)
WHERE (($recs IS NOT NULL AND x.rec_id IN $recs) OR ($reports IS NOT NULL AND rep.report_id IN $reports))
  AND ($as_of IS NULL OR rep.published_date <= $as_of)
OPTIONAL MATCH (x)<-[:ADDRESSES_REC]-(d0:InternalDoc)
WHERE d0.source IN $sources AND ($as_of IS NULL OR d0.date <= $as_of)
OPTIONAL MATCH path=(d0)<-[:FOLLOWS*0..6]-(d:InternalDoc)
WHERE all(n IN nodes(path) WHERE n.source IN $sources AND ($as_of IS NULL OR (n.date IS NOT NULL AND n.date <= $as_of)))
WITH rep, x, d0, collect(DISTINCT d) AS ds
WITH rep, x, collect({root: d0.doc_id,
                      root_recs: [(d0)-[:ADDRESSES_REC]->(rr:Recommendation) | rr.rec_id],
                      docs: [d IN ds | {doc_id: d.doc_id, doc_no: d.doc_no, date: d.date, kind: d.kind,
                                         verdict: d.verdict, scope: d.scope, title: d.title,
                                         direct_recs: [(d)-[:ADDRESSES_REC]->(dr:Recommendation) | dr.rec_id],
                                         chunks: [(d)-[:HAS_CHUNK]->(c) | {id: c.chunk_id, order: c.order, text: c.text}]}]}) AS paths
RETURN rep.report_id AS report, rep.report_no AS report_no, rep.title AS report_title, x.rec_id AS rec, x.number AS number, x.text AS text,
       paths
ORDER BY rec
"""


INSPECTED = "점검 적합(점검 범위만 확인)"
UNCERTAIN = "후속 문서 범위 확인 필요"
SCOPE_NOTE = "점검 적합은 점검표의 점검 대상 범위만 이행이 확인됐다는 뜻이다. 권고 전체의 이행 완료로 읽지 않는다"


def status(timeline: list[dict]) -> str:
    """날짜순 문서 목록 → 상태. 순수 함수라 그래프 없이 시험한다."""
    if not timeline:
        return "기록 없음"
    insp = [d for d in timeline if d["kind"] == "inspection"]
    if not insp:
        return "작업 기록, 점검 전" if any(d["kind"] == "maintenance" for d in timeline) else "계획만 있음"
    last = insp[-1]
    if last["verdict"] == "적합":
        return INSPECTED
    after = [d for d in timeline if d["date"] > last["date"] and d["kind"] == "maintenance"]
    return "재조치 중" if after else "미흡 판정"


def _evidence(d: dict) -> list[str]:
    """문서의 근거 청크: 앞 두 조각(제목·번호·날짜)과 판정이 적힌 조각."""
    cs = sorted(d["chunks"], key=lambda c: c["order"])
    keep = cs[:2] + [c for c in cs[2:] if "판정" in c["text"]]
    return [c["id"] for c in keep]


def scoped_docs(paths: list[dict], rec_id: str) -> tuple[list[dict], list[dict]]:
    """여러 권고를 다룬 계획의 후속 문서는 권고별 직접 연결이 없으면 적용 범위를 보류한다."""
    confirmed, uncertain = {}, {}
    for path in paths:
        for doc in path["docs"]:
            direct = doc.get("direct_recs") or []
            if doc["doc_id"] == path["root"] or rec_id in direct or (not direct and len(set(path["root_recs"])) == 1):
                confirmed[doc["doc_id"]] = doc
            elif not direct:
                uncertain[doc["doc_id"]] = doc
    return list(confirmed.values()), [d for key, d in uncertain.items() if key not in confirmed]


def rec_status(drv, recs: list[str] | None = None, reports: list[str] | None = None, as_of: str | None = None,
               sources: tuple[str, ...] = SOURCES) -> BranchResult:
    if recs is None and reports is None:
        raise ValueError("recs나 reports 중 하나는 있어야 한다")
    with drv.session() as s:
        rows = s.run(REC_DOCS, recs=recs, reports=reports, as_of=as_of, sources=list(sources)).data()
    out = []
    for i, r in enumerate(rows):
        docs, uncertain = scoped_docs(r["paths"], r["rec"])
        tl = sorted(docs, key=lambda d: (d["date"], d["doc_no"] or ""))
        confirmed_status = status(tl)
        st = UNCERTAIN if uncertain else confirmed_status
        ev = [c for d in tl + uncertain for c in _evidence(d)]
        out.append(Candidate(
            "temporal", "Recommendation", r["rec"], i + 1, start=r["report"],
            path=[{"label": "Report", "key": r["report"], "show": r["report_no"], "via": None},
                  {"label": "Recommendation", "key": r["rec"], "show": r["number"], "via": ">ISSUED"}]
                 + [{"label": "InternalDoc", "key": d["doc_no"], "show": f"{d['date']} {d['kind']}", "via": "<ADDRESSES_REC|<FOLLOWS"}
                    for d in tl],
            evidence=ev,
            data={"status": st, "confirmed_status": confirmed_status, "number": r["number"], "text": r["text"], "report_title": r["report_title"],
                  "uncertain_docs": [d["doc_no"] for d in uncertain if d["doc_no"]],
                  "timeline": [{k: d[k] for k in ("date", "kind", "doc_no", "verdict", "scope", "title")} for d in tl]}))
    notes = []
    if as_of:
        notes.append(f"{as_of}까지 작성된 사내 문서만 썼다")
    if any(c.data["confirmed_status"] == INSPECTED for c in out):
        notes.append(SCOPE_NOTE)
    if any(c.data["uncertain_docs"] for c in out):
        notes.append("후속 문서가 여러 권고의 계획에 연결돼 있으나 권고별 적용 범위가 확인되지 않아 해당 권고의 작업·점검으로 단정하지 않았다")
    if all(c.data["status"] == "기록 없음" for c in out):
        notes.append("권고를 다룬 사내 문서가 없다")
    return BranchResult("temporal", out, notes)


RESPONSIBLE = """
MATCH (pl:Place)<-[cv:COVERS]-(u:Unit)
WHERE pl.name IN $places AND u.source IN $sources AND ($as_of IS NULL OR cv.date <= $as_of)
MATCH (p:Person)-[a:ASSIGNED]->(u)
WHERE $as_of IS NULL OR a.date <= $as_of
WITH pl, u, a.role AS role, a, p ORDER BY a.date DESC
WITH pl, u, role, head(collect({a: a, p: p})) AS last
RETURN pl.name AS place, u.unit_key AS unit, u.name AS unit_name, u.hq AS hq, u.org AS org, role,
       last.p.person_key AS person, last.p.name AS name, last.a.title AS title, last.a.date AS since,
       last.a.doc_id AS doc_id, last.a.chunk_id AS chunk, last.a.office AS office, last.a.mobile AS mobile,
       last.a.email AS email
ORDER BY place, unit_name, role
"""
CONTACT = """
MATCH (p:Person {person_key: $person})-[a:ASSIGNED]->(:Unit)
WHERE ($as_of IS NULL OR a.date <= $as_of) AND (a.office IS NOT NULL OR a.email IS NOT NULL)
RETURN a.office AS office, a.mobile AS mobile, a.email AS email, a.date AS date, a.chunk_id AS chunk
ORDER BY a.date DESC LIMIT 1
"""


def responsible(drv, places: list[str], as_of: str | None = None,
                sources: tuple[str, ...] = ("synthetic-v1",)) -> BranchResult:
    """장소를 관할하는 단위의 그날 책임자·담당자. 연락처는 그날까지의 가장 늦은 연락망·발령에서 가져온다."""
    with drv.session() as s:
        rows = s.run(RESPONSIBLE, places=places, as_of=as_of, sources=list(sources)).data()
        out = []
        for i, r in enumerate(rows):
            ev = [r["chunk"]] if r["chunk"] else []
            contact = {k: r[k] for k in ("office", "mobile", "email")}
            if not any(contact.values()):
                c = s.run(CONTACT, person=r["person"], as_of=as_of).single()
                if c:
                    contact = {k: c[k] for k in ("office", "mobile", "email")}
                    ev += [c["chunk"]] if c["chunk"] else []
            out.append(Candidate(
                "temporal", "Person", r["person"], i + 1, start=r["place"],
                path=[{"label": "Place", "key": r["place"], "show": r["place"], "via": None},
                      {"label": "Unit", "key": r["unit"], "show": f"{r['hq']} {r['unit_name']}", "via": "<COVERS"},
                      {"label": "Person", "key": r["person"], "show": f"{r['title']} {r['name']}", "via": "<ASSIGNED"}],
                evidence=ev,
                data={"org": r["org"], "hq": r["hq"], "unit": r["unit_name"], "role": r["role"], "title": r["title"],
                      "name": r["name"], "since": r["since"], **contact}))
    notes = [] if out else [f"{', '.join(places)}을 관할하는 단위의 {as_of or ''} 기록이 없다".strip()]
    if as_of:
        notes.append(f"{as_of}까지 작성된 조직 문서만 썼다")
    return BranchResult("temporal", out, notes)
