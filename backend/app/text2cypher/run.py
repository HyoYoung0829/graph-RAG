"""Text2Cypher 실행: 질문 → 모델이 Cypher 생성 → 읽기 전용으로 실행 → 결과 저장.

안전장치
- 쓰기 절(CREATE, MERGE, SET, DELETE, REMOVE, DROP, LOAD CSV, CALL 등)이 있으면 실행하지 않는다.
- 읽기 트랜잭션(execute_read)에서 시간 제한을 두고 실행한다. 결과는 MAX_ROWS행까지만 가져온다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.run --set dev [--only time-01,time-02]
    정답 Cypher로 실행·채점 경로만 확인: --gold-as-pred (모델을 부르지 않는다)
출력: evaluation/results/t2c_{프롬프트 버전}_{세트}.jsonl. 모델 응답은 data/processed/t2c/cache/에 캐시.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from neo4j import unit_of_work

from ..answer.generate import USAGE, generator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .gold import GOLD
from .schema import describe

PROMPT_VERSION = "t2c-v4"  # v4: v3 + 업무 용어집(schema.GLOSSARY). v3: v2에서 규칙 5만 바꿈(용어집이 빠진 채 돎). v2: 규칙 3·6 보강, 8 추가, 보고서 번호 형식
CACHE = ROOT / "data/processed/t2c/cache"
MAX_ROWS = 500
TIMEOUT_S = 15
WRITE = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|LOAD\s+CSV|CALL|FOREACH|GRANT|REVOKE)\b", re.I)

SYSTEM_RULES = """너는 철도사고 그래프에 대한 질문을 Neo4j Cypher 읽기 쿼리 하나로 바꾸는 작업자다.

규칙
1. 읽기만 한다. MATCH, OPTIONAL MATCH, WHERE, WITH, UNWIND, RETURN, ORDER BY, LIMIT와 집계 함수만 쓴다.
2. [기준일]이 있으면 그날까지 공개된 보고서(Report.published_date <= 기준일)만 쓴다. 그 뒤에 공개된 보고서의 원인·권고·차량은 쓰지 않는다.
3. 결과에는 근거가 되는 ID 열을 반드시 넣는다: report_id, incident_id, cause_id, rec_id 중 답에 해당하는 것.
   몇 건인지 묻는 질문도 count만 내지 말고 세는 대상의 ID 목록을 함께 낸다.
   원인·권고 내용을 낼 때는 그 cause_id·rec_id를 함께 낸다(collect(c.text)처럼 글만 모으지 않는다).
   사고를 낼 때는 그 사고를 다룬 report_id도 함께 낸다.
4. 조건 값은 [값 목록]의 값을 글자 그대로 쓴다. 장소·기관 이름은 목록에서 가장 가까운 값을 고른다.
5. 질문이 모호하면 먼저 [업무 용어집]의 뜻을 따른다. 용어집에 없으면 업무 담당자가 가장 흔히 뜻할 해석 하나를 고른다. 어느 쪽이든 interpretation에 밝힌다.
6. 그래프로 전혀 답할 수 없는 질문(그래프에 없는 정보)이면 cypher를 null로 두고 reason에 이유를 쓴다.
   일부만 답할 수 있으면 null로 두지 말고 답할 수 있는 부분을 조회한 뒤, 빠진 부분을 reason에 쓴다.
7. Cypher 25 문법을 지킨다. 집계 뒤 ORDER BY에는 RETURN의 별칭을 쓴다. 결과 열에는 AS로 이름을 붙인다.
8. 한 경로 패턴 안에서 같은 변수를 두 번 쓰지 않는다(예: (i)-[:AT]->(p)<-[:AT]-(i)는 서로 다른 관계 두 개를 요구해 결과가 빈다).
   한 노드에 관계를 여럿 걸 때는 쉼표로 나눈 패턴이나 MATCH를 따로 쓴다.

