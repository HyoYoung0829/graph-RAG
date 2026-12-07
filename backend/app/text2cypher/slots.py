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

동적 few-shot (slots-v2, --fewshot K): [질문 → 조건 칸] 예시 모음(slots_examples.jsonl)에서
지금 질문(상황 + 앞 질문 + 질문)과 임베딩(KURE, query)이 가장 가까운 K개를 골라 질문 앞에 보여 준다.
예시는 평가 질문·결과를 보지 않은 별도 작성자가 그래프 설명만 보고 썼고, 코드로 실행해 검증했다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.slots --set dev [--fewshot 4]
해석·기간 검사 (slots-v3, --check): 해석에 적은 분기·반기와 기간 칸이 어긋나면 차이를 알려 주고 한 번 다시 받는다.

출력: evaluation/results/t2c_slots-v1_{세트}.jsonl, few-shot이면 t2c_slots-v2-fs{K}_{세트}.jsonl,
      검사를 켜면 t2c_slots-v3_{세트}.jsonl (score.py로 채점)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .gold import GOLD
from .run import _call, _parse, build_user, execute
from .schema import GLOSSARY, value_lists

PROMPT_VERSION = "slots-v1"
EXAMPLES = ROOT / "backend/app/text2cypher/slots_examples.jsonl"
EMB_CACHE = ROOT / "data/processed/t2c/example_embeddings.json"
SLOT_KEYS = ("target", "date_basis", "date_from", "date_to", "accident_type", "freight", "places", "lines",
             "report_nos", "rec_orgs", "cause_kind", "urgent_only", "final_only", "interpretation", "not_in_graph")
TARGETS = {"reports", "incidents", "causes", "recs"}
SLOT_ROWS = 5000   # 슬롯 쿼리는 ID 집합만 받는다. 권고 766건·원인 전체도 끊기지 않게 넉넉히 둔다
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


NAMED = ("places", "lines", "rec_orgs", "report_nos")
_NAMED_KO = {"places": "장소", "lines": "노선", "rec_orgs": "권고 수신기관", "report_nos": "보고서 번호"}


def unmatched(raw: dict | None, cond: dict | None) -> dict[str, list]:
    """사용자가 이름을 댔는데 그래프 값 목록에 하나도 없어 칸이 빈 것. {칸: 버린 값}.

    이 칸을 빈 채로 두면 조건이 사라져 전체(전국·모든 기관) 집계가 된다. 쿼리를 돌리지 않고 "그 이름으로 찾은 결과 없음"을 낸다.
    """
    if not raw or not cond:
        return {}
    return {k: missing for k in NAMED
            if (missing := sorted(set(raw.get(k) or []) - set(cond.get(k) or [])))}


def unmatched_note(miss: dict[str, list]) -> str:
    named = ", ".join(f"{_NAMED_KO[k]} {', '.join(map(repr, v))}" for k, v in miss.items())
    return f"그 이름으로 찾은 결과 없음: {named}은(는) 그래프 값 목록에 없어 조회하지 않았다(조건을 빼고 전체를 세지 않음)"


CARRY_VERSION = "slots-v5"   # v5: 보고서 번호·긴급·최종만 조건도 넘기고, 화물 아님(False)을 남김. v4: 앞 질문의 조건 + 기준 이어받기
CARRY_KEYS = ("target", "date_basis", "date_from", "date_to", "accident_type", "freight", "places", "lines",
              "report_nos", "rec_orgs", "cause_kind", "urgent_only", "final_only")
# 기간 기준을 바꾸라는 말. 이 말이 없으면 같은 기간을 묻는 이어진 질문은 앞 질문의 기준을 따른다.
_BASIS_WORDS = re.compile(r"발생|일어나|일어난|일어났|공개|발표|발간|기준")
_BASIS_NAME = {"published": "보고서 공개일", "accident": "사고 발생일"}


def carry_view(c: dict | None) -> dict:
    """다음 질문으로 넘길 조건. 빈 칸은 뺀다. freight=False는 "화물 아님"이라 남기고, urgent_only·final_only의 False는
    "거르지 않음"과 같아 뺀다."""
    if not c:
        return {}
    return {k: c[k] for k in CARRY_KEYS
            if c.get(k) not in (None, "", []) and not (c[k] is False and k != "freight")}


