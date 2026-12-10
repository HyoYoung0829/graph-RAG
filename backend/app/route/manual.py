"""7단계: 질문마다 가지를 손으로 지정해 돌린다. 자동 라우팅을 붙이기 전에 가지마다 얼마나 답하는지 본다.

손으로 정하는 것은 가지(와 메타패스 종류)뿐이다. 가지의 입력은 자동으로 채운다.
- 출발 사고: 질문 글(사용자 상황 + 앞 질문 + 질문)에서 link.py가 찾은 후보 사고 1순위. 글이 날짜를 가리키는데
  그 사고가 기준일에 그래프에 없으면(target_missing) 출발 사고 없이 "대상 사고 없음"을 근거에 적는다.
- 집합(가지 3·4): Text2Cypher 두 단계 방식(slots-v1)이 질문과 앞 질문으로 정한 보고서·권고 집합.
- 장소(가지 3 담당자): link.py가 찾은 장소.
그래서 틀린 답이 나오면 가지 선택 문제인지, 가지 입력(출발 사고·집합) 문제인지, 답 쓰기 문제인지 나눠 볼 수 있다.

가지 배정은 docs/research/routing_design.md의 "최종 질문 21개 대응" 표를 따른다. "알 수 없다"가 정답인 질문은
문서 검색(가지 5)으로 보낸다(검증 에이전트는 8단계).

비교 대상은 같은 문서(실제 + 합성 v0 + v1)에 대한 벡터 검색(vector_all)이다. 답 쓰기 프롬프트(answer-v2)와
모델은 기준선과 같다. 기준일 뒤에 공개된 보고서와 기준일 뒤에 작성된 사내 문서는 어느 방식도 보지 않는다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.route.manual [--methods vector_all,graph_manual] [--only s1-6]
출력: evaluation/results/answers_final_{프롬프트 버전}_route-manual_{날짜}.jsonl (기준선 채점기 score.py와 같은 모양)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from ..answer import prompt as P
from ..graph.meta import published_dates
from ..answer.evaluate import CONTEXT, DIALOGUE, FINAL, OUT, Retriever, _call as answer_call, _evidence
from ..answer.generate import generator
from ..graph_search import link as lk
from ..graph_search.aggregate import aggregate
from ..graph_search.metapath import expand
from ..graph_search.result import BranchResult, from_aggregate, from_hits, from_paths, from_similar, merge
from ..graph_search.similar import similar_to_features, similar_to_incident
from ..graph_search.temporal import rec_status, responsible
from ..ingest.stages.load import driver
from ..ingest.stages.chunk import embed_text
from ..retrieval.evaluate import CANDIDATES, K, _queries
from ..retrieval.hybrid import rrf
from ..retrieval.keyword import KeywordIndex, place_names
from ..retrieval.vector import VectorSearch
from ..text2cypher.gold import ids_in
from ..text2cypher.run import build_user as t2c_user, execute
from ..text2cypher.schema import GLOSSARY, value_lists
from ..verify.check import VERIFY_VERSION, verify_and_revise
from .dialogue import DIALOGUE_VERSION, Gate
from ..text2cypher.slots import CARRY_VERSION as T2C_VERSION, SLOT_ROWS, SYSTEM as T2C_SYSTEM, build_cypher, carry_view, \
    catalog, check_and_retry, inherit_basis, run_subsets, subset_notes, unmatched, unmatched_note

ALL_SOURCES = ("real", "synthetic-v0", "synthetic-v1")
# v2: 출발 사고 동점 풀기(link-v2), T2C 해석·기간 검사(slots-v3), 점검 범위 표시.
# v3: 대화에서 앞 질문의 T2C 조건을 넘기고 기간 기준을 이어받음(slots-v4).
# v4: 모르는 이름이면 조회 안 함, 조회 실패·잘림 표시, 원인 종류 전달(검사 B).
# v5: 날짜·보고서 번호로 출발 사고 고정(link-v3), 짚은 사고 기준 비슷한 사고, 권고 경로를 권고에서 끝냄, 다른 사고 조각 표시(검사 C).
# v6: 상대 날짜(작년 8월)·보고서 번호가 가리킨 사고가 기준일에 없으면 대신하지 않음(link-v4), 번호로 짚은 보고서 조각·번호를
#     근거에 싣기, 상태를 정한 점검표 조각을 근거 K개 안에 남기기, 그래프 결과 잘림 표시 (docs/research/chatbot_fix_2026-12-07.md)
# v7: 사고를 특정하지 않고 사내 계획 이름·문서 번호로 물은 권고는 사내 문서에서 권고로 거슬러 출발(link-v5, vd-12·ns-01~03),
#     상태를 정한 점검표를 앞당길 때 그 앞 작업 일지 조각도 남기기(vd-15) (docs/research/routing_doc_anchor.md)
# v8(2026-12-08): 권고별 근거 자리 나누기(spread_recs), 점검표 미흡 행 우선(keep_deciding), 두 번째 사고 찾기(link.split_other·companion, vd-09).
# v9(2026-12-08 밤): 사내 문서 제목만 든 조각을 근거에서 뺌(drop_titles, vd-12·14).
# v11(2026-12-10): 그래프 가지에 문서 검색(가중 RRF)을 바탕으로 함께(branch_plan), 약한 출발점은 문서 검색으로(vector_seed).
ROUTE_VERSION = "route-manual-v11"
VSEED_K = 5   # 출발 사고를 문서 검색으로 정할 때 보는 상위 조각 수

# 질문 → 가지. 가지 이름: vector, metapath:<종류>, similar, aggregate, recs_t2c(가지 3, Text2Cypher 집합의 권고 상태),
# recs_seed(가지 3, 출발 사고 보고서의 권고 상태), responsible(가지 3, 장소의 그날 담당자)
ROUTES: dict[str, list[str]] = {
    "s1-1": ["vector"], "s1-2": ["vector"], "s1-3": ["vector"], "s1-7": ["vector"], "s3-3": ["vector"],
    "s1-4": ["similar"],
    "s1-5": ["aggregate"],
    "s1-6": ["responsible"],
    "s1-8": ["vector"], "s2-1": ["vector"], "s2-2": ["vector"], "s2-5": ["vector"],
    "s2-3": ["vector", "recs_t2c"],
    "s2-4": ["aggregate"],
    "s2-6": ["metapath:causes", "metapath:recs"],
    "s2-7": ["vector", "recs_seed"], "s2-8": ["vector", "recs_seed"],
    "s3-1": ["aggregate"], "s3-2": ["aggregate"],
    "s3-4": ["recs_t2c"], "s3-5": ["recs_t2c"],
}
MAX_FACTS_CHARS = 12000   # 2026-12-08: 6000 → 12000. 작은 집합은 사고마다 원인·권고를 싣는다(DETAIL_MAX)
DROP_NOTES = ("places에서", "lines에서", "rec_orgs에서", "report_nos에서", "사고 종류")   # clean()이 값을 버린 메모. 근거 메모에 싣는다
AUTO_ROUTES = OUT / "route_auto-v2_final.jsonl"   # auto.py --set final의 결과. 라우터를 다시 부르지 않고 고정한 선택을 쓴다


def auto_routes() -> dict[str, list[str]]:
    return {x["id"]: x["pred"] for x in map(json.loads, AUTO_ROUTES.read_text(encoding="utf-8").splitlines()) if x}


class Runner:
    def __init__(self, drv, ret: Retriever) -> None:
        self.drv, self.ret = drv, ret
        self._search_index = None
        self._search_lock = threading.Lock()
        self.vec = VectorSearch(drv, ret.vec.embedder, sources=ALL_SOURCES)
        self.cat = lk.catalog(drv)
        self.t2c_system = T2C_SYSTEM + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
        self.t2c_cat = catalog(drv)
        self.t2c_gen = generator()
        with drv.session() as s:
            self.internal = {r["id"]: r for r in s.run(
                """MATCH (d:InternalDoc)-[:HAS_CHUNK]->(c:Chunk)
                   RETURN c.chunk_id AS id, c.text AS text, d.doc_no AS doc_no, d.date AS date, d.title AS title,
                          d.kind AS kind, d.source AS source, d.doc_id AS doc_id, c.order AS ord""").data()}
            self.doc_chunks: dict[str, list[str]] = {}
            for r in sorted(self.internal.values(), key=lambda r: (r["doc_id"] or "", r["ord"] or 0)):
                self.doc_chunks.setdefault(r["doc_id"], []).append(r["id"])
            self.reports = {r["rep"]: r for r in s.run(
                "MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS rep, i.incident_id AS inc, "
                "r.report_kind AS kind, r.report_no AS no, r.published_date AS pub, r.title AS title").data()}
            self.report_incident = {k: r["inc"] for k, r in self.reports.items()}
            self.report_no = {k: r["no"] for k, r in self.reports.items() if r["no"]}

    def hybrid_search(self, query: str, k: int, exclude: frozenset[str]):
        """실제·합성 문서에서 기준일을 적용해 BM25와 벡터를 가중 결합한다."""
        if k < 1:
            return []
        with self._search_lock:
            if self._search_index is None:
                chunks = self.ret._chunks
                internal = [x for x in self.internal.values() if x["source"] in ALL_SOURCES]
                ids = [c.chunk_id for c in chunks] + [x["id"] for x in internal]
                texts = [embed_text(c, self.ret.titles[self.ret.owner[c.chunk_id]]) for c in chunks]
                texts += [f"{x['title']} ({x['doc_no'] or ''}, {x['date'] or ''})\n{x['text']}" for x in internal]
                self._search_index = KeywordIndex(ids, texts, place_names(list(self.ret.titles.values())))
            bm = self._search_index.search(query, CANDIDATES, exclude)
        vec = self.vec.search(query, CANDIDATES, exclude)
        return rrf(bm, vec, k=k, weights=(0.5, 1.0))

    # --- 가지 입력 ---
    def seed(self, text: str, as_of: str) -> tuple[lk.Linked, list[dict], bool]:
        linked = lk.link(text, self.cat, as_of)
        cands = lk.candidate_incidents(self.drv, linked, as_of)
        missing = lk.target_missing(linked, cands)
        cands = lk.break_ties(self.drv, cands, text, self.vec.embedder, as_of)
        return linked, cands, missing

    def year_starts(self, question: str, as_of: str) -> list[str]:
        """질문이 연도를 붙인 사고 여럿을 나열하면("2016년 영동선 … 탈선과 2023년 경부선 … 탈선") 연도마다 잘라 따로 찾는다.

        2026-12-09(확인용 nag-02): 통째로 찾으면 장소가 같은 다른 해 사고(2016년 신탄진~매포 화물)까지 같은 점수로 묶여
        첫 사고 하나만 출발점이 됐다. 조각마다 그 해에 일어나고 장소가 맞은 1순위 후보만 쓴다. 기간("2010년부터 2016년까지")은 뺀다.
        """
        if RANGE.search(question):
            return []
        marks = list(YEAR.finditer(question))
        if len(marks) < 2:
            return []
        out = []
        for m, nxt in zip(marks, marks[1:] + [None]):
            seg = question[m.start(): nxt.start() if nxt else len(question)]
            _, cands, missing = self.seed(seg, as_of)
            hit = next((c for c in cands[:3] if not missing and c.get("places") and str(c.get("date", "")).startswith(m.group(1))), None)
            if hit and hit["incident"] not in out:
                out.append(hit["incident"])
        return out if len(out) > 1 else []

    def anchor(self, linked: lk.Linked, cands: list[dict], missing: bool, query: str | None,
               as_of: str) -> tuple[dict | None, list[str]]:
        """권고 가지의 사내 문서 출발점(link-v5) → (출발점, 근거 메모).

        1. 글에 사내 문서 번호가 있으면 그 문서(기준일까지 작성된 것)에서 출발한다. 사고 후보보다 앞선다.
        2. 없으면, 사고 후보가 날짜·보고서 번호·장소로 잡히지 않았을 때(기관·종류만 맞음, 또는 후보 없음)만 질문과 가장 가까운
           사내 문서를 찾는다(link.pick_doc의 문턱). 글이 날짜로 기준일에 없는 사고를 가리키면(missing) 찾지 않는다.
        """
        notes = []
        if linked.doc_nos:
            a = lk.doc_anchor(self.drv, as_of, doc_nos=linked.doc_nos)
            found = {d["doc_no"] for d in a["docs"]} if a else set()
            notes = [f"질문의 사내 문서 번호 {no}는 기준일({as_of})까지 작성된 사내 문서에서 권고로 이어지지 않는다"
                     for no in linked.doc_nos if no not in found]
            if a:
                return a, notes
        if missing or not query or (cands and lk.strong(cands[0])):
            return None, notes
        return lk.doc_anchor(self.drv, as_of, query=query, embed=self.vec.embedder), notes

    def report_check(self, linked: lk.Linked, as_of: str) -> tuple[list[str], list[str]]:
        """글에 적힌 공식 보고서 번호 → (기준일까지 공개된 보고서 ID, 근거 메모).

        번호에 맞는 보고서가 기준일까지 없으면 그렇다고 적는다. 그 번호를 다른 보고서로 대신하지 않게 하려는 메모다.
        공개 전 보고서의 제목·날짜는 적지 않는다(기준일 뒤 정보).
        """
        found, notes = [], []
        for no in linked.report_nos:
            rid = self.cat.report_nos.get(no)
            rep = self.reports.get(rid or "")
            if rep and rep["pub"] and rep["pub"] <= as_of:
                found.append(rid)
                notes.append(f"질문의 보고서 번호 {no} = 보고서 {rid} 「{rep['title']}」(공개일 {rep['pub']})")
            else:
                notes.append(f"질문의 보고서 번호 {no}는 기준일({as_of})까지 공개된 조사보고서에 없다. "
                             "다른 번호의 보고서는 이 보고서가 아니다")
        return found, notes

    def date_check(self, linked: lk.Linked, as_of: str) -> list[str]:
        """문서 검색 가지용: 글이 날짜·연월로 사고를 가리키는데 기준일까지 공개된 사고 중 맞는 것이 없으면 그렇다고 적는다.

        그래프 가지는 이때 "대상 사고 없음"을 낸다(target_missing). 문서 검색은 같은 장소의 다른 사고 조각을 그대로 가져오므로,
        답 쓰기가 그 사고로 대신하지 않게 메모를 붙인다(vd-03). 사고 이름·장소는 글에 있는 것만 적는다.
        """
        if not (linked.dates or linked.months or linked.pub_months):
            return []
        dateless = lk.Linked(**{**linked.__dict__, "report_nos": []})
        if not lk.target_missing(dateless, lk.candidate_incidents(self.drv, dateless, as_of)):
            return []
        when = ", ".join([*linked.dates, *(f"{m} 발생" for m in linked.months), *(f"{m} 공개" for m in linked.pub_months)])
        where = ", ".join(linked.places)
        return [f"질문이 가리킨 사고({when}{' · ' + where if where else ''})는 기준일({as_of})까지 조사보고서가 공개된 "
                "사고 중에 없다. 날짜가 다른 사고의 보고서는 이 사고가 아니다"]

    def report_hits(self, query: str, reports: list[str], k: int, exclude: frozenset[str]):
        """질문이 번호로 짚은 보고서 안에서만 질문과 가까운 조각 k개(보고서마다 나눠). 벡터 색인은 번호를 못 찾는다
        (4단계 표기형 질문 1/8: 번호가 머리글에만 있음). 그 보고서의 조각끼리만 비교하므로 다른 보고서는 끼지 않는다."""
        from ..retrieval.keyword import Hit
        if not reports or k < 1:
            return []
        qv = self.vec.embedder([query], "query")[0]
        each = max(1, k // len(reports))
        hits = []
        with self.drv.session() as s:
            for rid in reports:
                ids = [c.chunk_id for c in self.ret.by_board.get(rid, ()) if c.chunk_id not in exclude]
                rows = s.run("""MATCH (c:Chunk) WHERE c.chunk_id IN $ids
                                RETURN c.chunk_id AS id, vector.similarity.cosine(c.embedding, $qv) AS score
                                ORDER BY score DESC LIMIT $k""", ids=ids, qv=qv, k=each).data()
                hits += [Hit(r["id"], r["score"], len(hits) + i + 1) for i, r in enumerate(rows)]
        return hits[:k]

    def t2c(self, item: dict) -> dict:
        """Text2Cypher 조건 → 집합. status: ok | unmatched(이름이 값 목록에 없어 조회 안 함) | error | blocked | 형식 깨짐."""
        r = check_and_retry(self.t2c_gen, self.t2c_system, t2c_user(item), self.t2c_cat)
        if not r["cond"]:
            return {"status": "형식 깨짐", "rows": [], "conditions": None, "notes": [], "error": "조건 응답 형식이 깨짐"}
        r["cond"], carried = inherit_basis(item.get("previous_conditions"), r["cond"], item["question"])
        if carried:
            r["notes"] = r["notes"] + [carried]
        base = {"conditions": r["cond"], "notes": r["notes"], "t2c_retried": r["retried"], "t2c_mismatch": r["mismatch"]}
        miss = unmatched(r["raw"], r["cond"])
        if miss:
            return {"status": "unmatched", "rows": [], "error": unmatched_note(miss), "truncated": False, **base}
        out = {**execute(self.drv, *build_cypher(r["cond"], item.get("as_of")), max_rows=SLOT_ROWS), **base}
        if r["cond"].get("subsets"):   # 한 질문의 둘째 수는 첫째 결과에서 옮기지 않고 따로 센다(slots-v6)
            out["subsets"] = run_subsets(self.drv, r["cond"], item.get("as_of"), SLOT_ROWS)
        return out

    def future_chunks(self, as_of: str) -> set[str]:
        """기준일에 볼 수 없는 사내 문서 조각. 날짜가 없는 문서도 볼 수 없다고 본다."""
        return {cid for cid, r in self.internal.items() if not r["date"] or r["date"] > as_of}

    def visible(self, chunk_id: str, as_of: str, published: dict) -> bool:
        """근거로 넘기기 전 마지막 검사: 날짜가 있고 기준일 이하인 자료의 조각만(같은 날 포함). 모든 가지에 같이 건다."""
        if chunk_id in self.internal:
            d = self.internal[chunk_id]["date"]
        elif chunk_id in self.ret.owner:
            d = published.get(self.ret.owner[chunk_id])
        else:
            return False
        return bool(d) and d <= as_of

    def hidden(self, row: dict) -> frozenset[str]:
        """기준일에 볼 수 없는 조각(공개 전 보고서·기준일 뒤 사내 문서)."""
        return frozenset({c.chunk_id for b in row["unavailable_board_ids"] for c in self.ret.by_board.get(b, ())}
                         | self.future_chunks(row["as_of"]))

    def vector_seed(self, query: str, row: dict, k: int = VSEED_K) -> dict | None:
        """글로 출발 사고를 못 잡았을 때(장소·날짜·보고서 번호·문서 번호 없음) 문서 검색 상위 조각이 가리키는 사고에서 출발한다.

        2026-12-09(확인용 xmh-05): "철도공단이 2025년 말에 낸 차축발열검지장치 재정비 결과 점검표"는 장소·날짜가 없어 글 맞추기가
        기관·종류만 맞은 엉뚱한 사고(의왕·천안·인천)를 출발점으로 삼았다. 문서 검색은 그 점검표를 1위로 찾았다. 그래프 검색이
        문서 검색보다 못한 출발점을 쓰지 않게, 상위 k개 조각이 가리키는 사고(보고서 조각은 그 사고, 사내 문서 조각은 그 문서가
        이어진 권고의 사고)를 세어 가장 많이 가리킨 사고에서 출발한다. 사내 문서가 가리켰으면 그 문서를 출발 문서(anchor)로 쓴다.
        """
        as_of = row["as_of"]
        hits = self.vec.search(query, k, self.hidden(row))
        votes: dict[str, float] = {}
        docs: dict[str, list[str]] = {}   # 사고 → 그 사고를 가리킨 사내 문서 번호
        for i, h in enumerate(hits):
            w = 1 / (1 + i)   # 위 조각일수록 크게
            d = self.internal.get(h.chunk_id)
            if d and d["doc_no"]:
                a = lk.doc_anchor(self.drv, as_of, doc_nos=[d["doc_no"]])
                incs = a["incidents"] if a else []
                for inc in incs:
                    votes[inc] = votes.get(inc, 0) + w / len(incs)
                    if d["doc_no"] not in docs.setdefault(inc, []):
                        docs[inc].append(d["doc_no"])
            elif inc := self.report_incident.get(self.ret.owner.get(h.chunk_id, "")):
                votes[inc] = votes.get(inc, 0) + w
        if not votes:
            return None
        top = max(votes, key=votes.get)
        anchor = lk.doc_anchor(self.drv, as_of, doc_nos=docs[top]) if docs.get(top) else None
        return {"incidents": [top], "anchor": anchor, "docs": docs.get(top, [])}

    # --- 가지 실행 ---
    def run_branch(self, name: str, row: dict, query: str, item: dict, k: int) -> tuple[BranchResult, dict]:
        as_of = row["as_of"]
        trace: dict = {"branch": name}
        if name == "vector":
            hidden = self.hidden(row)
            # 질문이 공식 보고서 번호를 적었으면 그 보고서 안의 가까운 조각을 앞에 둔다(절반까지). 나머지는 가중 RRF 검색.
            linked = lk.link(query, self.cat, as_of)
            named, notes = self.report_check(linked, as_of)
            notes += self.date_check(linked, as_of)
            first = [h for h in self.report_hits(query, named, k // 2, hidden) if h.chunk_id not in hidden]
            rest = self.hybrid_search(query, k - len(first), hidden | {h.chunk_id for h in first})
            hits = [replace(h, rank=i + 1) for i, h in enumerate(first + rest)]
            if named:   # 번호로 짚은 보고서의 사고가 출발 사고다(다른 사고 조각 표시에 쓴다)
                trace.update(seeds=list(dict.fromkeys(self.report_incident[r] for r in named)), missing=False,
                             by_report=True)
            res = from_hits(hits, "vector")
            res.notes = notes
            return res, trace
        if name in ("similar", "responsible") or name.startswith("metapath") or name == "recs_seed":
            other = None
            if name.startswith("metapath"):   # "그거랑 구분해서": 두 번째 사고를 가리킨 문장은 출발 사고 찾기에서 뺀다(v2)
                query_main, other = lk.split_other(query)
            linked, cands, missing = self.seed(query_main if other else query, as_of)
            # 보고서 번호를 여럿 적었으면 번호로 짚힌 사고 모두에서 출발한다(rn-04: 두 보고서 비교에서 하나만 봄)
            by_report = [c["incident"] for c in cands if c.get("reports")] if not missing else []
            trace.update(linked={k2: v for k2, v in linked.__dict__.items() if v}, missing=missing,
                         seeds=by_report if len(by_report) > 1 else [c["incident"] for c in cands[:3]],
                         **({"by_report": True} if len(by_report) > 1 else {}))
            report_notes = self.report_check(linked, as_of)[1]
            # 글로 잡은 출발 사고가 약하면(장소·날짜·번호 없음) 문서 검색 상위 조각이 가리킨 사고·문서를 출발점으로 쓴다(route-v5)
            weak = (not missing and not linked.doc_nos and not by_report and not (cands and lk.strong(cands[0]))
                    and (name.startswith("metapath") or name == "recs_seed"))
            vs = self.vector_seed(query, row) if weak else None
            if name == "similar":
                if not missing and lk.pinned(cands[0] if cands else None):
                    # 글이 날짜·보고서 번호로 그래프에 있는 사고를 짚었다: 그 사고의 속성(차량·원인 유형 포함)으로 찾고 그 사고는 뺀다.
                    # 장소만 맞은 후보는 쓰지 않는다. "용산역에서 탈선이 났다"는 새 사고일 수 있고, 옛 사고를 출발점으로 삼으면
                    # 가장 비슷한 그 옛 사고가 결과에서 빠진다.
                    start = cands[0]["incident"]
                    res = from_similar(similar_to_incident(self.drv, start, as_of=as_of, k=5), start=start)
                    res.notes.append(f"출발 사고 {start}({cands[0]['date']} {cands[0]['title']})와 속성을 함께 가진 "
                                     "다른 사고를 찾았다(출발 사고 제외)")
                    res.notes += report_notes
                    return res, trace
                types = linked.accident_types
                res = from_similar(similar_to_features(self.drv, linked.places, types, linked.freight,
                                                       lines=linked.lines, as_of=as_of, k=5))
                res.notes.append(f"질문에서 찾은 속성: 장소 {linked.places}, 종류 {types}, 화물 {linked.freight}")
                if missing:
                    res.notes.append("질문의 사고는 기준일에 조사보고서가 없어 그래프에 없다. 비슷한 과거 사고만 찾았다")
                res.notes += report_notes
                return res, trace
            if name == "responsible":
                return responsible(self.drv, linked.places, as_of=as_of), trace
            if name == "recs_seed":
                anchor, doc_notes = self.anchor(linked, cands, missing, query, as_of)
                if not anchor and vs and vs["anchor"]:
                    anchor = {**vs["anchor"], "how": "vector"}
                if anchor:   # 사고 대신 사내 문서(번호·가장 가까운 계획)에서 권고로 거슬러 올라간다(link-v5)
                    trace.update(seeds=anchor["incidents"], recs=anchor["recs"], anchor=anchor, missing=False)
                    trace.pop("by_report", None)
                    res = rec_status(self.drv, recs=anchor["recs"], as_of=as_of)
                    res.notes = [lk.anchor_note(anchor)] + doc_notes + res.notes + report_notes
                    return res, trace
                report_notes = doc_notes + report_notes
            if missing or not (cands or vs):
                return BranchResult(name, [], ["질문의 사고는 기준일에 그래프에 없다(대상 사고 없음)"] + report_notes), trace
            if vs:
                start = vs["incidents"]
                trace.update(seeds=start, vector_seed=True)
                report_notes = report_notes + [f"질문에 장소·날짜·보고서 번호가 없어 문서 검색 상위 조각이 가장 많이 가리킨 사고 "
                                               f"{start[0]}에서 출발했다" + (f"(사내 문서 {', '.join(vs['docs'])})" if vs["docs"] else "")]
            else:
                start = by_report if len(by_report) > 1 else (self.year_starts(item.get("question") or "", as_of)
                                                              or starts(cands, query))
                if len(start) > 1:   # 2026-12-09(nag-02): 연도별로 짚은 둘째 사고가 "다른 사고"로 표시됐다. 실제 출발 사고를 남긴다
                    trace.update(seeds=list(start), multi=True)
            if name == "recs_seed":
                recs = sorted({p["path"][2]["key"] for p in expand(self.drv, start, "recs", as_of)})
                trace["recs"] = recs
                res = rec_status(self.drv, recs=recs or ["-"], as_of=as_of)
            else:
                comp = lk.companion(self.drv, other, start[0], as_of, self.cat) if len(start) == 1 else None
                if comp:   # "그거랑 구분해서": 두 번째 사고도 같은 경로로 따라간다(vd-09)
                    start = start + [comp["incident"]]
                    trace["companion"] = comp["incident"]
                res = from_paths(expand(self.drv, start, name.split(":")[1], as_of))
                if name in ("metapath:recs", "metapath:rec_causes"):
                    # 2026-12-09(확인용 nag-02): 경로 줄에는 권고가 겨냥한 원인이 주원인인지 없어 "주원인에 직접 연결된 권고"를
                    # 잘못 셌다. 출발 사고마다 원인 번호와 권고별 연결 원인을 한 줄로 더한다(집계 가지와 같은 줄).
                    reps = [k for k, v in self.reports.items() if v["inc"] in start and (v["pub"] or "9999") <= as_of]
                    if reps and not any(c.kind == "Incident" for c in res.candidates):
                        res.candidates += incident_details(self.drv, reps)
                        res.notes.append("출발 사고마다 원인(주원인·기여요인)과 권고별로 조사보고서가 연결한 원인을 한 줄씩 더했다. "
                                         "권고가 어느 원인을 겨냥했는지는 이 줄의 [연결 원인]을 따른다")
                if comp:
                    res.notes.append(f"질문이 구분해 달라고 한 다른 사고 {comp['incident']}({comp['date']} {comp['title']})도 "
                                     f"함께 따라갔다. 출발 사고 {start[0]}와 섞지 않는다")
            res.notes += report_notes
            return res, trace
        if name == "recs_t2c":
            linked = lk.Linked(doc_nos=list(dict.fromkeys(lk.DOC_NO.findall(query))))
            if linked.doc_nos:   # 질문이 사내 문서 번호로 계획을 짚었으면 조건으로 집합을 만들지 않고 그 문서의 권고를 본다
                anchor, doc_notes = self.anchor(linked, [], False, None, as_of)
                if anchor:
                    trace.update(seeds=anchor["incidents"], recs=anchor["recs"], anchor=anchor, missing=False)
                    res = rec_status(self.drv, recs=anchor["recs"], as_of=as_of)
                    res.notes = [lk.anchor_note(anchor)] + doc_notes + res.notes
                    return res, trace
        if name in ("aggregate", "recs_t2c"):
            t = self.t2c(item)
            cond = t.get("conditions") or {}
            trace.update(t2c_status=t["status"], conditions=cond, rows=len(t["rows"]))
            target = cond.get("target", "reports")
            out_name = "aggregate" if name == "aggregate" else "temporal"
            notes = [f"집합 조건(Text2Cypher): {cond.get('interpretation', '')}"] if cond else ["집합 조건을 정하지 못함"]
            notes += [n for n in t.get("notes", []) if n.startswith(("앞 질문과 같은 기간", *DROP_NOTES))]
            if t["status"] == "unmatched":   # 조건을 빼고 전체를 세지 않는다
                return BranchResult(out_name, [], notes + [t["error"]]), trace
            if t["status"] != "ok":   # "조건에 맞는 것 없음"과 다르다. 답 쓰기가 "없다"고 단정하지 않게 적는다
                return BranchResult(out_name, [], notes + [f"조회 실패({t['status']}): {t.get('error', '')}. "
                                                          "이 가지로는 건수·목록을 알 수 없다"]), trace
            if t.get("truncated"):
                notes.append(f"결과 일부만: 조회 결과가 {SLOT_ROWS}행에서 끊겨 집합이 전체가 아닐 수 있다")
            if cond.get("date_from") or cond.get("date_to"):   # 건수의 기준을 답 쓰기·검증이 알 수 있게 적는다(verify-v2에서 더함)
                basis = {"accident": "사고 발생일", "published": "보고서 공개일"}.get(cond.get("date_basis"), "기준 미정")
                notes.append(f"건수·기간 기준: {basis} {cond.get('date_from') or '처음'} ~ {cond.get('date_to') or '기준일'}")
            notes += subset_notes(t.get("subsets"), target, getattr(self, "drv", None))   # 둘째 수: 따로 조회한 집합(첫째 수를 옮겨 쓰지 않음)
            kw = [f"{k}={cond[k]}" for k in ("cause_keywords", "rec_keywords") if cond.get(k)] +                  [f"하위 집계 {sub['label']}: {sub['conditions'][k]}" for sub in t.get("subsets") or []
                  for k in ("cause_keywords", "rec_keywords") if (sub.get("conditions") or {}).get(k)]
            if kw:   # 2026-12-09(확인용 ngl-02·03): 낱말 조건은 후보다. 낱말이 들어 있어도 주제가 아닌 것, 다른 말로 쓴 것이 있다
                notes.append(f"낱말 조건({'; '.join(kw)})으로 고른 집합은 후보다. 각 권고·원인 글을 읽고 질문의 주제를 직접 다룬 것만 "
                             "골라 세고, 고른 기준을 답에 밝힌다. 후보 수를 그대로 답의 건수로 쓰지 않는다")
            if name == "aggregate":
                reports = sorted(ids_in(t["rows"], "reports"))
                trace["reports"] = reports
                if not reports:
                    return BranchResult("aggregate", [], notes + ["조건에 맞는 보고서 없음"]), trace
                # 원인 집계는 조건 칸의 원인 종류를 따른다(all이면 모든 종류, 기여요인이면 기여요인만, 그 밖에는 주원인. build_cypher와 같은 규칙)
                ck = cond.get("cause_kind")
                # 2026-12-09(확인용 ngl-01): 사고 집합(incidents)이어도 질문이 주원인을 말했으면 원인 유형 줄을 주원인으로 센다.
                # 예전에는 causes가 아닐 때 모든 종류를 세어 "주원인으로 가장 자주 지목된 문제"에 기여요인이 섞였다.
                kind = {"all": None, "기여요인": "기여요인"}.get(ck, "주원인") if (target == "causes" or ck in ("주원인", "기여요인")) else None
                # 2026-12-08: 원인을 물으면 원인 유형 묶음을 맨 앞에 둔다. 예전에는 사고 종류·노선 묶음 뒤에 있어
                # 사고 141건 집계에서 근거 글 길이 한도에 걸려 원인 유형이 통째로 잘렸다(유형별 평가 gl-01).
                dims = AGG_DIMS_CAUSES if target == "causes" else AGG_DIMS
                res = from_aggregate(aggregate(self.drv, reports=reports, as_of=as_of, cause_kind=kind, dims=dims))
                if target == "recs":   # 권고를 물으면 권고 하나하나(글·받은 기관·긴급)를 싣는다(ag-03·07)
                    recs = sorted(ids_in(t["rows"], "recs"))
                    trace["recs"] = recs
                    # 2026-12-09(확인용 ngl-03): 주제별로 따로 센 둘째 집합의 권고도 글을 싣는다. 번호만 있으면 대표 사례를 못 댔다
                    sub_recs = sorted({x for sub in t.get("subsets") or [] if sub.get("status") == "ok"
                                       for x in ids_in(sub["rows"], "recs")} - set(recs))
                    trace["recs"] = recs
                    res.candidates = rec_list(self.drv, recs + sub_recs[:SUB_RECS]) + res.candidates
                    notes.append(f"조건에 맞는 권고 {len(recs)}건(권고 하나를 한 건으로 셈, 여러 기관이 함께 받아도 한 건)"
                                 + (". 하위 집계의 권고도 아래 목록에 함께 적었다(건수는 하위 집계 줄을 따른다)" if sub_recs else ""))
                if len({self.report_incident.get(r, r) for r in reports}) <= DETAIL_MAX:
                    res.candidates += incident_details(self.drv, reports)
                    notes.append("집합이 작아 사고마다 원인(주원인·기여요인, 유형)과 권고(긴급 여부, 받은 기관)를 아래에 모두 적었다. "
                                 "조건에 맞는 사고·권고를 고르거나 다시 셀 때는 이 목록을 따른다")
                if target == "causes":
                    # 2026-12-09(gl-02): "전체 조사 사례"를 물었는데 원인이 있는 보고서 수(111)를 전체(142)로 답했다.
                    # 같은 조건에서 원인을 따지지 않은 사고 수를 함께 적는다.
                    allc = execute(self.drv, *build_cypher({**cond, "target": "incidents", "cause_kind": None},
                                                          item.get("as_of")), max_rows=SLOT_ROWS)
                    if allc.get("status") == "ok":
                        n_all = len(ids_in(allc["rows"], "incidents"))
                        n_hit = len({self.report_incident.get(r, r) for r in reports})
                        notes.append(f"같은 조건의 전체 사고는 {n_all}건이고, 그중 이 종류의 원인이 기록된 사고가 {n_hit}건이다. "
                                     "'전체 사례'의 수를 물으면 전체 사고 수를 쓴다")
                if target != "causes" and kind:
                    notes.append(f"원인 유형 줄은 {kind}만 셌다")
                if target == "causes" and kind is None:
                    notes.append("원인은 주원인과 기여요인을 함께 셌다")
                elif target == "causes":
                    notes.append(f"원인은 {kind}만 셌다")
                res.notes = notes + [f"집계 기준: 보고서 {len(reports)}건"] + res.notes
                return res, trace
            recs = sorted(ids_in(t["rows"], "recs"))
            reports = sorted(ids_in(t["rows"], "reports"))
            trace.update(recs=recs, reports=reports)
            if not recs and not reports:
                return BranchResult("temporal", [], notes + ["조건에 맞는 권고 없음"]), trace
            res = rec_status(self.drv, recs=recs or None, reports=None if recs else reports, as_of=as_of)
            res.notes = notes + res.notes
            return res, trace
        raise ValueError(name)

    # --- 근거로 옮기기 ---
    def chunk_evidence(self, ids: list[str], published: dict) -> list[P.Evidence]:
        real = [c for c in ids if c in self.ret.by_id]
        ev = {e.chunk_id: replace(e, report_no=self.report_no.get(e.board_id, "")) for e in _evidence(self.ret, real, published)}
        # 2026-12-08: 사내 문서는 짧다(평균 1~2천 자). 조각 하나만 실으면 점검표의 측정값·시험 횟수가 다른 조각에 있어 빠졌다
        # (유형별 평가 mh-05·mh-08·mh-02). 문서가 DOC_WHOLE 글자 이하면 그 문서 전체를 한 근거로 싣는다.
        seen_docs: set[str] = set()
        for c in ids:
            if c in self.internal:
                r = self.internal[c]
                key = r.get("doc_id") or c
                if key in seen_docs:
                    continue
                seen_docs.add(key)
                whole = [self.internal[x]["text"] for x in getattr(self, "doc_chunks", {}).get(key, [])]
                text = "\n".join(whole) if whole and sum(map(len, whole)) <= DOC_WHOLE else r["text"]
                ev[c] = P.Evidence(c, r["doc_no"] or "사내 문서", f"사내 문서(합성 자료) {r['title']}", r["date"] or "",
                                   "", f"{r['kind']} 문서" + (" 전체" if text is not r["text"] else ""), text)
        return [ev[c] for c in ids if c in ev]


YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})년")
RANGE = re.compile(r"(?<!\d)(?:19|20)\d{2}년\s*(?:부터|~|-|에서|이후|까지)")
MANY = re.compile(r"각각|두 사고|세 사고|양쪽|어느 쪽|어느 사고|사례 중|하고\s|랑\s")


def starts(cands: list[dict], query: str, limit: int = 3) -> list[str]:
    """출발 사고. 질문이 사고 여럿을 짚으면 모두에서 출발한다(2026-12-08, 유형별 평가 ag-04·ag-10·mh-10).

    - 날짜로 짚힌 후보(pinned)가 서로 다른 날짜로 둘 이상이면 그 후보들 모두.
    - 날짜가 없어도 1순위와 점수가 같은 후보가 여럿이고 질문이 여럿을 묻는 말("각각", "어느 사고", "A하고 B")을 쓰면 그 후보들.
    전에는 첫 후보 하나에서만 출발해, 두 사고를 묻는 질문에서 둘째 사고의 권고가 근거에 없었다.
    """
    if not cands:
        return []
    pins = [c for c in cands if lk.pinned(c)]
    if len({c["date"] for c in pins}) > 1:
        return list(dict.fromkeys(c["incident"] for c in pins))[:limit]
    tied = [c for c in cands if c["score"] == cands[0]["score"]]
    if len(tied) > 1 and MANY.search(query):
        return [c["incident"] for c in tied][:limit]
    return [cands[0]["incident"]]


AGG_DIMS = ("accident_type", "operator", "line", "vehicle_class", "cause_type")
AGG_DIMS_CAUSES = ("cause_type", "accident_type", "operator", "line", "vehicle_class")
AGG_IDS = 12   # 묶음의 사고 ID는 이 수 이하일 때만 적는다(많으면 건수와 대표 사례만)

REC_LIST = """
MATCH (r:Report)-[:ISSUED]->(x:Recommendation) WHERE x.rec_id IN $recs
MATCH (r)-[:ABOUT]->(i:Incident)
OPTIONAL MATCH (x)-[:TO]->(o:Organization)
OPTIONAL MATCH (x)-[:EVIDENCE]->(ch:Chunk)
RETURN x.rec_id AS rec, x.urgent AS urgent, coalesce(x.short_name, left(x.text, 80)) AS name, left(x.text, 200) AS text,
       i.incident_id AS incident, i.accident_date AS date, i.title AS title, r.report_id AS report,
       collect(DISTINCT o.name) AS orgs, head(collect(ch.chunk_id)) AS chunk
