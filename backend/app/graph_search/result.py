"""검색 가지의 공통 입력·출력 형식.

가지마다 돌려주는 모양이 달라(청크 순위, 관계 경로, 집계 묶음) 그대로는 합치거나 답 쓰기에 넘기기 어렵다.
모든 가지는 Candidate 목록을 담은 BranchResult를 돌려주고, merge()가 여러 가지의 결과를 하나로 모은다.

- Candidate: 가지가 찾은 것 하나. 무엇(kind, key), 어떻게 찾았나(start, path), 어느 원문이 근거인가(evidence).
  - 벡터·키워드 검색: kind='chunk', key=청크 ID, rank·score
  - 그래프 탐색(가지 1·3): kind=끝 노드 종류, start=출발 개체, path=관계 경로, evidence=근거 청크 ID
  - 비슷한 사고(가지 2): kind='Incident', data.shared=공유 속성과 가중치
  - 집계(가지 4): kind='group', key='기준=값', data.count와 data.incidents=대상 사고 ID
- merge(): 같은 원문(청크)은 한 번만 싣고, 어느 가지·경로에서 왔는지(via)를 남긴다. 순위는 RRF로 합친다.

입력은 가지마다 다르지만 기준일(as_of)은 모든 가지가 받는다. 기준일 뒤 자료는 각 가지가 거른다.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

RRF_K = 60


@dataclass
class Candidate:
    branch: str                      # metapath, similar, temporal, aggregate, vector, keyword, text2cypher
    kind: str                        # chunk, Incident, Recommendation, Cause, group, Person ...
    key: str                         # 청크 ID, 노드 키, 'cause_type=차량' 같은 묶음 이름
    rank: int
    score: float | None = None
    start: str | None = None         # 출발 개체 키
    path: list[dict] = field(default_factory=list)       # [{label, key, show, via}], 출발 → 끝
    evidence: list[str] = field(default_factory=list)    # 근거 청크 ID
    data: dict = field(default_factory=dict)             # 가지별 덧붙임(건수, 공유 속성, 날짜, 상태 등)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BranchResult:
    branch: str
    candidates: list[Candidate]
    notes: list[str] = field(default_factory=list)       # "대상 사고 없음", "기준일 뒤 자료 제외" 같은 설명

    def to_dict(self) -> dict:
        return {"branch": self.branch, "candidates": [c.to_dict() for c in self.candidates], "notes": self.notes}


# --- 가지별 결과를 공통 형식으로 옮기는 함수 ---

def from_hits(hits, branch: str) -> BranchResult:
    """retrieval의 Hit(chunk_id, score, rank) 목록."""
    return BranchResult(branch, [Candidate(branch, "chunk", h.chunk_id, h.rank, h.score, evidence=[h.chunk_id])
                                 for h in hits])


def from_paths(paths: list[dict], branch: str = "metapath") -> BranchResult:
    """metapath.expand()의 결과. 끝 노드가 같은 길은 하나로 모으고 경로는 첫 길을 남긴다."""
    seen: dict[tuple, Candidate] = {}
    for p in paths:
        end = p["path"][-1]
        k = (end["label"], end["key"])
        if k not in seen:
            seen[k] = Candidate(branch, end["label"], str(end["key"]), len(seen) + 1, start=str(p["path"][0]["key"]),
                                path=[{x: n.get(x) for x in ("label", "key", "show", "via")} for n in p["path"]],
                                evidence=[e["chunk"] for e in p["evidence"]])
            if "orgs" in end:   # 권고에서 끝난 길: 받은 기관
                seen[k].data["orgs"] = end["orgs"]
        else:
            c = seen[k]
            c.evidence += [e["chunk"] for e in p["evidence"] if e["chunk"] not in c.evidence]
            c.data["paths"] = c.data.get("paths", 1) + 1
    return BranchResult(branch, list(seen.values()))


def from_similar(rows: list[dict], start: str | None = None) -> BranchResult:
    """similar.adamic_adar() 등의 결과."""
    return BranchResult("similar", [Candidate("similar", "Incident", r["incident"], i + 1, r["score"], start=start,
                                              data={"title": r["title"], "date": r["date"], "shared": r["shared"]})
                                    for i, r in enumerate(rows)])


def from_aggregate(agg: dict, dims: tuple[str, ...] | None = None) -> BranchResult:
    """aggregate.aggregate()의 결과. 묶음 하나가 Candidate 하나. 근거는 원인 유형 묶음의 원인 청크."""
    out: list[Candidate] = []
    for dim, g in agg["by"].items():
        if dims and dim not in dims:
            continue
        for grp in g["groups"]:
            out.append(Candidate("aggregate", "group", f"{dim}={grp['value']}", len(out) + 1, float(grp["count"]),
                                 evidence=[c["chunk"] for c in grp.get("causes", []) if c.get("chunk")],
                                 data={"dim": dim, "value": grp["value"], "count": grp["count"],
                                       "incidents": grp["incidents"], "examples": grp.get("examples", []),
                                       "causes": len(grp.get("causes", []))}))
    notes = [f"대상 사고 {len(agg['incidents'])}건, 보고서 {len(agg['reports'])}건"]
    return BranchResult("aggregate", out, notes)


# --- 가지 6: 여러 가지 합치기 ---

def merge(results: list[BranchResult], rrf_k: int = RRF_K) -> dict:
    """후보는 (kind, key)로, 원문은 청크 ID로 한 번만 남긴다. 점수는 가지별 순위의 RRF 합.

    돌려주는 것
    - candidates: RRF 순으로 정렬한 후보. via는 그 후보를 낸 가지 목록.
    - chunks: 청크 ID → 그 청크를 근거로 든 (가지, 후보 키) 목록. 답 쓰기에 원문을 한 번씩만 싣는 데 쓴다.
    - notes: 가지별 설명.
    """
    merged: dict[tuple[str, str], dict] = {}
    chunks: dict[str, list[dict]] = {}
    for res in results:
        for c in res.candidates:
            k = (c.kind, c.key)
            m = merged.setdefault(k, {"kind": c.kind, "key": c.key, "rrf": 0.0, "via": [], "items": []})
            m["rrf"] += 1 / (rrf_k + c.rank)
            if c.branch not in m["via"]:
                m["via"].append(c.branch)
            m["items"].append(c.to_dict())
            for ch in c.evidence:
                src = {"branch": c.branch, "kind": c.kind, "key": c.key}
                if src not in chunks.setdefault(ch, []):
                    chunks[ch].append(src)
    ranked = sorted(merged.values(), key=lambda m: -m["rrf"])
    for i, m in enumerate(ranked):
        m["rank"] = i + 1
        m["rrf"] = round(m["rrf"], 6)
    return {"candidates": ranked, "chunks": chunks,
            "notes": {r.branch: r.notes for r in results if r.notes}}
