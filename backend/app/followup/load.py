"""합성 후속 문서를 Neo4j에 넣는다. 그래프 노드와 검색용 청크를 함께 넣어 모든 검색 방식이 같은 문서를 본다.

스키마 (합성 문서는 모두 source = 'synthetic-v0' 또는 'synthetic-v1')
    (:InternalDoc {doc_id, doc_no, date, kind, title, verdict, scope, org, source, file})-[:HAS_CHUNK]->(:Chunk {source})
    (:InternalDoc)-[:BY]->(:Organization)
    v0  (:InternalDoc)-[:ADDRESSES_REC {basis, how, verdict, quotes}]->(:Recommendation) link.py(Luna)가 고르고 규칙 r3(link.scoped)로 좁힌 연결.
        how: direct | scoped(앞 문서의 권고 범위 안) | inherited(앞 문서 범위를 물려받음, 권고별 범위 미확인)
        verdict: 점검표만. 그 권고를 점검한 표 행의 판정(scope.py). 없으면 문서의 종합 판정을 쓴다
        (:InternalDoc)-[:FOLLOWS {basis}]->(:InternalDoc)              앞 문서를 이어받음(parent.py, 여럿일 수 있음)
    v1  (:Unit {unit_key, org, hq, name})-[:PART_OF]->(:Organization)
        (:Unit)-[:COVERS {date, doc_id}]->(:Place)
        (:Person {person_key, name, org})-[:ASSIGNED {role, title, date, doc_id, chunk_id, office, mobile, email}]->(:Unit)
청크는 실제 보고서 청크와 같은 벡터 인덱스에 들어간다. 검색할 때 source로 실제만·실제+v0·실제+v0+v1을 고른다.

다시 돌리면 합성 노드를 모두 지우고 새로 만든다. 실제 보고서 노드는 건드리지 않는다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.followup.load
    cd backend && uv run --env-file ../.env python -m app.followup.load --links-only   # 문서→권고·앞 문서 연결만 다시 넣는다
"""
from __future__ import annotations

import argparse
import json
import sys

from ..ingest.stages.load import driver
from .docs import embed_text, load_all
from .link import LINKS, Vectors, scoped
from .parent import PARENTS, raw_links
from .scope import SCOPES
from .orgchart import build


REC_LINKS = """UNWIND $lk AS l MATCH (d:InternalDoc {doc_id: l.doc_id})
                     UNWIND l.recs AS r MATCH (x:Recommendation {rec_id: r.rec_id})
                     MERGE (d)-[e:ADDRESSES_REC]->(x) SET e.basis = r.basis, e.how = r.how, e.verdict = r.verdict, e.quotes = r.quotes"""
FOLLOWS = """UNWIND $lk AS l MATCH (d:InternalDoc {doc_id: l.doc_id})
                     UNWIND l.follows AS f MATCH (p:InternalDoc {doc_id: f.doc_id})
                     MERGE (d)-[e:FOLLOWS]->(p) SET e.basis = f.basis"""


def require_results(allow_old: bool = False) -> None:
    """재적재에 쓰는 추출 결과 파일(권고 연결·앞 문서·권고 범위)이 모두 있는지 먼저 본다(2026-12-08, 외부 검토 지적 4).

    앞 문서·권고 범위 파일이 없으면 parent·scope가 예전 연결(link-v1의 앞 문서, 규칙만의 범위)로 돌아가는데, 그 연결이
    계획의 권고를 일지에 모두 퍼뜨린 적이 있다(vd-14). 기본 재적재는 멈추고, 예전 결과로 비교할 때만 --allow-old로 켠다.
    """
    need = [LINKS] + ([] if allow_old else [PARENTS, SCOPES])
    missing = [str(p) for p in need if not p.exists()]
    if missing:
        raise SystemExit("재적재에 필요한 결과 파일이 없다(예전 연결로 돌아가지 않으려면 먼저 만든다. "
                         "예전 결과로 비교하려면 --allow-old):\n  " + "\n  ".join(missing))


