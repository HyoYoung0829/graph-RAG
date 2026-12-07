"""그래프 탐색 API. 청크·절·보고서 판본(원문 구조)은 빼고 지식 노드만 돌려준다."""
from __future__ import annotations

from . import schemas as S

KEY = {"Incident": "incident_id", "Report": "report_id", "Cause": "cause_id", "Recommendation": "rec_id",
       "Organization": "name", "Place": "name", "Line": "line_id", "Vehicle": "vehicle_id", "VehicleClass": "name",
       "CauseType": "name", "InternalDoc": "doc_id", "Person": "person_key", "Unit": "unit_key"}
HIDDEN = ["Chunk", "Section", "ReportVersion"]
SKIP_PROPS = {"embedding", "extractor", "file"}


def _scalar(v):
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v))
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return str(v)


def _name(label: str, p: dict) -> str:
    if label == "Incident":
        return p.get("title") or p.get("incident_id")
    if label == "Report":
        return p.get("report_no") or p.get("title") or p.get("report_id")
    if label in ("Cause", "Recommendation"):
        head = p.get("number") + " " if label == "Recommendation" and p.get("number") else ""
        return head + (p.get("short_name") or (p.get("text") or "")[:40])  # short_name: 화면용 한 줄 요약(graph/summary.py)
    if label == "Vehicle":
        return " ".join(x for x in (p.get("train_no"), p.get("role")) if x) or p.get("vehicle_id")
    if label == "InternalDoc":
        return p.get("doc_no") or p.get("title") or p.get("doc_id")
    return str(p.get("name") or p.get(KEY.get(label, "name")) or "")


def node(label: str, props: dict) -> S.GraphNode:
    return S.GraphNode(id=f"{label}:{props.get(KEY[label])}", label=label, name=_name(label, props),
                       props={k: _scalar(v) for k, v in props.items() if k not in SKIP_PROPS})


def parse_id(node_id: str) -> tuple[str, str]:
    label, _, key = node_id.partition(":")
    if label not in KEY or not key:
        raise ValueError(f"노드 ID 형식은 '라벨:키'다: {node_id}")
    return label, key


EXPAND = """
MATCH (n)-[r]-(m) WHERE elementId(n) IN $ids
  AND none(l IN labels(m) WHERE l IN $hidden) AND any(l IN labels(m) WHERE l IN $labels)
RETURN elementId(n) AS a, elementId(m) AS b, labels(m)[0] AS lab, properties(m) AS p,
       elementId(r) AS rid, type(r) AS t, properties(r) AS rp, elementId(startNode(r)) AS src
LIMIT $limit
"""


def neighborhood(drv, node_id: str, depth: int = 1, limit: int = 300, labels: list[str] | None = None) -> S.Graph:
    label, key = parse_id(node_id)
    labels = labels or list(KEY)
    with drv.session() as s:
        start = s.run(f"MATCH (n:{label} {{{KEY[label]}: $k}}) RETURN elementId(n) AS e, properties(n) AS p", k=key).single()
        if not start:
            return S.Graph(nodes=[], edges=[], truncated=False)
        nodes = {start["e"]: node(label, start["p"])}
        edges: dict[str, S.GraphEdge] = {}
        frontier, truncated = [start["e"]], False
        for _ in range(depth):
            room = limit - len(nodes)
            if room <= 0 or not frontier:
                truncated = truncated or bool(frontier)
                break
            rows = s.run(EXPAND, ids=frontier, hidden=HIDDEN, labels=labels, limit=room * 4).data()
            nxt = []
            for r in rows:
                if r["b"] not in nodes:
                    if len(nodes) >= limit:
                        truncated = True
                        continue
                    nodes[r["b"]] = node(r["lab"], r["p"])
                    nxt.append(r["b"])
                a, b = (r["a"], r["b"]) if r["src"] == r["a"] else (r["b"], r["a"])
                edges[r["rid"]] = S.GraphEdge(id=r["rid"], source=nodes[a].id, target=nodes[b].id, type=r["t"],
                                              props={k: _scalar(v) for k, v in r["rp"].items()})
            if len(rows) >= room * 4:
                truncated = True
            frontier = nxt
    return S.Graph(nodes=list(nodes.values()), edges=list(edges.values()), truncated=truncated)


def overview(drv, labels: list[str], limit: int = 3000) -> S.Graph:
    labels = [l for l in labels if l in KEY]
    with drv.session() as s:
        rows = s.run("""MATCH (n) WHERE labels(n)[0] IN $labels RETURN elementId(n) AS e, labels(n)[0] AS lab, properties(n) AS p
                        LIMIT $limit""", labels=labels, limit=limit).data()
        nodes = {r["e"]: node(r["lab"], r["p"]) for r in rows}
        rels = s.run("""MATCH (a)-[r]->(b) WHERE elementId(a) IN $ids AND elementId(b) IN $ids
                        RETURN elementId(r) AS rid, elementId(a) AS a, elementId(b) AS b, type(r) AS t, properties(r) AS rp""",
                     ids=list(nodes)).data()
    edges = [S.GraphEdge(id=r["rid"], source=nodes[r["a"]].id, target=nodes[r["b"]].id, type=r["t"],
                         props={k: _scalar(v) for k, v in r["rp"].items()}) for r in rels]
    return S.Graph(nodes=list(nodes.values()), edges=edges, truncated=len(rows) >= limit)
