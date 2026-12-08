"""가지 3: 시점 추적. 날짜가 다른 사내 문서를 이어 "그날 기준으로 어디까지 왔나", "그날 누가 맡았나"를 답한다.

두 가지 질문 모양을 다룬다. 둘 다 기준일(as_of) 뒤 문서는 보지 않는다(미래 정보 차단).

1. 권고 이행 상태 (rec_status): 권고 → 그 권고를 다룬 사내 문서(ADDRESSES_REC)를 날짜순으로 늘어놓고, 마지막 문서로
   상태를 정한다. 2026-12-07(규칙 r3)부터 정비 일지·점검표도 자기가 다룬 권고에 직접 이어져 있어 FOLLOWS를 따라가지
   않는다. 예전에는 계획서에서 FOLLOWS로 내려가, 권고 일부만 다룬 일지가 계획의 모든 권고에 퍼졌다(vd-14).
   연결의 how가 inherited(권고별 범위 미확인)인 문서는 타임라인에 표시만 하고 상태 계산에는 넣지 않는다.
   점검표의 판정은 연결의 verdict(그 권고를 점검한 표 행의 판정, 2026-12-08)를 먼저 쓰고, 없으면 문서의 종합 판정을 쓴다.
   - 기록 없음: 권고를 다룬 사내 문서가 없다. 이행 여부를 알 수 없다.
   - 계획만 있음: 계획서만 있고 규정 개정·작업·점검 기록이 없다.
   - 규정 개정 있음: 규정 개정 공문은 있고 작업·점검 기록이 없다(2026-12-08 전에는 '계획만 있음'으로 셌다).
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

import re

from .result import BranchResult, Candidate

SOURCES = ("synthetic-v0", "synthetic-v1")

REC_DOCS = """
MATCH (rep:Report)-[:ISSUED]->(x:Recommendation)
WHERE (($recs IS NOT NULL AND x.rec_id IN $recs) OR ($reports IS NOT NULL AND rep.report_id IN $reports))
  AND ($as_of IS NULL OR rep.published_date <= $as_of)
OPTIONAL MATCH (x)<-[e:ADDRESSES_REC]-(d:InternalDoc)
WHERE d.source IN $sources AND ($as_of IS NULL OR d.date <= $as_of)
WITH rep, x, d, e, [(d)-[:HAS_CHUNK]->(c) | {id: c.chunk_id, order: c.order, text: c.text}] AS chunks
WITH rep, x, collect(CASE WHEN d IS NULL THEN NULL ELSE
       {doc_id: d.doc_id, doc_no: d.doc_no, date: d.date, kind: d.kind, org: d.org, verdict: coalesce(e.verdict, d.verdict), doc_verdict: d.verdict, scope: d.scope, title: d.title,
        uncertain: coalesce(e.how = 'inherited', false), quotes: coalesce(e.quotes, []), chunks: chunks} END) AS docs
RETURN rep.report_id AS report, rep.report_no AS report_no, rep.title AS report_title, x.rec_id AS rec, x.number AS number, x.text AS text,
       x.urgent AS urgent, [(x)-[:TO]->(o:Organization) | o.name] AS orgs, docs