def inherit_basis(prev: dict | None, cond: dict, question: str) -> tuple[dict, str | None]:
    """slots-v4: 이어진 질문이 앞 질문과 같은 기간인데 기간 기준만 바뀌었고, 질문에 기준을 바꾸라는 말이 없으면 앞 기준으로 되돌린다.

    2026-12-06 화면 확인: "이번 분기 사고 통계"(공개일 기준 3건) 다음 "그중 화물열차 사고는 어디였어?"에서
    LLM이 '어디서 일어났나'로 읽어 발생일 기준으로 바꿨고 0건이 나왔다. 업무 용어집은 "그중"이면 앞 조건을 잇는다고 한다.
    """
    if not prev or not prev.get("date_basis") or not cond.get("date_basis"):
        return cond, None
    same_period = (cond.get("date_from"), cond.get("date_to")) == (prev.get("date_from"), prev.get("date_to"))
    if not same_period or cond["date_basis"] == prev["date_basis"] or _BASIS_WORDS.search(question or ""):
        return cond, None
    note = (f"앞 질문과 같은 기간인데 기간 기준이 {_BASIS_NAME[cond['date_basis']]}로 바뀌어, "
            f"기준을 바꾸라는 말이 없으므로 앞 질문의 {_BASIS_NAME[prev['date_basis']]} 기준을 이어받음")
    return {**cond, "date_basis": prev["date_basis"]}, note


CHECK_VERSION = "slots-v3"
_QUARTER = re.compile(r"(?:(\d{4})\s*년\s*)?([1-4])\s*분기")
_HALF = re.compile(r"(?:(\d{4})\s*년\s*)?(상|하)\s*반기")
_LAST_DAY = {3: 31, 6: 30, 9: 30, 12: 31}


def periods_in(text: str, year: str | None) -> list[tuple[str, str]]:
    """해석 글에 적힌 분기·반기를 (시작일, 끝일)로. 연도가 없으면 year를 쓴다(그것도 없으면 건너뛴다)."""
    out = []
    for m in _QUARTER.finditer(text or ""):
        y, q = m.group(1) or year, int(m.group(2))
        if y:
            end = q * 3
            out.append((f"{y}-{end - 2:02d}-01", f"{y}-{end:02d}-{_LAST_DAY[end]}"))
    for m in _HALF.finditer(text or ""):
        y = m.group(1) or year
        if y:
            out.append((f"{y}-01-01", f"{y}-06-30") if m.group(2) == "상" else (f"{y}-07-01", f"{y}-12-31"))
    return out


def period_mismatch(c: dict) -> str | None:
    """해석에 적은 분기·반기와 기간 칸(date_from~date_to)이 다르면 그 차이를 한 줄로, 같거나 해석에 기간이 없으면 None.

    s3-5(2026-12-06)에서 해석은 "2분기"인데 기간 칸은 3분기 날짜였다. 쿼리는 기간 칸으로 만들어지므로 둘이 어긋나면
    어느 한쪽이 틀렸다. 어느 쪽이 맞는지는 코드가 정하지 않고 LLM에게 다시 묻는다(check_and_retry).
    """
    year = (c.get("date_from") or c.get("date_to") or "")[:4] or None
    ps = periods_in(c.get("interpretation", ""), year)
    if not ps:
        return None
    want = (min(p[0] for p in ps), max(p[1] for p in ps))
    have = (c.get("date_from"), c.get("date_to"))
    if have == want:
        return None
    return f"해석에는 {want[0]} ~ {want[1]} 기간이 적혀 있는데 기간 칸은 {have[0]} ~ {have[1]}이다"


def check_and_retry(gen, system: str, user: str, cat: dict) -> dict:
    """slots-v3: 조건을 받아 해석·기간이 어긋나면 그 차이를 알려 주고 한 번만 다시 받는다.

    돌려주는 것: {raw, cond, notes, retried, mismatch, seconds}. 다시 받은 뒤에도 어긋나면 mismatch를 남긴다.
    """
    rec = _call(gen, system, user)
    raw = _parse(rec["raw"])
    seconds = rec["seconds"]
    if not raw:
        return {"raw": rec["raw"], "cond": None, "notes": ["형식 깨짐"], "retried": False, "mismatch": None,
                "seconds": seconds}
    cond, notes = clean(raw, cat)
    miss = period_mismatch(cond)
    retried = False
    if miss:
        retried = True
        fb = (user + "\n\n[앞 답의 문제] 앞서 낸 조건: " + json.dumps({k: raw.get(k) for k in SLOT_KEYS}, ensure_ascii=False)
              + f"\n{miss}. 질문과 기준일을 다시 읽고 기간을 바로 정해, 해석과 기간 칸이 같은 기간을 가리키게 JSON 하나만 다시 내라.")
        rec2 = _call(gen, system, fb)
        seconds += rec2["seconds"]
        raw2 = _parse(rec2["raw"])
        if raw2:
            cond, notes = clean(raw2, cat)
            notes = notes + [f"해석·기간 어긋나 다시 받음: {miss}"]
            raw, miss = raw2, period_mismatch(cond)
    return {"raw": raw, "cond": cond, "notes": notes, "retried": retried, "mismatch": miss, "seconds": seconds}


