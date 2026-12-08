"""유형별 평가 질문 작성자에게 줄 자료 묶음(2026-12-08). Neo4j의 내용을 사람이 읽는 표로 옮긴다.

작성자는 그래프 스키마·코드·검색 경로를 모른다. 받는 것은 보고서·사내 문서를 정리한 표와 사내 문서 원문 일부뿐이다.
- incidents.md   사고 142건: 발생일·제목·노선·운영기관·사고 종류·화물 여부·장소·최종보고서 공개일, 원인(주원인/기여, 유형),
                 권고(받은 기관, 긴급 여부, 겨냥한 원인 번호), 관련 차량(형식·계열)
- internal_docs.md  합성 사내 문서 176건 목록: 날짜·기관·종류·제목·문서번호, 다루는 권고, 앞 문서
- org.md         합성 조직 정보: 부서별 관할 장소와 담당자(직책)
- doc_samples.md 사내 문서 원문: 시드 고정으로 고른 사고 몇 건의 문서 전부

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.typeset.materials
"""
from __future__ import annotations

import random
from collections import defaultdict

from ..ingest.config import ROOT
from ..ingest.stages.load import driver

OUT = ROOT / "evaluation/typeset/materials"
SYNTH_DOCS = [ROOT / "evaluation/synthetic/v0/docs", ROOT / "evaluation/synthetic/v1/docs"]
SAMPLE_SEED = 20261208
SAMPLE_INCIDENTS = 8
NOTE = "※ 표의 내용은 철도사고 조사보고서(실제)와 실험용 합성 사내 문서에서 정리한 것이다.\n\n"


def _incidents(s) -> str:
    rows = s.run("""
        MATCH (i:Incident)<-[:ABOUT]-(r:Report {report_kind: '최종'})
        OPTIONAL MATCH (i)-[:AT]->(p:Place)
        WITH i, r, collect(DISTINCT p.name) AS places
        RETURN i.incident_id AS id, i.title AS title, i.accident_date AS date, i.line AS line, i.operator AS operator,
               i.accident_type AS type, i.freight AS freight, places, r.report_id AS report, r.published_date AS published
        ORDER BY i.accident_date""").data()
    causes = defaultdict(list)
    for c in s.run("""MATCH (r:Report {report_kind: '최종'})-[:FOUND_CAUSE]->(c:Cause)
                      OPTIONAL MATCH (c)-[:OF_TYPE]->(t:CauseType)
                      RETURN r.report_id AS report, c.cause_id AS id, c.kind AS kind, c.short_name AS name,
                             collect(t.name) AS types ORDER BY c.cause_id""").data():
        causes[c["report"]].append(c)
    recs = defaultdict(list)
    for x in s.run("""MATCH (r:Report {report_kind: '최종'})-[:ISSUED]->(rec:Recommendation)
                      OPTIONAL MATCH (rec)-[:TO]->(o:Organization)
                      OPTIONAL MATCH (rec)-[:ADDRESSES]->(c:Cause)
                      RETURN r.report_id AS report, rec.rec_id AS id, coalesce(rec.short_name, left(rec.text, 60)) AS name,
                             rec.urgent AS urgent, collect(DISTINCT o.name) AS orgs, collect(DISTINCT c.cause_id) AS targets
                      ORDER BY rec.rec_id""").data():
        recs[x["report"]].append(x)
    vehicles = defaultdict(list)
    for v in s.run("""MATCH (r:Report {report_kind: '최종'})-[:INVOLVED]->(v:Vehicle)
                      OPTIONAL MATCH (v)-[:OF_CLASS]->(k:VehicleClass)
                      RETURN r.report_id AS report, v.role AS role, v.model AS model, v.train_type AS train_type,
                             k.name AS cls""").data():
        vehicles[v["report"]].append(v)

    out = ["# 철도사고 목록 (사고 142건, 최종 조사보고서 기준)\n", NOTE,
           "원인 번호(C1…)는 그 사고 안에서만 쓰는 번호다. 권고의 '겨냥한 원인'은 그 권고가 고치려는 원인 번호다. "
           "원인 유형은 9가지(차량·시설·신호·전기·작업·관제 취급·운전 취급 등) 중 하나 이상이다.\n"]
    for r in rows:
        num = {c["id"]: f"C{n}" for n, c in enumerate(causes[r["report"]], 1)}
        out.append(f"\n## {r['date']} {r['title']}  [사고번호 {r['id']}]")
        out.append(f"- 노선: {r['line'] or '-'} / 운영기관: {r['operator'] or '-'} / 사고 종류: {r['type']} / "
                   f"화물열차: {'예' if str(r['freight']) == 'True' else '아니오'} / 장소: {', '.join(r['places']) or '-'}")
        out.append(f"- 최종보고서 공개일: {r['published'] or '-'}")
        for c in causes[r["report"]]:
            out.append(f"- 원인 {num[c['id']]} ({c['kind']}, 유형: {', '.join(c['types']) or '-'}): {c['name']}")
        for x in recs[r["report"]]:
            tgt = ", ".join(num.get(t, "?") for t in x["targets"]) or "-"
            urgent = " [긴급권고]" if str(x["urgent"]) == "True" else ""
            out.append(f"- 권고{urgent} → {', '.join(x['orgs']) or '-'} (겨냥한 원인: {tgt}): {x['name']}")
        for v in vehicles[r["report"]]:
            out.append(f"- 차량: {v['role'] or '-'} / {v['train_type'] or '-'} / 형식 {v['model'] or '-'} / 계열 {v['cls'] or '-'}")
    return "\n".join(out) + "\n"


