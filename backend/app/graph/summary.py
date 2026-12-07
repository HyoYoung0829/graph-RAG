"""그래프 화면용 한 줄 요약: 원인·권고 노드에 short_name을 붙인다.

그래프 화면은 원인·권고 이름을 원문 앞 40자로 잘라 보여 줘 문장 중간에서 끊겼다. Luna(gpt-6-luna, Codex CLI)가
20자 안팎의 한 줄 요약을 쓰고, 규칙이 원문에 없는 숫자·영문 약어·기관 이름이 들어간 요약을 거른다. 걸린 항목은
문제를 알려 주고 한 번 더 쓰게 한다. 그래도 걸리면 요약을 비워 화면은 원문 앞 40자를 쓴다.

검색·답변에는 쓰지 않는다. 화면 표시용이다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.summary [--batch 20] [--workers 3] [--apply]
- 모델 응답은 data/processed/graph/cache/에 묶음마다 캐시한다. 중단(Codex 5시간 한도 등) 뒤 같은 명령으로 이어 돌린다.
- 출력: evaluation/results/graph_summary_{프롬프트 버전}.jsonl (커밋한다. load.py가 그래프를 다시 만들 때 이 파일을 다시 붙인다)
- --apply: 생성 없이 파일만 Neo4j에 적재한다(short_name, short_name_version). 원문이 바뀐 노드에는 붙이지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .extract import _call, _parse
from .orgs import RULES

PROMPT_VERSION = "graph-summary-v1"
SUMMARY = ROOT / "evaluation/results" / f"graph_summary_{PROMPT_VERSION}.jsonl"
MAX_LEN = 30          # 검사 기준. 목표는 20자 안팎
LIMIT_HINTS = ("usage limit", "rate limit", "limit reached", "try again", "quota", "429")

SYSTEM = """너는 철도사고 조사보고서의 원인·안전권고 문장을 그래프 화면에 보일 한 줄 이름으로 줄이는 작업자다.

규칙
- 항목마다 20자 안팎(공백 포함 15~24자)의 한국어 한 줄. 문장 부호로 끝내지 않는다.
- 원문에 없는 내용을 넣지 않는다. 원문에 없는 기관 이름, 숫자, 영문 약어, 사실을 쓰지 않는다.
  원문에 있는 숫자·약어·기관 이름도 이름을 알아보는 데 꼭 필요할 때만 쓴다.
- 원인: 무엇이 어떻게 잘못됐는지 드러나게 명사형으로 끝낸다(예 "진로 취소 후 미재설정", "ATS 지상자 이격 거리 미확보").
- 권고: 무엇을 하라는지 드러나게 "~ 강화", "~ 개선", "~ 검토", "~ 마련"처럼 할 일로 끝낸다(예 "임의 퇴행 방지 교육 강화").
- 원문의 띄어쓰기 오류는 바로잡아 쓴다.

