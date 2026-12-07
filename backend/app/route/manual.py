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
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from ..answer import prompt as P
from ..graph.meta import published_dates
from ..answer.evaluate import CONTEXT, DIALOGUE, FINAL, OUT, Retriever, _call as answer_call, _evidence
from ..answer.generate import generator
from ..graph_search import link as lk
from ..graph_search.aggregate import aggregate
from ..graph_search.metapath import expand
from ..graph_search.result import BranchResult, Candidate, from_aggregate, from_hits, from_paths, from_similar, merge
from ..graph_search.similar import similar_to_features, similar_to_incident
from ..graph_search.temporal import _evidence as temporal_evidence, rec_status, responsible
from ..ingest.stages.load import driver
from ..retrieval.evaluate import K, _queries
from ..retrieval.vector import VectorSearch
from ..text2cypher.gold import ids_in
from ..text2cypher.run import build_user as t2c_user, execute
from ..text2cypher.schema import GLOSSARY, value_lists
from ..verify.check import VERIFY_VERSION, verify_and_revise
from .dialogue import DIALOGUE_VERSION, Gate
from ..text2cypher.slots import CARRY_VERSION as T2C_VERSION, SLOT_ROWS, SYSTEM as T2C_SYSTEM, build_cypher, carry_view, \
    catalog, check_and_retry, inherit_basis, unmatched, unmatched_note

ALL_SOURCES = ("real", "synthetic-v0", "synthetic-v1")
# v5: 날짜·보고서 번호로 출발 사고 고정(link-v3), 짚은 사고 기준 비슷한 사고, 권고 경로를 권고에서 끝냄, 다른 사고 조각 표시(검사 C).
# v4: 모르는 이름이면 조회 안 함, 조회 실패·잘림 표시, 원인 종류 전달(검사 B).
ROUTE_VERSION = "route-manual-v6"   # 권고 범위 보류, 여러 보고서, 원문 보존 및 집합의 발생연도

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
MAX_FACTS_CHARS = 6000
DROP_NOTES = ("places에서", "lines에서", "rec_orgs에서", "report_nos에서", "사고 종류")   # clean()이 값을 버린 메모. 근거 메모에 싣는다
AUTO_ROUTES = OUT / "route_auto-v2_final.jsonl"   # auto.py --set final의 결과. 라우터를 다시 부르지 않고 고정한 선택을 쓴다


def auto_routes() -> dict[str, list[str]]:
    return {x["id"]: x["pred"] for x in map(json.loads, AUTO_ROUTES.read_text(encoding="utf-8").splitlines()) if x}


def occurrence_years(rows: list[dict]) -> str:
    """조회된 집합 안에서 사고 발생연도별 사고와 보고서 수를 중복 없이 센다."""
    groups: dict[str, dict[str, set]] = {}
    for row in rows:
        if not row.get('incident_id'):
            continue
        year = str(row.get('accident_date') or '')[:4] or '미상'
        g = groups.setdefault(year, {'incidents': set(), 'reports': set()})
        g['incidents'].add(row['incident_id'])
        g['reports'].update(row.get('report_ids') or [])
    return '; '.join(f"{year}: 사고 {len(v['incidents'])}건·보고서 {len(v['reports'])}건"
                     for year, v in sorted(groups.items()))


