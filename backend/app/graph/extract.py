"""관계 추출: 보고서의 결론·안전권고 절에서 원인과 권고를 뽑고, 권고가 어느 원인을 다루는지 잇는다.

LLM(gpt-6-luna, Codex CLI)은 정해진 JSON 틀에 맞춰 원문을 나누고 고르기만 한다. 무엇을 뽑을지, 무엇을 근거로 인정할지는
이 파일의 규칙이 정한다.

- 원인·권고 문장은 원문을 그대로 옮겨야 한다. 공백을 빼고 원문에 들어 있지 않으면 버린다(지어낸 문장 차단).
- 근거 조각 번호가 실제 그 문장을 담은 조각이 아니면 버린다.
- 권고→원인 연결은 권고 문장이 그 원인의 내용을 직접 다룰 때만 인정한다. 같은 보고서에 함께 나온다는 이유만으로
  잇지 않는다. 연결마다 짧은 이유를 남긴다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.extract [--only 269582,154301] [--workers 4]
출력: evaluation/results/graph_extract_{프롬프트 버전}.jsonl (보고서당 한 줄, 커밋해서 Luna 없이도 그래프를 다시 만들 수 있게
한다). 모델 응답은 data/processed/graph/cache/에 캐시.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.load import driver

PROMPT_VERSION = "graph-extract-v2"
# v1 → v2 (2026-12-05, 158건 전체 실행 뒤): 정답 표본·건수 질문과 무관한 입력 문제 두 가지를 고쳤다.
# 1) 기관 이름이 본문 없는 상위 절 제목("4.2 국가철도공단에 대하여")에만 있어 모델이 못 봤다 → 조각마다 절 경로 전체를 보인다.
# 2) 권고 첫 줄이 절 제목으로 잘려 나가 원문 대조에서 버려졌다 → 대조할 때 절 제목도 원문으로 본다. 끝의 마침표 차이는 무시한다.
# 수신기관을 못 찾은 권고는 버리지 않고 수신기관 미상으로 남긴다(v1은 46개를 버렸다).
OUT = ROOT / "data/processed/graph"
CACHE = OUT / "cache"
EXTRACTED = ROOT / "evaluation/results" / f"graph_extract_{PROMPT_VERSION}.jsonl"  # 그래프 적재의 입력. 커밋한다

SYSTEM = """너는 철도사고 조사보고서에서 원인과 안전권고를 표로 옮기는 작업자다. 아래 [원문 조각]만 본다.

할 일
1. causes: 보고서가 결정한 사고 원인을 옮긴다. "원인은 ~로 결정", "원인은 ~로 추정"처럼 원인을 밝힌 문장에서 가져온다.
   - kind: 주원인이면 "주원인", 기여 요인·간접 원인이면 "기여요인". 보고서가 둘을 나누지 않았으면 모두 "주원인".
   - 기여 요인이 ➊➋ 또는 1) 2)처럼 여러 개로 나열돼 있으면 하나씩 따로 옮긴다.
   - 조사 결과(3.1 같은 사실 나열)는 원인이 아니다. 원인을 밝힌 문장이 없으면 빈 목록.
2. recommendations: 안전권고를 항목 하나씩 옮긴다.
   - number: 원문의 항목 번호(예 "4.1.3", "2", "1.2"). 번호가 없으면 빈 문자열.
   - recipients: 권고를 받는 기관 이름을 원문 표기대로 목록으로. "한국철도공사 및 한국철도시설공단에 대하여"면 두 기관.
     기관 이름은 권고 머리말이나 조각의 절 경로("4.2 국가철도공단에 대하여")에 있다. 어디에도 없으면 빈 목록.
   - urgent: "긴급" 권고로 표시돼 있으면 true.
   - 같은 항목이 조각 경계 때문에 두 번 나오면 한 번만 옮긴다. 권고 앞의 머리말("~에 대하여 다음과 같이 권고한다")은 항목이 아니다.