출력은 아래 JSON 하나만. 코드 블록이나 다른 말을 붙이지 않는다.
{"cypher": "MATCH ... RETURN ...", "interpretation": "질문을 어떻게 읽었는지 한 줄", "reason": ""}"""


def build_user(item: dict) -> str:
    parts = []
    if item.get("as_of"):
        parts.append(f"[기준일]\n{item['as_of']}")
    if item.get("context"):
        parts.append(f"[사용자 상황]\n{item['context']}")
    if item.get("previous"):
        parts.append("[같은 대화의 앞 질문]\n" + "\n".join(f"- {q}" for q in item["previous"]))
    if item.get("previous_conditions"):   # slots-v4: 앞 질문에서 실제로 정한 조건(대화 이어받기)
        parts.append("[앞 질문에서 정한 조건]\n" + json.dumps(item["previous_conditions"], ensure_ascii=False)
                     + "\n앞 질문을 잇는 질문이면 이 값을 그대로 이어받고, 이번 질문이 분명히 바꾸라는 칸만 바꾼다.")
    parts.append(f"[질문]\n{item['question']}")
    return "\n\n".join(parts)


def _parse(raw: str) -> dict | None:
    s = raw.strip()
    try:
        return json.loads(s[s.find("{"):s.rfind("}") + 1])
    except (ValueError, json.JSONDecodeError):
        pass
    try:   # 완전한 JSON 뒤에 글자가 더 붙은 응답(2026-12-07 hold-03: 끝에 '"}'가 더 붙음)은 앞의 객체 하나만 읽는다
        obj, _ = json.JSONDecoder().raw_decode(s[s.find("{"):])
        return obj if isinstance(obj, dict) else None
    except (ValueError, json.JSONDecodeError):
        return None


def _call(gen, system: str, user: str) -> dict:
    # codex 캐시 키는 예전 그대로 두고, 다른 호출 방식(openai)은 이름을 넣어 같은 모델 이름이라도 섞이지 않게 한다
    name = "" if gen.name == "codex" else f"{gen.name}|"
    key = hashlib.sha256(f"{name}{gen.model}|{gen.effort}|{system}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"{key}.json"
    if path.exists():
        rec = json.loads(path.read_text(encoding="utf-8"))
        USAGE.hit(rec)
        return rec
    r = gen(system, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1), "usage": r.usage}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def execute(drv, cypher: str, params: dict | None = None, max_rows: int = MAX_ROWS) -> dict:
    """읽기 전용 실행. {status: ok|blocked|error, rows, error, truncated}

    max_rows에서 끊었으면 truncated=True다. 끊긴 결과를 전체처럼 쓰지 않도록 부르는 쪽이 알린다.
    """
    if WRITE.search(re.sub(r"'[^']*'|\"[^\"]*\"", "''", cypher)):  # 문자열 안의 단어는 보지 않는다
        return {"status": "blocked", "rows": [], "error": "쓰기 절이 있어 실행하지 않음", "truncated": False}

    @unit_of_work(timeout=TIMEOUT_S)
    def work(tx):
        res = tx.run(cypher, params or {})
        rows = []
        for rec in res:
            if len(rows) >= max_rows:   # 한 행 더 있으면 잘린 것
                return rows, True
            rows.append(rec.data())
        return rows, False

    try:
        with drv.session() as s:
            rows, truncated = s.execute_read(work)
        return {"status": "ok", "rows": rows, "error": "", "truncated": truncated}
    except Exception as e:  # 문법 오류, 시간 초과 등
        return {"status": "error", "rows": [], "error": f"{type(e).__name__}: {str(e)[:300]}", "truncated": False}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "final"])
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--gold-as-pred", action="store_true")
    ap.add_argument("--out", help="결과 파일 이름(evaluation/results 아래). 없으면 t2c_{버전}_{세트}.jsonl")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()]
    items = [i for i in items if i["set"] == args.set and (not args.only or i["id"] in args.only.split(","))]
    drv = driver()
    try:
        system = SYSTEM_RULES + "\n\n" + describe(drv)
        gen = None if args.gold_as_pred else generator()

        def job(item):
            t0 = time.time()
            if args.gold_as_pred:
                pred = {"cypher": item["cypher"], "interpretation": "정답 Cypher", "reason": ""}
                raw, secs = "", 0.0
            else:
                rec = _call(gen, system, build_user(item))
                raw, secs = rec["raw"], rec["seconds"]
                pred = _parse(raw) or {"cypher": None, "interpretation": "", "reason": "형식 깨짐"}
            cy = pred.get("cypher")
            ex = execute(drv, cy) if cy else {"status": "no_query", "rows": [], "error": pred.get("reason", "")}
            out = {"id": item["id"], "cypher": cy, "interpretation": pred.get("interpretation", ""),
                   "reason": pred.get("reason", ""), "model_seconds": secs, "exec_seconds": round(time.time() - t0, 1),
                   **ex}
            if not pred and raw:
                out["raw"] = raw[:2000]
            print(f"{item['id']:18} {ex['status']:8} 행 {len(ex['rows'])}", flush=True)
            return out

        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(job, items))
    finally:
        drv.close()
    tag = "gold" if args.gold_as_pred else PROMPT_VERSION
    path = ROOT / "evaluation/results" / (args.out or f"t2c_{tag}_{args.set}.jsonl")
    if args.only and path.exists():
        old = {json.loads(l)["id"]: json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l}
        old.update({r["id"]: r for r in results})
        results = list(old.values())
    path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