def _internal_docs(s) -> str:
    rows = s.run("""
        MATCH (d:InternalDoc)
        OPTIONAL MATCH (d)-[:ADDRESSES_REC]->(rec:Recommendation)<-[:ISSUED]-(:Report)-[:ABOUT]->(i:Incident)
        OPTIONAL MATCH (d)-[:FOLLOWS]->(prev:InternalDoc)
        RETURN d.doc_no AS no, d.date AS date, d.org AS org, d.kind AS kind, d.title AS title,
               collect(DISTINCT i.accident_date + ' ' + i.title + ' / 권고: ' + coalesce(rec.short_name, left(rec.text, 50))) AS recs,
               collect(DISTINCT prev.doc_no) AS prev
        ORDER BY d.date, d.doc_no""").data()
    kinds = {"plan": "조치 계획", "maintenance": "작업 일지", "inspection": "점검표", "regulation": "규정 개정"}
    out = ["# 사내 후속 문서 목록 (합성 176건)\n", NOTE,
           "기관이 조사보고서의 권고를 받은 뒤 만든 문서다. '앞 문서'는 이 문서가 이어받은 문서다. "
           "업무분장표·비상연락망·인사발령 같은 조직 문서는 org.md에 정리했다.\n"]
    for r in rows:
        out.append(f"\n- {r['date']} [{r['org']}] {kinds.get(r['kind'], r['kind'])} 「{r['title']}」 ({r['no']})")
        for x in r["recs"]:
            out.append(f"  - 다루는 권고: {x}")
        if r["prev"]:
            out.append(f"  - 앞 문서: {', '.join(r['prev'])}")
    return "\n".join(out) + "\n"


def _org(s) -> str:
    rows = s.run("""
        MATCH (u:Unit)
        OPTIONAL MATCH (u)-[:COVERS]->(p:Place)
        WITH u, collect(DISTINCT p.name) AS places
        OPTIONAL MATCH (person:Person)-[a:ASSIGNED]->(u)
        RETURN u.org AS org, u.hq AS hq, u.name AS name, places,
               collect(DISTINCT person.name + '(' + coalesce(a.title, a.role) + ', ' + a.date + ')') AS people
        ORDER BY org, hq, name""").data()
    out = ["# 조직 정보 (합성: 업무분장표·비상연락망·인사발령)\n", NOTE,
           "부서마다 관할 장소와 담당자(직책, 발령일)를 적었다.\n"]
    for r in rows:
        out.append(f"\n- {r['org']} {r['hq'] or ''} {r['name']}")
        if r["places"]:
            out.append(f"  - 관할: {', '.join(sorted(r['places']))}")
        if r["people"]:
            out.append(f"  - 담당자: {', '.join(sorted(r['people']))}")
    return "\n".join(out) + "\n"


def _doc_samples(s) -> str:
    ids = [r["id"] for r in s.run("""MATCH (i:Incident)<-[:ABOUT]-(:Report)-[:ISSUED]->(:Recommendation)<-[:ADDRESSES_REC]-(:InternalDoc)
                                     RETURN DISTINCT i.incident_id AS id ORDER BY id""").data()]
    picked = sorted(random.Random(SAMPLE_SEED).sample(ids, min(SAMPLE_INCIDENTS, len(ids))))
    files = s.run("""MATCH (i:Incident)<-[:ABOUT]-(:Report)-[:ISSUED]->(:Recommendation)<-[:ADDRESSES_REC]-(d:InternalDoc)
                     WHERE i.incident_id IN $ids
                     RETURN i.incident_id AS id, i.title AS title, collect(DISTINCT d.file) AS files ORDER BY id""",
                  ids=picked).data()
    out = ["# 사내 문서 원문 (합성, 사고 몇 건의 문서 전부)\n", NOTE]
    for r in files:
        out.append(f"\n# 사고: {r['title']}\n")
        for name in sorted(r["files"]):
            path = next((d / name for d in SYNTH_DOCS if (d / name).exists()), None)
            if path:
                out.append(f"\n---\n## 파일 {name}\n\n{path.read_text(encoding='utf-8')}")
    return "\n".join(out) + "\n"


def build() -> dict[str, str]:
    with driver().session() as s:
        return {"incidents.md": _incidents(s), "internal_docs.md": _internal_docs(s),
                "org.md": _org(s), "doc_samples.md": _doc_samples(s)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in build().items():
        (OUT / name).write_text(text, encoding="utf-8")
        print(f"{name}: {len(text):,}자")


if __name__ == "__main__":
    main()