ORDER BY rec
"""


INSPECTED = "점검 적합(점검 범위만 확인)"
REGULATED = "규정 개정 있음"
UNCERTAIN_NOTE = ("'권고별 범위 미확인' 문서는 이 권고의 계획을 이어받았지만 어느 권고를 다뤘는지 확인되지 않아 "
                  "상태 판단에 넣지 않았다")
SCOPE_NOTE = "점검 적합은 점검표의 점검 대상 범위만 이행이 확인됐다는 뜻이다. 권고 전체의 이행 완료로 읽지 않는다"


VERDICTS = ("적합", "미흡")
NO_VERDICT_NOTE = "판정을 읽지 못한 점검표는 적합·미흡 어느 쪽으로도 세지 않고 상태 판단에서 뺐다(원문 확인 필요)"


def status(timeline: list[dict]) -> str:
    """날짜순 문서 목록 → 상태. 순수 함수라 그래프 없이 시험한다.

    점검표는 판정이 '적합'·'미흡'으로 읽힌 것만 상태를 정한다. 판정을 읽지 못한 점검표(verdict 없음)를 미흡으로
    단정하지 않는다(2026-12-08, 외부 검토 지적 1). 그런 점검표는 없는 것처럼 보고 rec_status가 메모를 단다.
    """
    if not timeline:
        return "기록 없음"
    insp = [d for d in timeline if d["kind"] == "inspection" and d.get("verdict") in VERDICTS]
    if not insp:
        if any(d["kind"] == "maintenance" for d in timeline):
            return "작업 기록, 점검 전"
        return REGULATED if any(d["kind"] == "regulation" for d in timeline) else "계획만 있음"
    last = insp[-1]
    if last["verdict"] == "적합":
        return INSPECTED
    after = [d for d in timeline if d["date"] > last["date"] and d["kind"] == "maintenance"]
    return "재조치 중" if after else "미흡 판정"


def _norm(s: str) -> str:
    return re.sub(r"[\s|*·,.]+", "", s or "")


_FAIL_ROW = re.compile(r"\|\s*미흡\s*\|")   # 점검표의 미흡 판정 행


def _evidence(d: dict) -> list[str]:
    """문서의 근거 청크: 앞 두 조각(제목·번호·날짜) + 이 권고를 다뤘다고 인용된 구절이 든 조각(2026-12-08).

    전에는 앞 두 조각과 '판정'이 든 조각만 실어, 작업 일지는 작업 내용이 통째로 빠지고(vd-14: 5~7번 작업을 특정 못 함)
    점검표는 제출기한 조각이 빠졌다(vd-11). 연결의 quotes(scope.py가 원문 글자 그대로 확인한 구절)가 든 조각을 싣고,
    점검표는 종합 판정·제출기한 조각과 미흡 판정 행도 싣는다(미흡 행이 인용에서 빠져도 종합 판정의 근거라서, vd-15 계량기 교정 행). 섞인 일지(0752)의 다른 연쇄 작업은 인용되지 않아 빠진다.
    인용이 없으면(계획서 등) 예전처럼 '판정'이 든 조각을 싣는다.
    """
    cs = sorted(d["chunks"], key=lambda c: c["order"])
    qs = [q for q in map(_norm, d.get("quotes") or []) if len(q) >= 6]
    if qs:
        rest = [c for c in cs[2:] if any(q in _norm(c["text"]) for q in qs)][:8]
        if d.get("kind") == "inspection":
            rest += [c for c in cs[2:] if c not in rest and ("종합 판정" in c["text"] or "제출기한" in c["text"]
                                                            or _FAIL_ROW.search(c["text"]))]
    else:
        rest = [c for c in cs[2:] if "판정" in c["text"] or "제출기한" in c["text"]]
    return [c["id"] for c in cs[:2] + rest]


def rec_status(drv, recs: list[str] | None = None, reports: list[str] | None = None, as_of: str | None = None,
               sources: tuple[str, ...] = SOURCES) -> BranchResult:
    if recs is None and reports is None:
        raise ValueError("recs나 reports 중 하나는 있어야 한다")
    with drv.session() as s:
        rows = s.run(REC_DOCS, recs=recs, reports=reports, as_of=as_of, sources=list(sources)).data()
    out = []
    for i, r in enumerate(rows):
        tl = sorted(r["docs"], key=lambda d: (d["date"], d["doc_no"] or ""))
        st = status([d for d in tl if not d.get("uncertain")])
        ev = [c for d in tl if not d.get("uncertain") for c in _evidence(d)]
        out.append(Candidate(
            "temporal", "Recommendation", r["rec"], i + 1, start=r["report"],
            path=[{"label": "Report", "key": r["report"], "show": r["report_no"], "via": None},
                  {"label": "Recommendation", "key": r["rec"], "show": r["number"], "via": ">ISSUED"}]
                 + [{"label": "InternalDoc", "key": d["doc_no"], "show": f"{d['date']} {d['kind']}", "via": "<ADDRESSES_REC|<FOLLOWS"}
                    for d in tl],
            evidence=ev,
            data={"status": st, "number": r["number"], "text": r["text"], "report_title": r["report_title"],
                  "urgent": r.get("urgent") is True, "orgs": sorted(set(r.get("orgs") or [])),
                  "timeline": [{**{k: d[k] for k in ("date", "kind", "doc_no", "verdict", "scope", "title")},
                                "org": d.get("org"),
                                "doc_verdict": d.get("doc_verdict"), "uncertain": bool(d.get("uncertain"))} for d in tl]}))
    notes = []
    if as_of:
        notes.append(f"{as_of}까지 작성된 사내 문서만 썼다")
    if any(c.data["status"] == INSPECTED for c in out):
        notes.append(SCOPE_NOTE)
    if any(t["uncertain"] for c in out for t in c.data["timeline"]):
        notes.append(UNCERTAIN_NOTE)
    if any(t["kind"] == "inspection" and t.get("verdict") not in VERDICTS for c in out for t in c.data["timeline"]):
        notes.append(NO_VERDICT_NOTE)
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
# 휴대전화만 적힌 연락처도 찾는다(2026-12-08, 외부 검토 지적 8). 담당자가 몇 명뿐이라 사람마다 한 번 묻는 것은 그대로 둔다.
CONTACT = """
MATCH (p:Person {person_key: $person})-[a:ASSIGNED]->(:Unit)
WHERE ($as_of IS NULL OR a.date <= $as_of) AND (a.office IS NOT NULL OR a.mobile IS NOT NULL OR a.email IS NOT NULL)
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