ORDER BY date, rec"""


def rec_list(drv, recs: list[str]) -> list:
    """집계 가지가 권고를 물을 때: 권고마다 후보 하나(사고·받은 기관·긴급·내용). 근거는 권고의 원문 조각."""
    from ..graph_search.result import Candidate
    if not recs:
        return []
    with drv.session() as s:
        rows = s.run(REC_LIST, recs=recs).data()
    return [Candidate("aggregate", "Recommendation", r["rec"], n + 1, evidence=[r["chunk"]] if r["chunk"] else [],
                      start=r["report"], data={**r}) for n, r in enumerate(rows)]


SHARED_NAME = {"place": "장소", "line": "노선", "class": "차량 계열", "cause_type": "원인 유형", "type": "사고 종류"}


def shared_name(f: str) -> str:
    """'class:8500호대' → '차량 계열 8500호대'. 답 쓰기가 내부 접두어를 사실로 읽지 못했다(유형별 평가 mh-06)."""
    head, _, val = f.partition(":")
    return f"{SHARED_NAME[head]} {val}" if val and head in SHARED_NAME else ("화물열차" if f == "freight" else f)


DOC_WHOLE = 3500   # 사내 문서가 이 글자 수 이하면 문서 전체를 근거 하나로 싣는다
SUB_RECS = 30   # 둘째 집합 권고를 글과 함께 싣는 최대 수
DETAIL_MAX = 15   # 집계 집합의 사고가 이 수 이하면 사고마다 원인·권고를 싣는다

DETAIL = """
MATCH (r:Report)-[:ABOUT]->(i:Incident) WHERE r.report_id IN $reports
OPTIONAL MATCH (r)-[:FOUND_CAUSE]->(c:Cause)
OPTIONAL MATCH (c)-[:OF_TYPE]->(t:CauseType)
WITH r, i, c, collect(DISTINCT t.name) AS types
ORDER BY c.cause_id
WITH r, i, collect(CASE WHEN c IS NULL THEN NULL ELSE
       {id: c.cause_id, kind: c.kind, types: types, name: coalesce(c.short_name, left(c.text, 60))} END) AS causes