3. links: 권고가 어느 원인을 다루는지 잇는다.
   - 권고 문장이 그 원인의 내용(같은 장치, 같은 행위, 같은 절차)을 직접 고치려는 것일 때만 잇는다.
   - 같은 보고서에 함께 나왔다는 것만으로 잇지 않는다. 확실하지 않으면 잇지 않는다. 어느 원인과도 안 이어지는 권고가 있어도 된다.
   - basis: 왜 이었는지 한 줄.

옮기는 규칙
- text는 원문 문장을 글자 그대로 옮긴다. 고치거나 줄이거나 합치지 않는다. 길면 앞부분부터 옮기되 문장 중간에서 끊지 않는다.
- chunk: 그 문장이 들어 있는 원문 조각 번호. 문장이 절 경로의 마지막 제목에서 시작해 본문으로 이어지면 그 조각.
- 원문에 없는 내용은 쓰지 않는다.

출력은 아래 JSON 하나만. 코드 블록이나 다른 말을 붙이지 않는다.
{"causes": [{"id": "C1", "kind": "주원인", "text": "...", "chunk": 3}],
 "recommendations": [{"id": "R1", "number": "4.1.1", "recipients": ["한국철도공사"], "urgent": false, "text": "...", "chunk": 5}],
 "links": [{"rec": "R1", "cause": "C1", "basis": "..."}]}"""


@dataclass
class Piece:
    chunk_id: str
    page: int
    section: str                # 절 경로 전체 ("4.안전권고 > 4.2 국가철도공단에대하여 > 4.2.1 …")
    text: str

    @property
    def checkable(self) -> str:
        """원문 대조용: 마지막 절 제목 + 본문. 권고 첫 줄이 절 제목으로 잘린 경우를 위해."""
        return self.section.split(" > ")[-1] + " " + self.text


def _norm(s: str) -> str:
    return re.sub(r"[\s　]+", "", s).rstrip(".。")


def pieces(drv, board_id: str) -> list[Piece]:
    with drv.session() as s:
        rows = s.run("""
            MATCH (r:Report {report_id: $b})-[:HAS_VERSION]->()-[:HAS_SECTION|HAS_SUBSECTION*1..]->(sec:Section)-[:HAS_CHUNK]->(c)
            WHERE sec.kind IN ['conclusion', 'recommendation']
            RETURN DISTINCT c.chunk_id AS id, c.page_start AS p, coalesce(sec.path, sec.heading) AS h,
                   c.text AS t, c.order AS o ORDER BY o""", b=board_id).data()
    return [Piece(r["id"], r["p"], r["h"].strip(), r["t"]) for r in rows]


def build_user(title: str, ps: list[Piece]) -> str:
    blocks = [f"[{i}] p.{p.page} · {p.section}\n{p.text}" for i, p in enumerate(ps, 1)]
    return f"[보고서]\n{title}\n\n[원문 조각]\n" + "\n\n".join(blocks)


def _call(gen, system: str, user: str) -> dict:
    key = hashlib.sha256(f"{gen.model}|{gen.effort}|{system}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    r = gen(system, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1)}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def _parse(raw: str) -> dict | None:
    s = raw.strip()
    try:
        return json.loads(s[s.find("{"):s.rfind("}") + 1])
    except (ValueError, json.JSONDecodeError):
        return None


def verify(out: dict, ps: list[Piece]) -> tuple[dict, list[str]]:
    """원문 그대로인지, 근거 조각이 맞는지 검사해 통과한 것만 남긴다. 버린 이유를 돌려준다."""
    whole = _norm(" ".join(p.checkable for p in ps))
    dropped: list[str] = []

    def keep(item: dict, what: str) -> bool:
        t = _norm(str(item.get("text", "")))
        if len(t) < 8 or t not in whole:
            dropped.append(f"{what} {item.get('id')}: 원문에 없음")
            return False
        i = item.get("chunk")
        if not isinstance(i, int) or not 1 <= i <= len(ps) or t[:20] not in _norm(ps[i - 1].checkable):
            hit = next((j for j, p in enumerate(ps, 1) if t[:20] in _norm(p.checkable)), None)
            if hit is None:
                dropped.append(f"{what} {item.get('id')}: 근거 조각 없음")
                return False
            item["chunk"] = hit  # 문장은 원문에 있으나 번호를 잘못 적음: 실제 조각으로 바로잡는다
        item["chunk_id"], item["page"] = ps[item["chunk"] - 1].chunk_id, ps[item["chunk"] - 1].page
        return True

    causes = [c for c in out.get("causes", []) if c.get("kind") in ("주원인", "기여요인") and keep(c, "원인")]
    recs, seen = [], set()
    for r in out.get("recommendations", []):
        if not keep(r, "권고"):
            continue
        r["recipients"] = [x for x in r.get("recipients") or [] if str(x).strip()]
        k = (r.get("number"), _norm(r["text"])[:30])
        if k in seen:
            dropped.append(f"권고 {r.get('id')}: 중복")
            continue
        seen.add(k)
        recs.append(r)
    # 권고 한 건은 번호 붙은 항목 하나다. 모델이 ①② 같은 세부 항목을 따로 나눠 같은 번호가 여러 개 나오면 하나로 합치고
    # 세부 항목은 parts에 남긴다(모델마다 나누는 정도가 달라 건수가 흔들리지 않게).
    merged, alias = [], {}
    for r in recs:
        key = (r.get("number"), tuple(sorted(r["recipients"])))
        head = next((m for m in merged if r.get("number") and (m.get("number"), tuple(sorted(m["recipients"]))) == key), None)
        if head is None:
            r["parts"] = [r["text"]]
            merged.append(r)
            alias[r["id"]] = r["id"]
        else:
            head["parts"].append(r["text"])
            head["urgent"] = head.get("urgent") or r.get("urgent")
            alias[r["id"]] = head["id"]
    recs = merged
    ids_c = {c["id"] for c in causes}
    links, seen_l = [], set()
    for l in out.get("links", []):
        if l.get("rec") in alias and l.get("cause") in ids_c and (alias[l["rec"]], l["cause"]) not in seen_l:
            seen_l.add((alias[l["rec"]], l["cause"]))
            links.append({**l, "rec": alias[l["rec"]]})
    return {"causes": causes, "recommendations": recs, "links": links}, dropped


def run_one(drv, gen, board_id: str, title: str) -> dict:
    ps = pieces(drv, board_id)
    if not ps:
        return {"board_id": board_id, "status": "결론·권고 절 없음", "causes": [], "recommendations": [], "links": []}
    rec = _call(gen, SYSTEM, build_user(title, ps))
    out = _parse(rec["raw"])
    if out is None:
        return {"board_id": board_id, "status": "형식 깨짐", "raw": rec["raw"][:2000],
                "causes": [], "recommendations": [], "links": []}
    clean, dropped = verify(out, ps)
    return {"board_id": board_id, "status": "ok", "seconds": rec["seconds"], "pieces": len(ps),
            "dropped": dropped, **clean}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    gen = CodexGenerator()
    drv = driver()
    try:
        with drv.session() as s:
            reports = {r["b"]: r["t"] for r in s.run("MATCH (r:Report) RETURN r.report_id AS b, r.title AS t").data()}
        ids = sorted(reports) if not args.only else args.only.split(",")

        def job(b):
            res = run_one(drv, gen, b, reports[b])
            print(f"{b}: {res['status']} 원인 {len(res['causes'])} 권고 {len(res['recommendations'])} "
                  f"연결 {len(res['links'])} 버림 {len(res.get('dropped', []))}", flush=True)
            return res

        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(job, ids))
    finally:
        drv.close()
    path = EXTRACTED
    if args.only and path.exists():  # 일부만 돌렸으면 기존 결과에 덮어쓴다
        old = {json.loads(l)["board_id"]: json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l}
        old.update({r["board_id"]: r for r in results})
        results = [old[k] for k in sorted(old)]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