class Runner:
    def __init__(self, drv, ret: Retriever) -> None:
        self.drv, self.ret = drv, ret
        self.vec = VectorSearch(drv, ret.vec.embedder, sources=ALL_SOURCES)
        self.cat = lk.catalog(drv)
        self.t2c_system = T2C_SYSTEM + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
        self.t2c_cat = catalog(drv)
        self.t2c_gen = generator("codex")
        with drv.session() as s:
            self.internal = {r["id"]: r for r in s.run(
                """MATCH (d:InternalDoc)-[:HAS_CHUNK]->(c:Chunk)
                   RETURN c.chunk_id AS id, c.text AS text, d.doc_id AS doc_id, d.doc_no AS doc_no, d.date AS date, d.title AS title,
                          d.kind AS kind, d.source AS source""").data()}
            self.reports = {r["rep"]: r for r in s.run(
                "MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS rep, i.incident_id AS inc, "
                "r.report_kind AS kind, r.report_no AS report_no").data()}
            self.report_incident = {k: r["inc"] for k, r in self.reports.items()}

    # --- 가지 입력 ---
    def seed(self, text: str, as_of: str, question: str | None = None) -> tuple[lk.Linked, list[dict], bool]:
        linked = lk.link(text, self.cat, as_of, question)
        cands = lk.candidate_incidents(self.drv, linked, as_of)
        missing = lk.target_missing(linked, cands)
        cands = lk.break_ties(self.drv, cands, text, self.vec.embedder, as_of)
        return linked, cands, missing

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
        return {**execute(self.drv, *build_cypher(r["cond"], item.get("as_of")), max_rows=SLOT_ROWS), **base}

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

    def related_followups(self, hits, as_of: str) -> list[dict]:
        """검색된 계획의 후속 문서는 후보로만 추가한다. 권고별 이행 사실을 확정하지 않는다."""
        roots = list(dict.fromkeys(self.internal[h.chunk_id]['doc_id'] for h in hits
                                  if h.chunk_id in self.internal and self.internal[h.chunk_id].get('kind') == 'plan'
                                  and self.internal[h.chunk_id].get('doc_id')))[:5]
        if not roots:
            return []
        with self.drv.session() as s:
            return s.run("""MATCH p=(root:InternalDoc)<-[:FOLLOWS*1..6]-(d:InternalDoc)
                WHERE root.doc_id IN $roots AND all(n IN nodes(p) WHERE n.source IN $sources AND n.date IS NOT NULL AND n.date <= $as_of)
                MATCH (d)-[:HAS_CHUNK]->(c:Chunk)
                WITH d, c ORDER BY d.date DESC, c.order
                RETURN d.doc_no AS doc_no, d.kind AS kind, d.date AS date,
                       collect({id: c.chunk_id, order: c.order, text: c.text}) AS chunks
                ORDER BY date DESC LIMIT 20""", roots=roots, sources=list(ALL_SOURCES), as_of=as_of).data()

    # --- 가지 실행 ---
    def run_branch(self, name: str, row: dict, query: str, item: dict, k: int) -> tuple[BranchResult, dict]:
        as_of = row["as_of"]
        trace: dict = {"branch": name}
        if name == "vector":
            hidden = {c.chunk_id for b in row["unavailable_board_ids"] for c in self.ret.by_board.get(b, ())}
            hits = self.vec.search(query, k, frozenset(hidden | self.future_chunks(as_of)))
            result = from_hits(hits, "vector")
            if any(w in query for w in ('이행', '권고', '후속', '작업', '점검', '조치')):
                for doc in self.related_followups(hits, as_of):
                    for cid in temporal_evidence(doc):
                        result.candidates.append(Candidate('vector', 'chunk', cid, len(result.candidates) + 1,
                                                           evidence=[cid], data={'uncertain_docs': [doc['doc_no']]}))
                if len(result.candidates) > len(hits):
                    result.notes.append('검색된 계획의 후속 문서를 추가했으나 권고별 적용 범위는 확인되지 않음')
            return result, trace
        if name in ("similar", "responsible") or name.startswith("metapath") or name == "recs_seed":
            linked, cands, missing = self.seed(query, as_of, item.get('question'))
            trace.update(linked={k2: v for k2, v in linked.__dict__.items() if v}, missing=missing,
                         seeds=[c["incident"] for c in cands[:3]])
            if name == "similar":
                if not missing and lk.pinned(cands[0] if cands else None):
                    # 글이 날짜·보고서 번호로 그래프에 있는 사고를 짚었다: 그 사고의 속성(차량·원인 유형 포함)으로 찾고 그 사고는 뺀다.
                    # 장소만 맞은 후보는 쓰지 않는다. "용산역에서 탈선이 났다"는 새 사고일 수 있고, 옛 사고를 출발점으로 삼으면
                    # 가장 비슷한 그 옛 사고가 결과에서 빠진다.
                    start = cands[0]["incident"]
                    res = from_similar(similar_to_incident(self.drv, start, as_of=as_of, k=5), start=start)
                    res.notes.append(f"출발 사고 {start}({cands[0]['date']} {cands[0]['title']})와 속성을 함께 가진 "
                                     "다른 사고를 찾았다(출발 사고 제외)")
                    return res, trace
                types = linked.accident_types
                res = from_similar(similar_to_features(self.drv, linked.places, types, linked.freight,
                                                       lines=linked.lines, as_of=as_of, k=5))
                res.notes.append(f"질문에서 찾은 속성: 장소 {linked.places}, 종류 {types}, 화물 {linked.freight}")
                if missing:
                    res.notes.append("질문의 사고는 기준일에 조사보고서가 없어 그래프에 없다. 비슷한 과거 사고만 찾았다")
                return res, trace
            if name == "responsible":
                return responsible(self.drv, linked.places, as_of=as_of), trace
            if missing or not cands:
                return BranchResult(name, [], ["질문의 사고는 기준일에 그래프에 없다(대상 사고 없음)"]), trace
            matched_reports = [c for c in cands if c.get("reports")]
            start = list(dict.fromkeys(c["incident"] for c in matched_reports)) if linked.reports and matched_reports else [cands[0]["incident"]]
            trace["starts"] = start
            if name == "recs_seed":
                recs = sorted({p["path"][2]["key"] for p in expand(self.drv, start, "recs", as_of)})
                trace["recs"] = recs
                res = rec_status(self.drv, recs=recs or ["-"], as_of=as_of)
            else:
                res = from_paths(expand(self.drv, start, name.split(":")[1], as_of))
            missing_reports = set(linked.reports) - {r for c in matched_reports for r in c['reports']}
            if missing_reports:
                res.notes.append(f"기준일까지 확인되지 않은 요청 보고서: {', '.join(sorted(missing_reports))}. 다른 보고서로 대체하지 않는다")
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
            if name == "aggregate":
                reports = sorted(ids_in(t["rows"], "reports"))
                trace["reports"] = reports
                if not reports:
                    return BranchResult("aggregate", [], notes + ["조건에 맞는 보고서 없음"]), trace
                # 원인 집계는 조건 칸의 원인 종류를 따른다(all이면 모든 종류, 그 밖에는 주원인. build_cypher와 같은 규칙)
                kind = (None if cond.get("cause_kind") == "all" else "주원인") if target == "causes" else None
                res = from_aggregate(aggregate(self.drv, reports=reports, as_of=as_of, cause_kind=kind))
                res.notes = notes + [f"집계 기준: 보고서 {', '.join(reports)}"] + res.notes
                if target in ('reports', 'incidents') and (years := occurrence_years(t['rows'])):
                    res.notes.append(f"이 조회 집합의 사고 발생연도별 건수{'(조회 결과 일부)' if t.get('truncated') else ''}: {years}")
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
        ev = {e.chunk_id: replace(e, report_no=self.reports.get(e.board_id, {}).get('report_no') or '')
              for e in _evidence(self.ret, real, published)}
        for c in ids:
            if c in self.internal:
                r = self.internal[c]
                ev[c] = P.Evidence(c, r["doc_no"] or "사내 문서", f"사내 문서(합성 자료) {r['title']}", r["date"] or "",
                                   "", f"{r['kind']} 문서", r["text"])
        return [ev[c] for c in ids if c in ev]