def build_cypher(c: dict, as_of: str | None) -> tuple[str, dict]:
    """조건 칸 → (Cypher, 매개변수). 칸 값은 글자로 이어 붙이지 않고 드라이버 매개변수($이름)로 넘긴다.

    값은 clean()이 값 목록과 대조했지만, LLM이 만든 글이 쿼리 문법에 섞일 길을 아예 두지 않는다(검사 16번).
    """
    where, params = [], {}
    if as_of:
        where.append("rep.published_date <= $as_of")
        params["as_of"] = as_of
    col = {"published": "rep.published_date", "accident": "i.accident_date"}.get(c.get("date_basis"))
    if col and c.get("date_from"):
        where.append(f"{col} >= $date_from")
        params["date_from"] = c["date_from"]
    if col and c.get("date_to"):
        where.append(f"{col} <= $date_to")
        params["date_to"] = c["date_to"]
    if c.get("accident_type"):
        where.append("i.accident_type CONTAINS $accident_type")
        params["accident_type"] = c["accident_type"]
    if c.get("freight") is not None:
        where.append("i.freight = $freight")
        params["freight"] = bool(c["freight"])
    if c.get("places"):
        where.append("EXISTS { MATCH (i)-[:AT]->(p:Place) WHERE p.name IN $places }")
        params["places"] = list(c["places"])
    if c.get("lines"):
        where.append("EXISTS { MATCH (i)-[:ON_LINE]->(l:Line) WHERE l.line_id IN $lines }")
        params["lines"] = list(c["lines"])
    if c.get("report_nos"):
        where.append("rep.report_no IN $report_nos")
        params["report_nos"] = list(c["report_nos"])
    if c.get("final_only"):
        where.append("rep.report_kind = '최종'")
    if c.get("rec_orgs"):
        params["rec_orgs"] = list(c["rec_orgs"])
        if c["target"] != "recs":
            where.append("EXISTS { MATCH (rep)-[:ISSUED]->(:Recommendation)-[:TO]->(o:Organization) WHERE o.name IN $rec_orgs }")
    cy = "MATCH (rep:Report)-[:ABOUT]->(i:Incident)" + ("\nWHERE " + "\n  AND ".join(where) if where else "")
    t = c["target"]
    if t in ("reports", "incidents"):
        return cy + "\nRETURN i.incident_id AS incident_id, collect(DISTINCT rep.report_id) AS report_ids, " \
                    "i.accident_date AS accident_date, i.title AS title ORDER BY accident_date", params
    if t == "causes":
        kind = "" if c.get("cause_kind") == "all" else " WHERE c.kind = '주원인'"
        return cy + f"\nMATCH (rep)-[:FOUND_CAUSE]->(c:Cause){kind}" \
                    "\nRETURN rep.report_id AS report_id, i.incident_id AS incident_id, c.cause_id AS cause_id, " \
                    "c.kind AS kind, c.text AS text ORDER BY cause_id", params
    rec_where = []
    if c.get("urgent_only"):
        rec_where.append("x.urgent = true")
    if c.get("rec_orgs"):
        rec_where.append("EXISTS { MATCH (x)-[:TO]->(o:Organization) WHERE o.name IN $rec_orgs }")
    return cy + "\nMATCH (rep)-[:ISSUED]->(x:Recommendation)" + (" WHERE " + " AND ".join(rec_where) if rec_where else "") \
        + "\nOPTIONAL MATCH (x)-[:TO]->(o:Organization)" \
          "\nRETURN rep.report_id AS report_id, x.rec_id AS rec_id, x.number AS number, collect(o.name) AS orgs ORDER BY rec_id", params


def query_text(item: dict) -> str:
    return " ".join([item.get("context") or "", *(item.get("previous") or []), item["question"]]).strip()


