"""v0 후속 문서의 권고 범위: 앞 문서를 이어받은 문서(정비 일지·점검표·규정 공문)가 앞 문서의 권고 가운데 어느 것을 다뤘나.

link.py(followup-link-v1)는 문서마다 그 기관의 권고 후보 최대 수십 개(다른 사고 권고 포함)에서 권고를 골랐다.
규칙 r3(link.scoped)로 앞 문서 범위 밖을 버리니 정밀도는 올랐지만, 넓은 후보 속에서 Luna가 놓친 권고가 많았다
(재현율 0.60, docs/research/rec_scope.md). 여기서는 후보를 앞 문서의 권고 범위로 좁혀 다시 고르게 한다.

- 순서: 날짜순. 계획서는 link.py가 고른 권고를 그대로 범위로 쓰고, 뒤 문서는 앞 문서(들)의 범위가 후보다.
- 검사: 후보 밖 rec_id는 버리고, quote가 본문에 글자 그대로 없으면 버린다(근거 없는 선택 차단).
- 아무것도 못 고르면 빈 목록이다. link.scoped가 그 문서를 '범위 미확인'(inherited)으로 표시한다.

followup-scope-v2 (2026-12-08):
- 앞 문서는 parent.py(followup-parent-v1)가 고른 것을 쓴다. 섞인 일지(0752)는 앞 문서가 둘이라 두 계획의 권고가 모두 후보다.
- 권고마다 인용을 여러 개(quotes) 받는다. 하나라도 본문에 있으면 남긴다.
- 점검표는 권고를 점검한 표의 행을 인용하게 하고, 인용이 든 행의 판정으로 권고별 판정(verdict)을 정한다(규칙).
  행 하나라도 미흡이면 미흡, 모두 적합이면 적합, 행을 못 찾으면 문서의 종합 판정. 미흡 행이 어느 권고에도
  배정되지 않았으면 나누지 않고 모든 권고에 종합 판정(진행돼 보이는 쪽 오류를 막는 보수 규칙). 종합 '미흡'이 그 점검표의 모든
  권고에 퍼지던 문제(261009: 교육 항목 적합인데 미흡)를 막는다.

followup-scope-v3 (2026-12-08):
- "다음 사항에 대해 개선할 것"처럼 세부 항목이 본문 밖에 있는 권고는 후보에 원문 청크의 세부 항목(- , ①, 가. 줄)을
  붙인다(`sub_items`). 267918 4.3.2(재난안전통신망·CCTV)를 다룬 일지 0400·점검표 0417이 권고 본문만으로는
  고를 수 없어 '범위 미확인'으로 남았다.

생성 설정(정답)과 파일 이름은 쓰지 않는다. 정답 대조는 check.py(rec_scope)가 한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.followup.scope [--workers 4]
출력: evaluation/results/followup_scope_{PROMPT_VERSION}.jsonl (문서당 한 줄, 커밋한다)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .docs import SynDoc, inspection_rows, load_all
from .link import CACHE, body, recommendations
from .parent import raw_links

PROMPT_VERSION = "followup-scope-v3"
SCOPES = ROOT / "evaluation/results" / f"followup_scope_{PROMPT_VERSION}.jsonl"
SCOPES_V2 = ROOT / "evaluation/results" / "followup_scope_followup-scope-v2.jsonl"
SCOPES_V1 = ROOT / "evaluation/results" / "followup_scope_followup-scope-v1.jsonl"   # 비교용(앞 문서 link-v1)

SYSTEM = """너는 철도 운영기관의 사내 후속 문서가 안전권고 가운데 어느 것을 실제로 다뤘는지 가리는 작업자다.
[문서]는 앞선 계획서나 작업 일지를 이어받은 문서(정비 작업 일지, 점검표, 규정 개정 공문)다. [후보 권고]는 앞 문서가 다룬 권고다.