def links_for(docs) -> dict[str, dict]:
    kinds = {d.doc_id: d.kind for d in docs}
    raw = raw_links()
    picked = ({json.loads(l)["doc_id"]: json.loads(l)["recs"] for l in SCOPES.read_text(encoding="utf-8").splitlines() if l}
              if SCOPES.exists() else None)
    return scoped(raw, kinds, picked)


def relink() -> None:
    """노드·청크는 그대로 두고 v0 문서→권고(ADDRESSES_REC)와 문서→앞 문서(FOLLOWS) 연결만 지우고 다시 넣는다(한 트랜잭션)."""
    links = links_for(load_all(("synthetic-v0",)))
    lk = [{"doc_id": k, "recs": v["recs"], "follows": v["follows"]} for k, v in links.items()]
    drv = driver()
    try:
        with drv.session() as s:
            def tx(t):
                t.run("MATCH (d:InternalDoc {source: 'synthetic-v0'})-[e:ADDRESSES_REC]->() DELETE e")
                t.run(REC_LINKS, lk=lk)
                t.run("MATCH (d:InternalDoc {source: 'synthetic-v0'})-[e:FOLLOWS]->(:InternalDoc {source: 'synthetic-v0'}) DELETE e")
                t.run(FOLLOWS, lk=lk)
                print("FOLLOWS", t.run("MATCH (:InternalDoc {source: 'synthetic-v0'})-[e:FOLLOWS]->() RETURN count(e) AS n").single()["n"])
                return t.run("""MATCH (:InternalDoc {source: 'synthetic-v0'})-[e:ADDRESSES_REC]->()
                                 RETURN e.how AS how, count(*) AS n ORDER BY how""").data()
            for r in s.execute_write(tx):
                print(f"ADDRESSES_REC {r['how']} {r['n']}")
    finally:
        drv.close()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--links-only", action="store_true")
    ap.add_argument("--allow-old", action="store_true", help="앞 문서·권고 범위 결과 파일이 없으면 예전 연결로 넣는다(비교 실험용)")
    args = ap.parse_args()
    require_results(args.allow_old)
    if args.links_only:
        relink()
        return
    docs = load_all()
    links = links_for([d for d in docs if d.source == "synthetic-v0"])
    vec = Vectors()
    texts = [(c["chunk_id"], embed_text(d, c["text"])) for d in docs for c in d.chunks]
    embs = dict(zip([t[0] for t in texts], vec([t[1] for t in texts], "document").tolist()))
    drv = driver()
    try:
        with drv.session() as s:
            places = {r["n"] for r in s.run("MATCH (p:Place) RETURN p.name AS n")}
        units, asg, issues = build([d for d in docs if d.source == "synthetic-v1"], places)
        from .orgchart import header
        with drv.session() as s:
            s.run("CREATE CONSTRAINT internal_doc IF NOT EXISTS FOR (n:InternalDoc) REQUIRE n.doc_id IS UNIQUE")
            s.run("CREATE CONSTRAINT unit_key IF NOT EXISTS FOR (n:Unit) REQUIRE n.unit_key IS UNIQUE")
            s.run("CREATE CONSTRAINT person_key IF NOT EXISTS FOR (n:Person) REQUIRE n.person_key IS UNIQUE")
            rows = []
            for d in docs:
                org = d.org or header(d)[0]
                rows.append({"doc_id": d.doc_id, "doc_no": d.doc_no, "date": d.date, "kind": d.kind, "title": d.title,
                             "verdict": d.verdict, "scope": d.scope, "org": org, "source": d.source, "file": d.file,
                             "chunks": [{"chunk_id": c["chunk_id"], "order": c["order"], "text": c["text"],
                                         "embedding": embs[c["chunk_id"]]} for c in d.chunks]})
            # 지우기와 다시 만들기를 한 트랜잭션으로 한다(2026-12-08, 외부 검토 지적 3). 중간에 실패하면 모두 되돌아가
            # 예전 합성 자료가 그대로 남는다. 입력(문서·임베딩·연결·조직)은 이 앞에서 모두 준비했다.
            def tx(t):
                t.run("MATCH (n) WHERE n.source STARTS WITH 'synthetic' DETACH DELETE n")
                t.run("""UNWIND $rows AS r
                         CREATE (n:InternalDoc {doc_id: r.doc_id, doc_no: r.doc_no, date: r.date, kind: r.kind, title: r.title,
                                                verdict: r.verdict, scope: r.scope, org: r.org, source: r.source, file: r.file})
                         WITH n, r
                         OPTIONAL MATCH (o:Organization {name: r.org})
                         FOREACH (_ IN CASE WHEN o IS NULL THEN [] ELSE [1] END | MERGE (n)-[:BY]->(o))
                         WITH n, r
                         UNWIND r.chunks AS c
                         CREATE (n)-[:HAS_CHUNK]->(:Chunk {chunk_id: c.chunk_id, text: c.text, order: c.order, kind: 'internal',
                                                          source: r.source, page_start: null, embedding: c.embedding})""",
                      rows=rows)
                lk = [{"doc_id": k, "recs": v["recs"], "follows": v["follows"]} for k, v in links.items()]
                t.run(REC_LINKS, lk=lk)
                t.run(FOLLOWS, lk=lk)
                t.run("""UNWIND $us AS u
                         CREATE (n:Unit {unit_key: u.key, org: u.org, hq: u.hq, name: u.name, source: 'synthetic-v1'})
                         WITH n, u OPTIONAL MATCH (o:Organization {name: u.org})
                         FOREACH (_ IN CASE WHEN o IS NULL THEN [] ELSE [1] END | MERGE (n)-[:PART_OF]->(o))
                         WITH n, u UNWIND u.covers AS p MATCH (pl:Place {name: p})
                         MERGE (n)-[c:COVERS]->(pl) SET c.date = u.date, c.doc_id = u.doc_id""",
                      us=[{"key": u.key, "org": u.org, "hq": u.hq, "name": u.name, "covers": u.covers,
                           "date": next((a.date for a in asg if a.unit_key == u.key), None),
                           "doc_id": next((a.doc_id for a in asg if a.unit_key == u.key), None)} for u in units.values()])
                t.run("""UNWIND $asg AS a
                         MERGE (p:Person {person_key: a.org + '|' + a.name})
                           ON CREATE SET p.name = a.name, p.org = a.org, p.source = 'synthetic-v1'
                         WITH p, a MATCH (u:Unit {unit_key: a.unit_key})
                         CREATE (p)-[:ASSIGNED {role: a.role, title: a.title, date: a.date, doc_id: a.doc_id,
                                                chunk_id: a.chunk_id, office: a.office, mobile: a.mobile, email: a.email}]->(u)""",
                      asg=[a.__dict__ for a in asg])
            s.execute_write(tx)
            counts = s.run("""MATCH (n) WHERE n.source STARTS WITH 'synthetic'
                              RETURN n.source AS src, labels(n)[0] AS label, count(*) AS n ORDER BY src, label""").data()
            rels = s.run("""MATCH (a)-[r]->(b) WHERE a.source STARTS WITH 'synthetic'
                            RETURN type(r) AS rel, count(*) AS n ORDER BY rel""").data()
    finally:
        drv.close()
    for c in counts:
        print(f"{c['src']} {c['label']} {c['n']}")
    for r in rels:
        print(f"관계 {r['rel']} {r['n']}")
    print(f"조직 정보 규칙이 못 맞춘 것 {len(issues)}건 (check.py가 자세히 보여준다)")


if __name__ == "__main__":
    main()