출력은 아래 JSON 하나만. 입력의 id를 모두, 그대로 쓴다. 코드 블록이나 다른 말을 붙이지 않는다.
{"items": [{"id": "...", "short": "..."}]}"""

# 기관 이름 모양. '공사'는 건설 공사와 겹쳐 '철도공사'·'교통공사'처럼 앞말이 있을 때만 기관으로 본다.
ORG_PATTERNS = [p.replace("|^공사$", "") for _, p, _ in RULES] + [
    r"[가-힣]*(공단|위원회|교통부|철도청)", r"[가-힣]*(철도|교통|도시철도)공사", r"코레일|에스알|SR(?![A-Z])"]


def _sq(s: str) -> str:
    return re.sub(r"[\s　]+", "", s)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def problems(short: str, source: str) -> list[str]:
    """요약을 원문과 대조해 문제를 돌려준다. 빈 값·길이 초과·원문에 없는 숫자/영문 약어/기관 이름."""
    s = (short or "").strip()
    if not s:
        return ["빈 값"]
    out = []
    if len(s) > MAX_LEN:
        out.append(f"길이 {len(s)}자 > {MAX_LEN}")
    src = _sq(source)
    src_up = src.upper()
    for tok in re.findall(r"\d+(?:[.,]\d+)*", s):
        if tok not in src:
            out.append(f"원문에 없는 숫자 '{tok}'")
    for tok in re.findall(r"[A-Za-z][A-Za-z\-]*", s):
        if tok.upper() not in src_up:
            out.append(f"원문에 없는 영문 '{tok}'")
    for word in s.split():
        for pat in ORG_PATTERNS:
            for m in re.finditer(pat, word):
                if m.group(0) not in src:
                    out.append(f"원문에 없는 기관 '{m.group(0)}'")
    return out


def items(drv) -> list[dict]:
    with drv.session() as s:
        rows = s.run("""
            MATCH (n) WHERE n:Cause OR n:Recommendation
            RETURN labels(n)[0] AS label, coalesce(n.cause_id, n.rec_id) AS id, n.text AS text, n.kind AS kind
            ORDER BY label, id""").data()
    return [r for r in rows if r["text"]]


def build_user(label: str, batch: list[dict], notes: dict[str, list[str]] | None = None) -> str:
    what = "원인" if label == "Cause" else "안전권고"
    lines = []
    for r in batch:
        lines.append(f"- id: {r['id']}\n  {what}: {r['text']}")
        if notes and notes.get(r["id"]):
            lines.append(f"  (앞서 쓴 요약의 문제: {'; '.join(notes[r['id']])} → 고쳐 쓴다)")
    return f"[항목 종류] {what}\n\n[항목]\n" + "\n".join(lines)


class LimitReached(RuntimeError):
    pass


def summarize(gen, label: str, batch: list[dict], notes=None) -> dict[str, str]:
    try:
        rec = _call(gen, SYSTEM, build_user(label, batch, notes))
    except RuntimeError as e:
        if any(h in str(e).lower() for h in LIMIT_HINTS):
            raise LimitReached(str(e)) from e
        raise
    out = _parse(rec["raw"]) or {}
    return {str(x.get("id")): str(x.get("short") or "").strip() for x in out.get("items", []) if isinstance(x, dict)}


def chunks(xs: list, n: int) -> list[list]:
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def generate(rows: list[dict], batch: int, workers: int) -> list[dict]:
    gen = CodexGenerator()
    jobs = [(lab, b) for lab in ("Cause", "Recommendation")
            for b in chunks([r for r in rows if r["label"] == lab], batch)]

    def first(job):
        lab, b = job
        return summarize(gen, lab, b)

    shorts: dict[str, str] = {}
    with ThreadPoolExecutor(workers) as pool:
        for i, got in enumerate(pool.map(first, jobs), 1):
            shorts.update(got)
            print(f"묶음 {i}/{len(jobs)}", flush=True)
    by_id = {r["id"]: r for r in rows}
    bad = {i: problems(shorts.get(i, ""), by_id[i]["text"]) for i in by_id}
    bad = {i: p for i, p in bad.items() if p}
    retried = set(bad)
    print(f"1차 검사 걸림 {len(bad)}개 → 다시 쓰기", flush=True)
    for lab in ("Cause", "Recommendation"):
        redo = [by_id[i] for i in sorted(bad) if by_id[i]["label"] == lab]
        for b in chunks(redo, batch):
            got = summarize(gen, lab, b, {r["id"]: bad[r["id"]] for r in b})
            shorts.update({k: v for k, v in got.items() if k in by_id})
    out = []
    for r in rows:
        s = shorts.get(r["id"], "")
        p = problems(s, r["text"])
        out.append({"id": r["id"], "label": r["label"], "text_hash": text_hash(r["text"]),
                    "short_name": "" if p else s, "draft": s if p else None, "problems": p,
                    "retried": r["id"] in retried})
    return out


def load_file() -> list[dict]:
    return [json.loads(l) for l in SUMMARY.read_text(encoding="utf-8").splitlines() if l] if SUMMARY.exists() else []


APPLY = """
UNWIND $rows AS r
MATCH (n) WHERE (n:Cause AND n.cause_id = r.id) OR (n:Recommendation AND n.rec_id = r.id)
WITH n, r WHERE n.text IS NOT NULL
SET n.short_name = r.short_name, n.short_name_version = $v
RETURN count(n) AS c
"""
CLEAR = "MATCH (n) WHERE (n:Cause OR n:Recommendation) AND n.short_name IS NOT NULL REMOVE n.short_name, n.short_name_version"


def apply(session, rows: list[dict] | None = None) -> int:
    """파일의 요약을 노드에 붙인다. 원문 해시가 같고 검사를 통과한 것만. 다시 돌려도 같은 결과."""
    rows = load_file() if rows is None else rows
    if not rows:
        return 0
    texts = {r["id"]: r["text"] for r in session.run(
        "MATCH (n) WHERE n:Cause OR n:Recommendation RETURN coalesce(n.cause_id, n.rec_id) AS id, n.text AS text").data()}
    ok = [{"id": r["id"], "short_name": r["short_name"]} for r in rows
          if r.get("short_name") and r["id"] in texts and texts[r["id"]] and text_hash(texts[r["id"]]) == r["text_hash"]]
    session.run(CLEAR)
    return session.run(APPLY, rows=ok, v=PROMPT_VERSION).single()["c"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=20)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--apply", action="store_true", help="생성 없이 파일만 Neo4j에 적재")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    drv = driver()
    try:
        if not args.apply:
            rows = items(drv)
            try:
                out = generate(rows, args.batch, args.workers)
            except LimitReached as e:
                print(f"Codex 사용 한도에 걸려 멈춤. 한도가 풀린 뒤 같은 명령으로 이어 돌린다(캐시 사용).\n{str(e)[-300:]}")
                sys.exit(2)
            SUMMARY.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
            failed = [r for r in out if r["problems"]]
            print(f"저장: {SUMMARY} · 전체 {len(out)} · 요약 있음 {len(out) - len(failed)} · 검사 실패 {len(failed)}")
        with drv.session() as s:
            print(f"Neo4j 적재: {apply(s)}개")
    finally:
        drv.close()


if __name__ == "__main__":
    main()