1. 문서의 작업·점검·개정 내용이 직접 다룬 권고만 고른다. 앞 문서가 다룬 권고라고 해서 이 문서도 다뤘다고 보지 않는다.
2. 문서에 적힌 권고 번호는 틀리거나 빠져 있을 수 있으니 내용으로 판단한다.
3. 고른 권고마다 그 권고를 다뤘다는 문서 속 구절을 quotes에 글자 그대로 옮긴다(구절마다 20~80자, 표의 한 칸이나 한 문장 일부).
   점검표면 그 권고를 점검한 표의 행마다 한 구절씩(점검 항목 칸이나 결과 칸에서) 모두 옮긴다.
4. 어느 권고도 다뤘다고 판단할 수 없으면 빈 목록.

JSON 하나만 출력한다:
{"recs": [{"rec_id": "...", "quotes": ["...", "..."], "basis": "한 문장"}]}"""


_ITEM = re.compile(r"^\s*(?:[-‐–ㆍ·•]|[①-⑳]|[가-하]\.|\(\d+\)|\d+\))\s*")
_REC_NO = re.compile(r"^\s*\d+(?:\.\d+)+\.?\s")


def sub_items(text: str, chunk: str) -> list[str]:
    """권고 본문 바로 뒤에 이어지는 세부 항목 줄(다음 번호 권고 전까지). 본문을 청크에서 못 찾으면 빈 목록."""
    head = re.sub(r"\s+", "", text)[:30]
    lines = chunk.splitlines()
    for i, line in enumerate(lines):
        if head and head in re.sub(r"\s+", "", line):
            out = []
            for nxt in lines[i + 1:]:
                if _REC_NO.match(nxt) or not _ITEM.match(nxt):
                    break
                out.append(nxt.strip())
            return out
    return []


def rec_details(drv) -> dict[str, list[str]]:
    with drv.session() as s:
        rows = s.run("""MATCH (x:Recommendation)-[:EVIDENCE]->(c:Chunk)
                        RETURN x.rec_id AS rec_id, x.text AS text, collect(c.text) AS chunks""").data()
    out = {}
    for r in rows:
        for c in r["chunks"]:
            items = sub_items(r["text"] or "", c or "")
            if items:
                out[r["rec_id"]] = items
                break
    return out


def build_user(doc: SynDoc, cands: list[dict]) -> str:
    lines = [f"[문서] 문서번호 {doc.doc_no} · 작성 {doc.date} · 기관 {doc.org}", body(doc, 4000), "", "[후보 권고]"]
    for r in cands:
        lines.append(f"- rec_id {r['rec_id']} | 보고서 {r['report_no']} {r['title']} | 권고 {r['number'] or '번호 없음'}: "
                     f"{r['text'][:400]}")
        for item in r.get("items", [])[:8]:
            lines.append(f"    {item[:200]}")
    return "\n".join(lines)


def _norm(s: str) -> str:
    return re.sub(r"[\s|*·,.]+", "", s)


def verify(out: dict, doc: SynDoc, cands: list[dict]) -> tuple[list[dict], list[dict]]:
    ids = {r["rec_id"] for r in cands}
    text = _norm(doc.text)
    rows = [{**r, "n": _norm(r["row"])} for r in inspection_rows(doc.text)] if doc.kind == "inspection" else []
    keep, dropped = {}, []
    for r in out.get("recs") or []:
        qs = r.get("quotes") or ([r["quote"]] if r.get("quote") else [])
        good = [q for q in map(str, qs) if len(_norm(q)) >= 6 and _norm(q) in text]
        if r.get("rec_id") not in ids or not good:
            dropped.append(r)
            continue
        x = {"rec_id": r["rec_id"], "quote": good[0], "quotes": good, "basis": r.get("basis", "")}
        if doc.kind == "inspection":
            hit = [w for w in rows if any(_norm(q) in w["n"] for q in good)]
            x["items"] = [w["item"] for w in hit]
            x["verdict"] = ("미흡" if any(w["verdict"] == "미흡" for w in hit) else "적합") if hit else doc.verdict
        if r["rec_id"] in keep:   # 같은 권고가 두 번 나오면 인용을 합친다
            keep[r["rec_id"]]["quotes"] += good
        else:
            keep[r["rec_id"]] = x
    if rows:
        # 미흡 행이 어느 권고에도 배정되지 않았으면 그 미흡이 어느 권고 것인지 모른다. 나누지 않고 종합 판정을 쓴다
        # (268424 점검표: '계량기 교정 이력' 미흡 행을 Luna가 중량분포 권고 인용에서 빠뜨려 그 권고가 적합으로 보였다).
        claimed = {i for x in keep.values() for i in x["items"]}
        if any(w["verdict"] == "미흡" and w["item"] not in claimed for w in rows):
            for x in keep.values():
                x["verdict"], x["verdict_rule"] = doc.verdict, "미흡 항목이 권고에 배정되지 않아 종합 판정"
    return list(keep.values()), dropped


def _call(gen, user: str) -> dict:
    key = hashlib.sha256(f"{gen.model}|{gen.effort}|{SYSTEM}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"scope_{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    r = gen(SYSTEM, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1)}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    docs = {d.doc_id: d for d in load_all(("synthetic-v0",))}
    links = raw_links()
    drv = driver()
    try:
        details = rec_details(drv)
        recs = {r["rec_id"]: {**r, "items": details.get(r["rec_id"], [])} for r in recommendations(drv)}
    finally:
        drv.close()
    gen = CodexGenerator()
    scope: dict[str, list[str]] = {}
    results: dict[str, dict] = {}

    def parents(k: str) -> list[str]:
        return [] if docs[k].kind == "plan" else [f["doc_id"] for f in links[k]["follows"] if f["doc_id"] in docs]

    for k, d in docs.items():   # 계획서·앞 문서 없는 문서: link.py가 고른 그대로
        if not parents(k):
            scope[k] = [r["rec_id"] for r in links[k]["recs"]]

    def job(k: str) -> dict:
        d = docs[k]
        cand_ids = list(dict.fromkeys(r for p in parents(k) for r in scope.get(p, [])))
        cands = [recs[r] for r in cand_ids if r in recs]
        res = {"doc_id": k, "file": d.file, "doc_no": d.doc_no, "kind": d.kind, "candidates": cand_ids}
        if not cands:
            return {**res, "status": "후보 없음", "recs": []}
        raw = _call(gen, build_user(d, cands))
        s = raw["raw"].strip()
        try:
            out = json.loads(s[s.find("{"):s.rfind("}") + 1])
        except (ValueError, json.JSONDecodeError):
            return {**res, "status": "형식 깨짐", "recs": [], "raw": s[:1000], "seconds": raw["seconds"]}
        keep, dropped = verify(out, d, cands)
        return {**res, "status": "ok", "recs": keep, "dropped": dropped, "seconds": raw["seconds"]}

    pending = [k for k in docs if k not in scope]
    with ThreadPoolExecutor(args.workers) as pool:
        while pending:   # 앞 문서의 범위가 정해진 문서부터 한 단계씩
            ready = [k for k in pending if all(p in scope for p in parents(k))]
            if not ready:
                raise RuntimeError(f"앞 문서 범위가 정해지지 않는 문서: {pending}")
            for r in pool.map(job, ready):
                results[r["doc_id"]] = r
                # 못 고른 문서 뒤의 문서는 그 문서의 후보를 그대로 후보로 받는다(범위가 사라지지 않게)
                scope[r["doc_id"]] = [x["rec_id"] for x in r["recs"]] or r["candidates"]
                print(f"{r['doc_no']}: {r['status']} 후보 {len(r['candidates'])} 고름 {len(r['recs'])}", flush=True)
            pending = [k for k in pending if k not in scope]
    SCOPES.write_text("".join(json.dumps(results[k], ensure_ascii=False) + "\n" for k in sorted(results)), encoding="utf-8")
    print(f"저장: {SCOPES}")


if __name__ == "__main__":
    main()
