"""두 단계 Text2Cypher: 질문 → (LLM) 조건 확정 → (코드) Cypher 조립 → 읽기 전용 실행.

한 번에 "질문을 이해하고 Cypher까지 짜라"고 시키면(run.py, t2c-v1~v3) 모델이 해석란에 "공개일 기준"이라고 쓰고도
쿼리는 발생일로 거르는 일이 생겼다. 해석과 쿼리 작성을 떼어 놓는다.

1단계 (LLM, 해석만): 질문·기준일·사용자 상황·앞 질문을 읽고 정해진 칸(무엇을 찾나, 기간과 기간 기준, 사고 종류, 화물 여부,
   장소, 노선, 보고서 번호, 권고 수신기관, 원인 종류)을 채운다. 업무 용어집(schema.GLOSSARY)의 뜻을 따른다.
   쿼리는 쓰지 않는다.
2단계 (코드): 칸 값을 그래프 값 목록과 대조해 없는 값을 버리고, 정해진 틀로 Cypher를 만든다. 문법 오류가 생기지 않고,
   기간 기준(공개·발생)이 칸에 적힌 대로 들어간다.

틀로 만들 수 있는 질문(조건으로 거른 보고서·사고·원인·권고 목록)만 다룬다. 비교·차이처럼 틀에 없는 요구는 목록까지 내고
나머지는 답 쓰기 단계에 맡긴다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.slots --set dev
출력: evaluation/results/t2c_slots-v1_{세트}.jsonl (score.py로 채점)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .gold import GOLD
from .run import _call, _parse, build_user, execute
from .schema import GLOSSARY, value_lists

PROMPT_VERSION = "slots-v1"
TARGETS = {"reports", "incidents", "causes", "recs"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

SYSTEM = """너는 철도사고 조사보고서 검색 시스템에서 질문의 조건을 정하는 작업자다. 쿼리는 쓰지 않는다.
질문을 읽고 아래 칸을 채워 JSON 하나만 낸다. 코드 블록이나 다른 말을 붙이지 않는다.

{
  "target": "reports | incidents | causes | recs",   무엇의 목록을 찾나 (보고서, 사고, 원인, 안전권고)
  "date_basis": "published | accident | null",       기간을 보고서 공개일로 거르나, 사고 발생일로 거르나
  "date_from": "YYYY-MM-DD 또는 null",
  "date_to": "YYYY-MM-DD 또는 null",
  "accident_type": "값 목록의 사고 종류 또는 null",
  "freight": true | false | null,                      화물열차 사고만이면 true
  "places": [],          값 목록의 장소 이름 (질문·상황이 특정 장소를 가리킬 때만)
  "lines": [],           값 목록의 노선 line_id (특정 노선으로 좁힐 때만)
  "report_nos": [],      'ARAIB/R 연도-번호' 형식
  "rec_orgs": [],        권고를 받은 기관 이름 (값 목록)
  "cause_kind": "주원인 | all",
  "urgent_only": false,  긴급권고만이면 true
  "final_only": false,   최종보고서만이면 true
  "interpretation": "질문을 어떻게 읽었는지 한 줄",
  "not_in_graph": "질문이 요구하지만 그래프에 없어 조건으로 못 옮긴 것 (없으면 빈 문자열)"
}

