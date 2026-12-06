"""가지 1: 메타패스 BFS. 정해진 관계 순서(메타패스)대로 한 단계씩 너비 우선으로 넓힌다.

메타패스는 (관계 방향과 이름, 도착 노드 종류)의 목록이다. 한 단계마다 지금 경계의 노드에서 그 관계 하나만
따라가 다음 경계를 만든다. 모든 관계를 다 따라가는 k-홉 BFS와 달리, 질문의 뜻에 맞는 길만 걷는다.

기준일(as_of)이 있으면 그날 뒤에 공개된 보고서는 건너뛴다. 원인·권고·차량은 보고서에 붙어 있으므로
보고서에서 길이 끊기면 그 뒤도 나오지 않는다. 사고 노드에 도착하는 단계는 그날까지 보고서가 공개된 사고만 받는다.

결과는 길(출발 → 도착 노드 목록)과 끝 노드의 근거 원문 조각(청크 ID, 쪽)이다.
"""
from __future__ import annotations

KEY = {"Incident": "incident_id", "Report": "report_id", "Cause": "cause_id", "Recommendation": "rec_id",
       "Organization": "name", "Place": "name", "Line": "line_id", "Vehicle": "vehicle_id",
       "VehicleClass": "name", "CauseType": "name"}
SHOW = {"Incident": "title", "Report": "title", "Cause": "text", "Recommendation": "text", "Vehicle": "model"}

# 질문 모양별 메타패스. "<"는 들어오는 관계, ">"는 나가는 관계.
METAPATHS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "causes": ("Incident", [("<ABOUT", "Report"), (">FOUND_CAUSE", "Cause")]),
    "cause_types": ("Incident", [("<ABOUT", "Report"), (">FOUND_CAUSE", "Cause"), (">OF_TYPE", "CauseType")]),
    # 권고에서 끝낸다. 받은 기관은 권고의 속성(orgs)으로 모은다. 기관에서 끝내면 같은 기관의 권고가 하나로 합쳐지고
    # 받은 기관이 없는 권고(766건 중 4건)는 길이 끊겨 빠졌다(검사 12번).
    "recs": ("Incident", [("<ABOUT", "Report"), (">ISSUED", "Recommendation")]),
    "rec_causes": ("Incident", [("<ABOUT", "Report"), (">ISSUED", "Recommendation"), (">ADDRESSES", "Cause")]),
    "vehicles": ("Incident", [("<ABOUT", "Report"), (">INVOLVED", "Vehicle"), (">OF_CLASS", "VehicleClass")]),
    "same_place": ("Place", [("<AT", "Incident")]),
    "same_class": ("VehicleClass", [("<OF_CLASS", "Vehicle"), ("<INVOLVED", "Report"), (">ABOUT", "Incident")]),
    "org_recs": ("Organization", [("<TO", "Recommendation"), ("<ISSUED", "Report"), (">ABOUT", "Incident")]),
}
MAX_PATHS = 500


def _step_query(rel: str, label: str) -> str:
    name = rel[1:]
    arrow = f"<-[r:{name}]-" if rel[0] == "<" else f"-[r:{name}]->"
    where = []
    if label == "Report":
        where.append("($as_of IS NULL OR b.published_date <= $as_of)")
    if label == "Incident":
        where.append("($as_of IS NULL OR b.first_published <= $as_of)")
    return f"""UNWIND $ids AS id MATCH (a) WHERE elementId(a) = id
MATCH (a){arrow}(b:{label}) {"WHERE " + " AND ".join(where) if where else ""}
RETURN id AS src, elementId(b) AS eid, b.{KEY[label]} AS key, b.{SHOW.get(label, KEY[label])} AS show,
       properties(r) AS rel"""


def expand(drv, start_keys: list[str], metapath: str, as_of: str | None = None) -> list[dict]:
    """출발 노드(KEY 값)에서 메타패스를 따라간 길 목록."""
    start_label, steps = METAPATHS[metapath]
    with drv.session() as s:
        starts = s.run(f"MATCH (n:{start_label}) WHERE n.{KEY[start_label]} IN $keys "
                       f"RETURN elementId(n) AS eid, n.{KEY[start_label]} AS key, "
                       f"n.{SHOW.get(start_label, KEY[start_label])} AS show", keys=start_keys).data()
        if start_label == "Incident" and as_of:
            ok = {r["k"] for r in s.run("MATCH (i:Incident) WHERE i.incident_id IN $keys AND i.first_published <= $as_of "
                                        "RETURN i.incident_id AS k", keys=start_keys, as_of=as_of)}
            starts = [x for x in starts if x["key"] in ok]
        paths = [[{"label": start_label, "key": x["key"], "show": x["show"], "eid": x["eid"]}] for x in starts]
        for rel, label in steps:
            if not paths:
                break
            frontier = sorted({p[-1]["eid"] for p in paths})
            nxt: dict[str, list[dict]] = {}
            for r in s.run(_step_query(rel, label), ids=frontier, as_of=as_of):
                nxt.setdefault(r["src"], []).append({"label": label, "key": r["key"], "show": r["show"],
                                                     "eid": r["eid"], "via": rel, "rel": r["rel"]})
            paths = [p + [n] for p in paths for n in nxt.get(p[-1]["eid"], [])
                     if n["eid"] not in {x["eid"] for x in p}][:MAX_PATHS]
        recs = sorted({p[-1]["key"] for p in paths if p[-1]["label"] == "Recommendation"})
        if recs:   # 권고에서 끝나는 길에는 받은 기관을 붙인다(없으면 빈 목록)
            orgs = {r["k"]: r["orgs"] for r in s.run(
                """MATCH (x:Recommendation) WHERE x.rec_id IN $keys OPTIONAL MATCH (x)-[:TO]->(o:Organization)
                   RETURN x.rec_id AS k, collect(DISTINCT o.name) AS orgs""", keys=recs)}
            for p in paths:
                if p[-1]["label"] == "Recommendation":
                    p[-1]["orgs"] = sorted(orgs.get(p[-1]["key"], []))
        ends = sorted({p[-1]["eid"] for p in paths})
        evidence: dict[str, list[dict]] = {}
        for r in s.run("""UNWIND $ids AS id MATCH (n) WHERE elementId(n) = id
                          MATCH (n)-[:EVIDENCE]->(c:Chunk)
                          RETURN id, c.chunk_id AS chunk, c.page_start AS page ORDER BY page""", ids=ends):
            evidence.setdefault(r["id"], []).append({"chunk": r["chunk"], "page": r["page"]})
        # 끝 노드가 근거를 갖지 않는 종류(기관·유형 등)면 바로 앞 노드의 근거를 쓴다.
        mids = sorted({p[-2]["eid"] for p in paths if len(p) > 1 and p[-1]["eid"] not in evidence})
        for r in s.run("""UNWIND $ids AS id MATCH (n) WHERE elementId(n) = id
                          MATCH (n)-[:EVIDENCE]->(c:Chunk)
                          RETURN id, c.chunk_id AS chunk, c.page_start AS page ORDER BY page""", ids=mids):
            evidence.setdefault(r["id"], []).append({"chunk": r["chunk"], "page": r["page"]})
    out = []
    for p in paths:
        ev = evidence.get(p[-1]["eid"]) or (evidence.get(p[-2]["eid"]) if len(p) > 1 else None) or []
        out.append({"path": [{k: v for k, v in n.items() if k != "eid"} for n in p], "evidence": ev})
    return out