class FewShot:
    """예시 모음에서 지금 질문과 가장 비슷한 k개를 고른다. 예시 임베딩은 캐시한다."""

    def __init__(self, k: int) -> None:
        from ..ingest.stages.embed import Embedder
        self.k = k
        self.embedder = Embedder()
        self.examples = [json.loads(l) for l in EXAMPLES.read_text(encoding="utf-8").splitlines() if l.strip()]
        cache = json.loads(EMB_CACHE.read_text(encoding="utf-8")) if EMB_CACHE.exists() else {}
        keys = [hashlib.sha256(query_text(e).encode()).hexdigest()[:16] for e in self.examples]
        missing = [i for i, key in enumerate(keys) if key not in cache]
        if missing:
            vecs = self.embedder([query_text(self.examples[i]) for i in missing], "query")
            for i, v in zip(missing, vecs):
                cache[keys[i]] = v
            EMB_CACHE.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(EMB_CACHE, json.dumps(cache))
        self.vecs = [cache[key] for key in keys]

    @staticmethod
    def _cos(a, b) -> float:
        return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))

    def pick(self, item: dict) -> list[dict]:
        qv = self.embedder([query_text(item)], "query")[0]
        ranked = sorted(range(len(self.examples)), key=lambda i: -self._cos(qv, self.vecs[i]))
        return [self.examples[i] for i in ranked[:self.k]]


def render_examples(examples: list[dict]) -> str:
    parts = []
    for n, e in enumerate(examples, 1):
        head = build_user({k: e.get(k) for k in ("question", "as_of", "context", "previous")})
        slots = {k: e["slots"].get(k) for k in SLOT_KEYS}
        parts.append(f"(예시 {n})\n{head}\n→ {json.dumps(slots, ensure_ascii=False)}")
    return ("[비슷한 질문의 예시] 아래는 다른 질문을 조건 칸으로 옮긴 예시다. 옮기는 방식만 참고하고, "
            "값은 지금 질문에 맞게 정한다.\n\n" + "\n\n".join(parts) + "\n\n[지금 옮길 질문]\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "final"])
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--fewshot", type=int, default=0, help="예시 몇 개를 보여 줄지 (0이면 slots-v1)")
    ap.add_argument("--check", action="store_true", help="해석·기간 어긋남을 검사해 한 번 다시 받는다 (slots-v3)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    version = f"slots-v2-fs{args.fewshot}" if args.fewshot else PROMPT_VERSION
    if args.check:
        version = CHECK_VERSION + (f"-fs{args.fewshot}" if args.fewshot else "")
    items = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()]
    items = [i for i in items if i["set"] == args.set and (not args.only or i["id"] in args.only.split(","))]
    drv = driver()
    try:
        system = SYSTEM + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
        cat = catalog(drv)
        gen = CodexGenerator()
        fs = FewShot(args.fewshot) if args.fewshot else None

        def job(item):
            t0 = time.time()
            shown = fs.pick(item) if fs else []
            user = (render_examples(shown) if shown else "") + build_user(item)
            if args.check:
                r = check_and_retry(gen, system, user, cat)
                rec, raw = {"raw": json.dumps(r["raw"], ensure_ascii=False) if r["cond"] else r["raw"],
                            "seconds": r["seconds"]}, r["cond"] and r["raw"]
            else:
                rec = _call(gen, system, user)
                raw = _parse(rec["raw"])
            if not raw:
                ex = {"status": "no_query", "rows": [], "error": "형식 깨짐"}
                out = {"id": item["id"], "conditions": None, "cypher": None, "raw": rec["raw"][:2000], **ex}
            else:
                cond, notes = (r["cond"], r["notes"]) if args.check else clean(raw, cat)
                cy, params = build_cypher(cond, item.get("as_of"))
                miss = unmatched(raw, cond)
                ex = ({"status": "unmatched", "rows": [], "error": unmatched_note(miss), "truncated": False} if miss
                      else execute(drv, cy, params, max_rows=SLOT_ROWS))
                out = {"id": item["id"], "conditions": cond, "notes": notes, "cypher": cy, "params": params,
                       "interpretation": cond.get("interpretation", ""), "reason": cond.get("not_in_graph", ""), **ex}
            out.update(model_seconds=rec["seconds"], exec_seconds=round(time.time() - t0, 1),
                       examples=[e["id"] for e in shown])
            print(f"{item['id']:18} {out['status']:8} 행 {len(out['rows'])}", flush=True)
            return out

        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(job, items))
    finally:
        drv.close()
    path = ROOT / "evaluation/results" / f"t2c_{version}_{args.set}.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