def facts(res: BranchResult) -> str:
    """가지 결과 중 원문 조각이 아닌 것(관계 경로, 건수, 상태, 담당자)을 근거 조각 하나로 적는다."""
    lines = [f"- {n}" for n in res.notes]
    for c in res.candidates:
        d = c.data
        if c.branch == "aggregate":
            lines.append(f"- {d['dim']} = {d['value']}: 사고 {d['count']}건 ({', '.join(d['incidents'])})")
        elif c.branch == "similar":
            lines.append(f"- 비슷한 사고 {c.key} {d['date']} {d['title']} (점수 {c.score}, 공유: {', '.join(d['shared'])})")
        elif c.branch == "temporal" and c.kind == "Recommendation":
            tl = " → ".join(f"{t['date']} {t['kind']}{'(' + t['verdict'] + ')' if t['verdict'] else ''} {t['doc_no']}"
                            + (f" [점검 대상: {t['scope'][:60]}]" if t.get("scope") else "")
                            for t in d["timeline"]) or "사내 문서 없음"
            lines.append(f"- 권고 {c.key} ({d['number'] or '번호 없음'}, 보고서 {c.start} {d.get('report_title') or ''}) "
                         f"상태: {d['status']} | 확인된 기록 기준: {d.get('confirmed_status', d['status'])} | {tl} | 권고 내용: {d['text'][:120]}"
                         + (f" | 권고별 적용 범위 미확인 후속 문서: {', '.join(d['uncertain_docs'])}" if d.get('uncertain_docs') else ""))
        elif c.branch == "temporal" and c.kind == "Person":
            contact = ", ".join(x for x in (d.get("office"), d.get("mobile"), d.get("email")) if x)
            lines.append(f"- {c.start} 관할 {d['org']} {d['hq']} {d['unit']} {d['title']} {d['name']} "
                         f"({'책임자' if d['role'] == 'head' else '담당자'}, 배치 기록 {d['since']}) {contact}")
        elif c.path:
            lines.append("- " + " → ".join(f"{n['label']} {str(n.get('show') or n['key'])[:80]}" for n in c.path)
                         + (f" (받은 기관: {', '.join(d['orgs']) or '기록 없음'})" if "orgs" in d else ""))
    text = "\n".join(lines)
    if len(text) > MAX_FACTS_CHARS:
        return text[:MAX_FACTS_CHARS] + "\n[결과 일부 생략: 전체 목록을 확인할 수 없음]"
    return text