규칙
1. [업무 용어집]의 뜻을 먼저 따른다. 기간 칸은 반드시 날짜로 바꿔 적는다(예: 2026년 3분기 → 2026-07-01 ~ 2026-09-30).
2. 앞 질문을 잇는 질문은 앞 질문의 조건(기간, 기간 기준, 대상)을 그대로 이어받는다.
3. 질문·상황에 없는 조건은 만들지 않는다. 값은 [값 목록]의 글자 그대로 쓴다.
4. 그래프에 없는 것(이행 기록, 담당자, 정비, 민원)을 물으면, 그래프에 있는 부분(관련 권고·사고)을 target으로 정하고
   빠진 것을 not_in_graph에 적는다. 기준일은 코드가 따로 적용하니 date_to에 넣지 않아도 된다."""


def _q(v: str) -> str:
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"


def _list(vs) -> str:
    return "[" + ", ".join(_q(v) for v in vs) + "]"


def catalog(drv) -> dict[str, set]:
    with drv.session() as s:
        return {
            "places": {r["v"] for r in s.run("MATCH (p:Place) RETURN p.name AS v")},
            "lines": {r["v"] for r in s.run("MATCH (l:Line) RETURN l.line_id AS v")},
            "rec_orgs": {r["v"] for r in s.run("MATCH (o:Organization) RETURN o.name AS v")},
            "report_nos": {r["v"] for r in s.run("MATCH (r:Report) WHERE r.report_no IS NOT NULL RETURN r.report_no AS v")},
            "accident_types": {r["v"] for r in s.run(
                "MATCH (i:Incident) WHERE i.accident_type IS NOT NULL RETURN DISTINCT i.accident_type AS v")},
        }


def clean(c: dict, cat: dict) -> tuple[dict, list[str]]:
    """칸 값을 그래프 값과 대조한다. 버린 값은 notes로 돌려준다."""
    out, notes = dict(c), []
    if out.get("target") not in TARGETS:
        notes.append(f"target {out.get('target')!r} → reports")
        out["target"] = "reports"
    for k in ("places", "lines", "rec_orgs", "report_nos"):
        vals = out.get(k) or []
        keep = [v for v in vals if v in cat[k]]
        if len(keep) != len(vals):
            notes.append(f"{k}에서 그래프에 없는 값 버림: {sorted(set(vals) - set(keep))}")
        out[k] = keep
    t = out.get("accident_type")
    if t and not any(t in a for a in cat["accident_types"]):
        notes.append(f"사고 종류 {t!r} 버림")
        out["accident_type"] = None
    for k in ("date_from", "date_to"):
        if out.get(k) and not DATE.match(str(out[k])):
            notes.append(f"{k} {out[k]!r} 형식이 아니라 버림")
            out[k] = None
    if out.get("date_basis") not in ("published", "accident"):
        out["date_basis"] = None
    if (out.get("date_from") or out.get("date_to")) and not out["date_basis"]:
        out["date_basis"] = "accident"
        notes.append("기간 기준이 없어 발생일로 둠")
    return out, notes


def build_cypher(c: dict, as_of: str | None) -> str:
    where = []
    if as_of:
        where.append(f"rep.published_date <= {_q(as_of)}")
    col = {"published": "rep.published_date", "accident": "i.accident_date"}.get(c.get("date_basis"))
    if col and c.get("date_from"):
        where.append(f"{col} >= {_q(c['date_from'])}")
    if col and c.get("date_to"):
        where.append(f"{col} <= {_q(c['date_to'])}")
    if c.get("accident_type"):
        where.append(f"i.accident_type CONTAINS {_q(c['accident_type'])}")
    if c.get("freight") is not None:
        where.append(f"i.freight = {'true' if c['freight'] else 'false'}")
    if c.get("places"):
        where.append(f"EXISTS {{ MATCH (i)-[:AT]->(p:Place) WHERE p.name IN {_list(c['places'])} }}")
    if c.get("lines"):
        where.append(f"EXISTS {{ MATCH (i)-[:ON_LINE]->(l:Line) WHERE l.line_id IN {_list(c['lines'])} }}")
    if c.get("report_nos"):
        where.append(f"rep.report_no IN {_list(c['report_nos'])}")
    if c.get("final_only"):
        where.append("rep.report_kind = '최종'")
    if c.get("rec_orgs") and c["target"] != "recs":
        where.append(f"EXISTS {{ MATCH (rep)-[:ISSUED]->(:Recommendation)-[:TO]->(o:Organization) "
                     f"WHERE o.name IN {_list(c['rec_orgs'])} }}")
    cy = "MATCH (rep:Report)-[:ABOUT]->(i:Incident)" + ("\nWHERE " + "\n  AND ".join(where) if where else "")
    t = c["target"]
    if t in ("reports", "incidents"):
        return cy + "\nRETURN i.incident_id AS incident_id, collect(DISTINCT rep.report_id) AS report_ids, " \
                    "i.accident_date AS accident_date, i.title AS title ORDER BY accident_date"
    if t == "causes":
        kind = "" if c.get("cause_kind") == "all" else " WHERE c.kind = '주원인'"
        return cy + f"\nMATCH (rep)-[:FOUND_CAUSE]->(c:Cause){kind}" \
                    "\nRETURN rep.report_id AS report_id, i.incident_id AS incident_id, c.cause_id AS cause_id, " \
                    "c.kind AS kind, c.text AS text ORDER BY cause_id"
    rec_where = []
    if c.get("urgent_only"):
        rec_where.append("x.urgent = true")
    if c.get("rec_orgs"):
        rec_where.append(f"EXISTS {{ MATCH (x)-[:TO]->(o:Organization) WHERE o.name IN {_list(c['rec_orgs'])} }}")
    return cy + "\nMATCH (rep)-[:ISSUED]->(x:Recommendation)" + (" WHERE " + " AND ".join(rec_where) if rec_where else "") \
        + "\nOPTIONAL MATCH (x)-[:TO]->(o:Organization)" \
          "\nRETURN rep.report_id AS report_id, x.rec_id AS rec_id, x.number AS number, collect(o.name) AS orgs ORDER BY rec_id"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "final"])
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()]
    items = [i for i in items if i["set"] == args.set and (not args.only or i["id"] in args.only.split(","))]
    drv = driver()
    try:
        system = SYSTEM + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
        cat = catalog(drv)
        gen = CodexGenerator()

        def job(item):
            t0 = time.time()
            rec = _call(gen, system, build_user(item))
            raw = _parse(rec["raw"])
            if not raw:
                ex = {"status": "no_query", "rows": [], "error": "형식 깨짐"}
                out = {"id": item["id"], "conditions": None, "cypher": None, "raw": rec["raw"][:2000], **ex}
            else:
                cond, notes = clean(raw, cat)
                cy = build_cypher(cond, item.get("as_of"))
                ex = execute(drv, cy)
                out = {"id": item["id"], "conditions": cond, "notes": notes, "cypher": cy,
                       "interpretation": cond.get("interpretation", ""), "reason": cond.get("not_in_graph", ""), **ex}
            out.update(model_seconds=rec["seconds"], exec_seconds=round(time.time() - t0, 1))
            print(f"{item['id']:18} {out['status']:8} 행 {len(out['rows'])}", flush=True)
            return out

        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(job, items))
    finally:
        drv.close()
    path = ROOT / "evaluation/results" / f"t2c_{PROMPT_VERSION}_{args.set}.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