OPTIONAL MATCH (r)-[:ISSUED]->(x:Recommendation)
OPTIONAL MATCH (x)-[:TO]->(o:Organization)
OPTIONAL MATCH (x)-[:ADDRESSES]->(ac:Cause)
WITH r, i, causes, x, collect(DISTINCT o.name) AS orgs, collect(DISTINCT ac.cause_id) AS targets
ORDER BY x.rec_id
WITH r, i, causes, collect(CASE WHEN x IS NULL THEN NULL ELSE
       {urgent: x.urgent, orgs: orgs, targets: targets, name: coalesce(x.short_name, left(x.text, 70))} END) AS recs
RETURN i.incident_id AS incident, i.accident_date AS date, i.title AS title, i.operator AS operator,
       r.report_id AS report, causes, recs
ORDER BY date"""


def incident_details(drv, reports: list[str]) -> list:
    """집계 집합이 작을 때 사고마다 원인·권고 전부(2026-12-08, 유형별 평가 cn-03·04·06, gl-09·10).

    집계 줄만 있으면 "긴급권고가 없는 사고", "공단이 받은 권고", "기관별 원인 건수"를 답 모델이 확인할 수 없어 보류했다.
    """
    from ..graph_search.result import Candidate
    if not reports:
        return []
    with drv.session() as s:
        rows = s.run(DETAIL, reports=reports).data()
    return [Candidate("aggregate", "Incident", r["incident"], n + 1, start=r["report"], data=r) for n, r in enumerate(rows)]


def detail_line(d: dict) -> str:
    """사고 한 줄. 원인에 번호(원인1…)를 달고, 권고마다 조사보고서가 그 권고를 연결한 원인 번호를 적는다.

    2026-12-09(확인용 nag-02·ncn-03·04): "주원인에 직접 연결된 권고", "원인과 연결되지 않은 긴급권고"를 묻는데
    권고→원인 연결(ADDRESSES)이 결과에 없어 답 모델이 권고 글을 읽고 짐작하거나 보류했다.
    """
    num = {c["id"]: n for n, c in enumerate(d["causes"], 1)}
    causes = "; ".join(f"원인{n} ({c['kind']}·{'/'.join(c['types']) or '유형 없음'}) {c['name']}"
                       for n, c in enumerate(d["causes"], 1)) or "원인 기록 없음"

    def target(r) -> str:
        hit = sorted(num[t] for t in r.get("targets") or [] if t in num)
        if not hit:
            return " [연결된 원인 없음]"
        kinds = {d["causes"][h - 1]["kind"] for h in hit}
        return f" [연결 원인: {', '.join(f'원인{h}' for h in hit)} ({'·'.join(sorted(kinds))})]"

    recs = "; ".join(f"{'[긴급] ' if r['urgent'] is True else ''}→ {', '.join(r['orgs']) or '받은 기관 기록 없음'}: {r['name']}{target(r)}"
                     for r in d["recs"]) or "권고 없음"
    urgent = sum(r["urgent"] is True for r in d["recs"])
    return (f"- 사고 {d['incident']} {d['date']} {d['title']} [운영 {d['operator'] or '-'}] | 원인: {causes} | "
            f"권고 {len(d['recs'])}건(긴급 {urgent}건): {recs}")


CUT_MARK = "- (결과 일부만: 그래프 조회 결과가 길어 {}줄 중 {}줄만 실었다. 빠진 줄의 사고·권고는 이 결과로 알 수 없다)"


def facts(res: BranchResult, report_no: dict[str, str] | None = None) -> str:
    """가지 결과 중 원문 조각이 아닌 것(관계 경로, 건수, 상태, 담당자)을 근거 조각 하나로 적는다.

    report_no(보고서 ID → 공식 보고서 번호)를 주면 보고서 옆에 번호를 적는다. MAX_FACTS_CHARS를 넘으면 줄 단위로 자르고
    잘렸다는 줄을 끝에 단다(예전에는 글자 수로 말없이 잘랐다).
    """
    report_no = report_no or {}

    def no(rep) -> str:
        return f" 보고서 번호 {report_no[rep]}" if rep in report_no else ""

    lines = [f"- {n}" for n in res.notes]
    for c in res.candidates:
        d = c.data
        if c.branch == "aggregate" and c.kind == "Recommendation":
            lines.append(f"- 권고 {c.key}{' [긴급권고]' if d.get('urgent') is True else ''} → {', '.join(d['orgs']) or '받은 기관 기록 없음'} | "
                         f"사고 {d['date']} {d['title']} ({d['incident']}) | {d['name']}")
        elif c.branch == "aggregate" and c.kind == "Incident":
            lines.append(detail_line(d))
        elif c.branch == "aggregate":
            ids = f" ({', '.join(d['incidents'])})" if d["count"] <= AGG_IDS else ""
            ex = "; ".join(f"{e['date']} {e['title']}: {e['name']}" for e in d.get("examples") or [])
            name = {"cause_type": "원인 유형", "accident_type": "사고 종류", "operator": "운영기관", "line": "노선",
                    "vehicle_class": "차량 계열"}.get(d["dim"], d["dim"])
            # 2026-12-08: "이 유형의 원인 N개"를 함께 적었더니 답 모델이 사고 수 대신 원인 항목 수로 순위를 매겼다(gl-02). 사고 수만 적는다
            lines.append(f"- {name} = {d['value']}: 사고 {d['count']}건{ids}" + (f" | 대표 사례: {ex}" if ex else ""))
        elif c.branch == "similar":
            lines.append(f"- 비슷한 사고 {c.key} {d['date']} {d['title']} (점수 {c.score}, 공유: {', '.join(map(shared_name, d['shared']))})")
        elif c.branch == "temporal" and c.kind == "Recommendation":
            tl = " → ".join(f"{t['date']}{' [' + t['org'] + ']' if t.get('org') else ''} {t['kind']}{'(' + t['verdict'] + ')' if t['verdict'] else ''} {t['doc_no']}"
                            + (" [권고별 범위 미확인]" if t.get("uncertain") else "")
                            + (f" [이 권고 항목 판정, 문서 종합 판정은 {t['doc_verdict']}]"
                               if t.get("doc_verdict") and t["doc_verdict"] != t["verdict"] else "")
                            + (f" [점검 대상: {t['scope'][:60]}]" if t.get("scope") else "")
                            for t in d["timeline"]) or "사내 문서 없음"
            # 2026-12-08: 긴급 여부·받은 기관을 싣는다. 없을 때 답 쓰기가 일반 권고를 긴급권고로 셌다(유형별 평가 mh-07)
            lines.append(f"- 권고 {c.key}{' [긴급권고]' if d.get('urgent') else ''} ({d['number'] or '번호 없음'}, "
                         f"보고서 {c.start}{no(c.start)} {d.get('report_title') or ''}"
                         f"{', 받은 기관 ' + ', '.join(d['orgs']) if d.get('orgs') else ''}) "
                         f"상태: {d['status']} | {tl} | 권고 내용: {d['text'][:120]}")
        elif c.branch == "temporal" and c.kind == "Person":
            contact = ", ".join(x for x in (d.get("office"), d.get("mobile"), d.get("email")) if x)
            lines.append(f"- {c.start} 관할 {d['org']} {d['hq']} {d['unit']} {d['title']} {d['name']} "
                         f"({'책임자' if d['role'] == 'head' else '담당자'}, 배치 기록 {d['since']}) {contact}")
        elif c.path:
            lines.append("- " + " → ".join(f"{n['label']} {str(n.get('show') or n['key'])[:80]}"
                                           + (f" ({no(n['key']).strip()})" if n["label"] == "Report" and no(n["key"]) else "")
                                           for n in c.path)
                         + (f" (받은 기관: {', '.join(d['orgs']) or '기록 없음'})" if "orgs" in d else ""))
    text = "\n".join(lines)
    if len(text) <= MAX_FACTS_CHARS:
        return text
    kept, size = [], 0
    for ln in lines:   # 자름 줄이 들어갈 자리를 남기고 줄 단위로 담는다
        if size + len(ln) + 1 > MAX_FACTS_CHARS - 120:
            break
        kept.append(ln)
        size += len(ln) + 1
    if not kept:   # 첫 줄 하나가 너무 길면 그 줄을 글자로 자른다
        kept = [lines[0][:MAX_FACTS_CHARS - 120]]
    return "\n".join(kept + [CUT_MARK.format(len(lines), len(kept))])


OTHER_INCIDENT = "[질문의 사고와 다른 사고 {}] "


def start_incident(traces: list[dict]) -> list[str] | None:
    """한 사고에서 출발하는 가지(관계 경로, 출발 사고의 권고)가 고른 출발 사고. 대상 사고가 없으면 None.

    보고서 번호를 여럿 적어 번호로 짚힌 사고가 여럿이거나, 문서 검색 가지가 번호로 보고서를 짚었으면(by_report)
    그 사고들 모두가 출발 사고다. 그 밖에는 1순위 하나.
    """
    for tr in traces:
        b = tr.get("branch", "")
        if (b.startswith("metapath") or b == "recs_seed" or (b == "vector" and tr.get("by_report"))
                or (b == "recs_t2c" and tr.get("anchor"))) and tr.get("seeds") and not tr.get("missing"):
            # 사내 문서에서 출발했으면(anchor) 그 문서가 다룬 권고의 사고 모두가 출발 사고다
            return list(tr["seeds"]) if tr.get("by_report") or tr.get("anchor") or tr.get("multi") else tr["seeds"][:1]
    return None


DECIDED = ("미흡 판정", "재조치 중", "점검 적합")   # 점검표가 상태를 정한 경우(temporal.status)


def deciding_docs(results_b: list[BranchResult]) -> list[str]:
    """권고 상태를 정한 점검표의 문서 번호(권고 순서대로). 상태가 점검 결과로 정해진 권고의 마지막 점검표다."""
    out: list[str] = []
    for res in results_b:
        for c in res.candidates:
            if c.branch == "temporal" and c.kind == "Recommendation" and str(c.data.get("status", "")).startswith(DECIDED):
                insp = [t["doc_no"] for t in c.data.get("timeline", []) if t["kind"] == "inspection" and t.get("doc_no")]
                if insp and insp[-1] not in out:
                    out.append(insp[-1])
    return out


WORK_KEEP = 2   # 상태를 정한 점검표를 앞당길 때 함께 남기는 그 앞 작업 일지 조각 수(vd-15)


def deciding_work(results_b: list[BranchResult]) -> list[str]:
    """상태를 정한 점검표 앞의 작업 일지 문서 번호. 점검표가 무엇을 판정했는지 읽으려면 그 작업 기록이 함께 있어야 한다."""
    out: list[str] = []
    for res in results_b:
        for c in res.candidates:
            if c.branch == "temporal" and c.kind == "Recommendation" and str(c.data.get("status", "")).startswith(DECIDED):
                tl = c.data.get("timeline", [])
                insp = [t for t in tl if t["kind"] == "inspection"]
                for t in tl:
                    if t["kind"] == "maintenance" and insp and t["date"] <= insp[-1]["date"] and t.get("doc_no")                             and t["doc_no"] not in out:
                        out.append(t["doc_no"])
    return out


_DECIDES = re.compile(r"\|\s*미흡\s*\||종합 판정|제출기한|문서번호")


def _decides(text: str | None) -> bool:
    """점검표에서 상태를 정한 조각: 문서번호 머리, 미흡 판정 행, 종합 판정·제출기한(2026-12-08, vd-11·15).
    적합 행보다 먼저 자리를 받는다. 예전에는 원래 순서대로 받아 미흡 행이 적합 행에 밀렸다."""
    return bool(_DECIDES.search(text or ""))


def keep_deciding(runner: Runner, chunk_ids: list[str], docs: list[str], k: int, work: list[str] = ()) -> list[str]:
    """근거 K개를 고를 때 상태를 정한 점검표 조각이 사내 문서 자리 밖으로 밀리지 않게 한다(vd-15).

    - 보고서 원문 조각의 자리는 건드리지 않는다: 앞 K개 안의 보고서 조각은 그대로 남고, 사내 문서끼리만 자리를 바꾼다.
    - 앞 K개 안의 사내 문서 자리 중 절반(올림)까지만 점검표 조각에 내준다.
    - 그 점검표가 판정한 작업 일지(work) 조각도 WORK_KEEP개까지 남긴다(2026-12-08). 예전에는 점검표가 절반을 가져간 뒤
      원래 순서로 계획서가 먼저 차서 작업 일지가 1조각만 남았다(vd-15: 6→1). 나머지는 원래 순서(계획 → 작업 → 점검)대로.
    - 고른 뒤에는 원래 순서로 늘어놓는다(날짜 흐름을 그대로 읽게).
    """
    top = chunk_ids[:k]
    slots = sum(c in runner.internal for c in top)
    if not docs or not slots:
        return top
    rank = {d: i for i, d in enumerate(docs)}
    internal = [c for c in chunk_ids if c in runner.internal]
    key = sorted((c for c in internal if runner.internal[c]["doc_no"] in rank),
                 key=lambda c: (rank[runner.internal[c]["doc_no"]], not _decides(runner.internal[c].get("text"))))[:(slots + 1) // 2]
    keep = set(key)
    work_set = set(work)
    for c in [c for c in internal if runner.internal[c]["doc_no"] in work_set][:max(0, min(WORK_KEEP, slots - len(keep)))]:
        keep.add(c)
    for c in internal:
        if len(keep) >= slots:
            break
        keep.add(c)
    return [c for c in chunk_ids if (c in keep if c in runner.internal else c in top)]


TITLE_MAX = 50


def drop_titles(runner: Runner, chunk_ids: list[str]) -> list[str]:
    """사내 문서의 제목만 든 조각(TITLE_MAX자 미만, 표 행 없음)은 같은 문서의 다른 조각이 있으면 뺀다(2026-12-08, vd-12·14).

    "현장 정비 작업 일지" 같은 제목 조각이 근거 자리 10개 중 1~2개를 차지해, 상태를 보여 주는 일지 행(vd-12 신설 2개소
    설치·시험 행, vd-14 5번 모터카 탑재 확인 행)이 밀렸다. 제목은 같은 문서의 머리 조각(문서번호·작성일)에도 있다.
    """
    docs: dict[str, int] = {}
    for c in chunk_ids:
        if c in runner.internal:
            docs[runner.internal[c]["doc_no"]] = docs.get(runner.internal[c]["doc_no"], 0) + 1

    def title(c: str) -> bool:
        t = (runner.internal[c].get("text") or "").strip()
        return bool(t) and len(t) < TITLE_MAX and "|" not in t and docs[runner.internal[c]["doc_no"]] > 1

    return [c for c in chunk_ids if c not in runner.internal or not title(c)]


def spread_recs(runner: Runner, chunk_ids: list[str], sources: dict, k: int) -> list[str]:
    """권고가 여럿인 권고 상태 질문에서 사내 문서 자리를 권고별로 돌아가며 나눈다(2026-12-08, vd-14).

    근거는 권고 순서(R1 → R7)대로 쌓여, 뒤 권고만 다룬 일지 행(vd-14의 7번 시방서·검수 행)이 K개 한도에 밀렸다.
    사내 문서 조각을 처음 근거로 든 권고별로 묶고, 묶음마다 한 조각씩 돌아가며 우선순위를 매긴다.
    보고서 조각의 자리와 사내 문서 자리의 수는 그대로다. 우선순위로 앞 K개 안 사내 문서 자리를 채운 목록을 돌려주고,
    순서는 부른 쪽이 원래대로 되돌린다.
    """
    internal = [c for c in chunk_ids if c in runner.internal]
    groups: dict[str, list[str]] = {}
    for c in internal:
        rec = next((s["key"] for s in sources.get(c, []) if s["branch"] == "temporal" and s["kind"] == "Recommendation"), "")
        groups.setdefault(rec, []).append(c)
    if len([g for g in groups if g]) < 2:
        return chunk_ids
    rr = sorted(internal, key=lambda c: next(i for g in groups.values() if c in g for i in [g.index(c)]))
    slots = [i for i, c in enumerate(chunk_ids) if c in runner.internal]
    out = list(chunk_ids)
    for i, c in zip(slots, rr):
        out[i] = c
    return out


def branch_plan(branches: list[str]) -> list[tuple[str, int]]:
    """라우터가 고른 가지 → (가지, 조각 수). 그래프 가지를 고르면 문서 검색(vector)을 늘 바탕으로 함께 돌린다(route-v5).

    2026-12-09(확인용 2회차 ①): 그래프 가지만 돌리면 문서 검색 결과를 통째로 버려, 문서 검색이 1위로 찾은 공단 계획(xmh-03)·
    점검표(xmh-05)가 근거에 없었다. 그래프 검색은 "문서 검색 대신"이 아니라 "문서 검색 + 그래프 확장"이어야 한다.
    그래프 가지는 예전과 같은 수(하나면 K, 둘이면 K/2씩)를 받고, 문서 검색은 K/2를 더 받는다.
    """
    if branches == ["vector"]:
        return [("vector", K)]
    graph = [b for b in branches if b != "vector"]
    k_each = K if len(graph) == 1 else K // 2
    return [(b, k_each) for b in graph] + [("vector", K // 2)]


def evidence(runner: Runner, results_b: list[BranchResult], as_of: str, published: dict,
             start: str | list[str] | None = None) -> list[P.Evidence]:
    """가지 결과 → 답 쓰기 근거. 그래프 사실(관계·건수·상태)을 가지마다 한 조각으로, 그 뒤에 원문 조각(합쳐서 K개).

    출발 사고(start)가 있으면 그 사고의 조각을 앞에 두고, 다른 사고의 보고서 조각은 제목 앞에 표시한다. 같은 역 다른 사고의
    조각이 섞여도 답 쓰기·검증이 구분할 수 있게 한다(검사 C, s1-8과 같은 문제). 사내 문서 조각은 사고에 바로 붙지 않아 두지 않는다.
    권고 상태를 정한 점검표 조각은 K개 안에 남긴다(keep_deciding). 문서 검색 가지는 메모(보고서 번호 확인)가 있을 때만 조각을 낸다.
    """
    chunk_ids = [c for c in merge(results_b)["chunks"] if runner.visible(c, as_of, published)]
    other = {}
    starts = {start} if isinstance(start, str) else set(start or ())
    if starts:
        other = {c: inc for c in chunk_ids
                 if (inc := runner.report_incident.get(runner.ret.owner.get(c, ""))) and inc not in starts}
        chunk_ids.sort(key=lambda c: c in other)   # 안정 정렬: 같은 사고 조각이 앞, 나머지 순서는 그대로
    chunk_ids = drop_titles(runner, chunk_ids)
    pos = {c: i for i, c in enumerate(chunk_ids)}
    chunk_ids = spread_recs(runner, chunk_ids, merge(results_b)["chunks"], K)
    chunk_ids = sorted(keep_deciding(runner, chunk_ids, deciding_docs(results_b), K, deciding_work(results_b)), key=pos.get)
    # 그래프 가지와 함께 돈 문서 검색(바탕, branch_plan)의 조각은 그래프 조각에 밀리지 않게 K개 밖에 더 싣는다(route-v5)
    if len(results_b) > 1:
        base = [ch for r in results_b if r.branch == "vector" for c in r.candidates for ch in c.evidence]
        base = [c for c in dict.fromkeys(base) if runner.visible(c, as_of, published) and c not in chunk_ids]
        extra = drop_titles(runner, base)[:K // 2]
        if starts:
            other.update({c: inc for c in extra
                          if (inc := runner.report_incident.get(runner.ret.owner.get(c, ""))) and inc not in starts})
        chunk_ids = chunk_ids + extra
    no = getattr(runner, "report_no", {})
    ev = [P.Evidence(f"graph:{g.branch}:{i}", "그래프",
                     "보고서 번호 확인" if g.branch == "vector" else f"그래프 조회 결과({g.branch})", as_of, "", "가지 결과",
                     facts(g, no) or "(결과 없음)")
          for i, g in enumerate(x for x in results_b if x.branch != "vector" or x.notes)]
    chunks = [replace(e, title=OTHER_INCIDENT.format(other[e.chunk_id]) + e.title) if e.chunk_id in other else e
              for e in runner.chunk_evidence(chunk_ids, published)]
    return ev + chunks


def _day(d: str | None) -> str:
    return d.replace("-", ".") if d else "날짜 미상"


def claim_marks(runner: Runner, cites: list[int], ev: list[P.Evidence], as_of: str, published: dict) -> dict:
    """문장이 인용한 근거로 그 문장의 사고와 표시를 정한다(answer-v3). 두 기준일을 비교하지 않고 그 문장의 근거만 본다.

    - updated(갱신): 최종보고서 근거이고, 같은 사고의 중간보고서가 먼저 공개돼 있다. 중간 발표와 내용이 다를 수 있다.
    - interim(중간보고서 기준): 중간보고서 근거이고, 기준일까지 그 사고의 최종보고서가 공개되지 않았다. 바뀔 수 있다.
    - followup(새로 확인): 조사보고서 뒤에 작성된 사내 후속 기록(합성 자료)을 근거로 한다.
    """
    incidents, tags = [], {}
    for n in cites:
        if not 1 <= n <= len(ev):
            continue
        e = ev[n - 1]
        if e.chunk_id in runner.internal:
            d = runner.internal[e.chunk_id]
            tags.setdefault("followup", {
                "kind": "followup", "label": "새로 확인",
                "detail": f"조사보고서가 아니라 그 뒤 사내에서 작성한 후속 기록({d['kind']} {d['doc_no'] or ''}, "
                          f"{_day(d['date'])} 작성)으로 확인한 내용입니다. 조사보고서에는 없는 내용입니다."})
            continue
        rep = runner.reports.get(e.board_id)
        if not rep:
            continue
        if rep["inc"] not in incidents:
            incidents.append(rep["inc"])
        sib = [(k, r["kind"], published.get(k)) for k, r in runner.reports.items()
               if r["inc"] == rep["inc"] and published.get(k) and published[k] <= as_of]
        interim = [s for s in sib if s[1] == "중간"]
        if rep["kind"] == "최종" and interim:
            first = min(s[2] for s in interim)
            tags.setdefault("updated", {
                "kind": "updated", "label": "갱신",
                "detail": f"이 사고는 중간보고서({_day(first)} 공개)가 먼저 나왔고, 이 문장은 그 뒤 나온 "
                          f"최종보고서({_day(published.get(e.board_id))} 공개)를 근거로 합니다. 중간보고서와 내용이 다를 수 있습니다."})
        elif rep["kind"] == "중간" and not any(s[1] == "최종" for s in sib):
            tags.setdefault("interim", {
                "kind": "interim", "label": "중간보고서 기준",
                "detail": f"기준일({_day(as_of)})까지 이 사고의 최종보고서가 공개되지 않아 중간보고서"
                          f"({_day(published.get(e.board_id))} 공개)를 근거로 합니다. 최종보고서에서 바뀔 수 있습니다."})
    return {"incident_ids": incidents, "tags": list(tags.values())}


def last_conditions(traces: list[dict]) -> dict:
    """가지 기록에서 마지막으로 정한 T2C 조건(넘길 칸만)."""
    for tr in reversed(traces):
        if tr.get("conditions"):
            return carry_view(tr["conditions"])
    return {}


def previous_conditions(r: dict, by_id: dict, final_cond: dict) -> dict:
    """이어진 질문이면 가장 가까운 앞 질문의 T2C 조건."""
    prev = r.get("follows")
    while prev:
        if final_cond.get(prev):
            return final_cond[prev]
        prev = by_id[prev].get("follows")
    return {}


def run_method(method: str, rows: list[dict], queries: dict, ctx: dict, dialogue: dict, runner: Runner, gen,
               published: dict, gate=None, verify: bool = False) -> list[dict]:
    by_id = {r["id"]: r for r in rows}
    final_text: dict[str, str] = {}
    final_cond: dict[str, dict] = {}   # 질문별 마지막 T2C 조건. 이어진 질문에 넘긴다(slots-v4)
    results = []
    for r in rows:
        history, prev, previous = [], r.get("follows"), []
        while prev:
            history.insert(0, (by_id[prev]["question"], final_text.get(prev, "(답 없음)")))
            previous.insert(0, by_id[prev]["question"])
            prev = by_id[prev].get("follows")
        situation = ctx["contexts"][ctx["questions"][r["id"]]]
        rule = dialogue["questions"][r["id"]]
        item = {"question": r["question"], "as_of": r["as_of"], "context": situation, "previous": previous,
                "previous_conditions": previous_conditions(r, by_id, final_cond)}
        branches = {"vector_all": lambda: ["vector"], "graph_manual": lambda: ROUTES[r["id"]],
                    "graph_auto": lambda: auto_routes()[r["id"]]}[method]()
        turns, question, query = [], r["question"], queries[r["id"]]
        if gate:  # 대화 맥락(dialogue.py): 검색 전에 대상이 정해지는지 판정
            gd = gate(r["as_of"], situation, history, question)
            if gd["action"] == "clarify":
                turns.append({"question": question, "query": query, "branches": [], "gate": gd, "candidates": [],
                              "action": "clarify", "text": gd["clarify_question"], "cited": [],
                              "seconds": gd["seconds"], "usage": None})
                if "user_reply" in rule:
                    history = history + [(question, gd["clarify_question"])]
                    question = rule["user_reply"]
                    query = f"{query} {rule['user_reply']}"
        while len(turns) < 2 and not (turns and "user_reply" not in rule):
            plan = branch_plan(branches)   # 그래프 가지면 문서 검색을 바탕으로 함께(route-v5)
            branches = [b for b, _ in plan]
            results_b, traces = [], []
            for b, k_each in plan:
                res, tr = runner.run_branch(b, r, query, {**item, "question": question}, k_each)
                results_b.append(res)
                traces.append(tr)
            ev = evidence(runner, results_b, r["as_of"], published, start_incident(traces))
            ids = [e.chunk_id for e in ev]
            system, user = P.build(r["as_of"], situation, history, question, ev)
            rec = answer_call(gen, system, user)
            out = P.parse(rec["raw"], ev)
            checked = None
            if verify:  # 8단계 검증(verify/check.py): 근거와 대조해 문제가 있으면 한 번 고쳐 쓴다
                checked = verify_and_revise(lambda s_, u_: answer_call(gen, s_, u_), r["as_of"], situation, history,
                                            question, ev, system, user, out)
                out = checked["final"]
            cited = [ids[i - 1] for i in out["citations"] if 1 <= i <= len(ids)]
            if gate and not turns:
                traces.append({"gate": gd})
            turns.append({"question": question, "query": query, "branches": branches, "trace": traces,
                          "branch_notes": {x.branch: x.notes for x in results_b}, "candidates": ids,
                          "action": out["action"], "text": out["text"], "cited": cited, "seconds": rec["seconds"],
                          "usage": rec["usage"], "verify": checked})
            if out["action"] != "clarify" or "user_reply" not in rule or len(turns) == 2:
                break
            history = history + [(question, out["text"])]
            question = rule["user_reply"]
            query = f"{query} {rule['user_reply']}"
        final_text[r["id"]] = turns[-1]["text"]
        cond = last_conditions([tr for t in turns for tr in t.get("trace") or []])
        if cond:
            final_cond[r["id"]] = cond
        results.append({"method": method, "id": r["id"], "expected_dialogue": rule["behavior"],
                        "first_action": turns[0]["action"], "final_action": turns[-1]["action"], "turns": turns})
        print(f"{method} {r['id']}: {'+'.join(branches)} {turns[0]['action']}"
              + (f" → {turns[-1]['action']}" if len(turns) > 1 else "") + f" ({sum(t['seconds'] for t in turns):.0f}s)",
              flush=True)
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--methods", default="vector_all,graph_manual")
    ap.add_argument("--only")
    ap.add_argument("--out")
    ap.add_argument("--dialogue", action="store_true", help="검색 전 대화 맥락 판정(dialogue.py)을 붙인다")
    ap.add_argument("--verify", action="store_true", help="답을 내기 전 검증(verify/check.py)을 붙인다")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    methods = args.methods.split(",")
    rows = [json.loads(l) for l in FINAL.read_text(encoding="utf-8").splitlines() if l.strip()]
    queries = _queries(rows, "context")
    if args.only:  # 앞 질문 답이 필요하므로 이어진 질문은 함께 돌린다
        keep = set(args.only.split(","))
        by_id = {r["id"]: r for r in rows}
        for q in list(keep):
            while by_id[q].get("follows"):
                q = by_id[q]["follows"]
                keep.add(q)
        rows = [r for r in rows if r["id"] in keep]
    ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
    dialogue = json.loads(DIALOGUE.read_text(encoding="utf-8"))
    published = published_dates()
    gen = generator()
    drv = driver()
    try:
        runner = Runner(drv, Retriever(drv))
        with ThreadPoolExecutor(len(methods)) as pool:
            gate = Gate() if args.dialogue else None
            parts = list(pool.map(lambda m: run_method(m, rows, queries, ctx, dialogue, runner, gen, published, gate,
                                                       args.verify),
                                  methods))
    finally:
        drv.close()
    config = {"date": dt.date.today().isoformat(), "generator": gen.name, "model": gen.model, "effort": gen.effort,
              "prompt_version": P.PROMPT_VERSION, "route_version": ROUTE_VERSION, "t2c_version": T2C_VERSION,
              "query": "context", "k": K, "sources": list(ALL_SOURCES), "methods": methods, "routes": ROUTES}
    if "graph_auto" in methods:
        config.update(auto_router="route-auto-v2", auto_routes=auto_routes())
    if args.verify:
        config["verify_version"] = VERIFY_VERSION
    if args.dialogue:
        config["dialogue_version"] = DIALOGUE_VERSION
    tag = ("route-auto" if "graph_auto" in methods else "route-manual") + ("-dialogue" if args.dialogue else "") + ("-verify" if args.verify else "")
    out = args.out or OUT / f"answers_final_{P.PROMPT_VERSION}_{tag}_{config['date']}.jsonl"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"config": config}, ensure_ascii=False) + "\n")
        for part in parts:
            for res in part:
                f.write(json.dumps(res, ensure_ascii=False, default=str) + "\n")
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