OTHER_INCIDENT = "[질문의 사고와 다른 사고 {}] "


def start_incident(traces: list[dict]) -> str | None:
    """한 사고에서 출발하는 가지(관계 경로, 출발 사고의 권고)가 고른 출발 사고. 대상 사고가 없으면 None."""
    for tr in traces:
        b = tr.get("branch", "")
        if (b.startswith("metapath") or b == "recs_seed") and tr.get("seeds") and not tr.get("missing"):
            if len(tr.get("starts", [])) > 1:
                return None
            return tr["seeds"][0]
    return None


def evidence(runner: Runner, results_b: list[BranchResult], as_of: str, published: dict,
             start: str | None = None) -> list[P.Evidence]:
    """가지 결과 → 답 쓰기 근거. 그래프 사실(관계·건수·상태)을 가지마다 한 조각으로, 그 뒤에 원문 조각(합쳐서 K개).

    출발 사고(start)가 있으면 그 사고의 조각을 앞에 두고, 다른 사고의 보고서 조각은 제목 앞에 표시한다. 같은 역 다른 사고의
    조각이 섞여도 답 쓰기·검증이 구분할 수 있게 한다(검사 C, s1-8과 같은 문제). 사내 문서 조각은 사고에 바로 붙지 않아 두지 않는다.
    """
    chunk_ids = [c for c in merge(results_b)["chunks"] if runner.visible(c, as_of, published)]
    other = {}
    if start:
        other = {c: inc for c in chunk_ids
                 if (inc := runner.report_incident.get(runner.ret.owner.get(c, ""))) and inc != start}
        chunk_ids.sort(key=lambda c: c in other)   # 안정 정렬: 같은 사고 조각이 앞, 나머지 순서는 그대로
    if any(r.branch == "temporal" or any(n.startswith('검색된 계획의 후속 문서') for n in r.notes) for r in results_b):
        # 상태 판정이 걸린 점검표와 여러 후속 문서의 근거가 긴 작업일지에 밀리지 않게 한다.
        inspections = [c for c in chunk_ids if c in runner.internal and runner.internal[c].get("kind") == "inspection"]
        inspections.sort(key=lambda c: "판정" not in (runner.internal[c].get("text") or ""))
        chunk_ids = inspections + [c for c in chunk_ids if c not in inspections]
        seen_docs, first, rest = set(), [], []
        for c in chunk_ids:
            doc = ("internal", runner.internal[c].get("doc_no")) if c in runner.internal else ("report", runner.ret.owner.get(c))
            if doc[1] is not None and doc not in seen_docs:
                seen_docs.add(doc)
                first.append(c)
            else:
                rest.append(c)
        chunk_ids = first + rest
    chunk_ids = chunk_ids[:K]
    ev = [P.Evidence(f"graph:{g.branch}:{i}", "그래프", f"그래프 조회 결과({g.branch})", as_of, "", "가지 결과",
                     facts(g) or "(결과 없음)")
          for i, g in enumerate(x for x in results_b if x.branch != "vector")]
    uncertain = {doc for result in results_b for candidate in result.candidates
                 for doc in candidate.data.get('uncertain_docs', [])}
    chunks = []
    for e in runner.chunk_evidence(chunk_ids, published):
        title = (OTHER_INCIDENT.format(other[e.chunk_id]) if e.chunk_id in other else '') + e.title
        if e.board_id in uncertain and e.chunk_id in runner.internal:
            title = '[일부 권고와의 적용 범위 미확인] ' + title
        chunks.append(replace(e, title=title))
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
            k_each = K if len(branches) == 1 else K // 2
            results_b, traces = [], []
            for b in branches:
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
    gen = generator("codex")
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
