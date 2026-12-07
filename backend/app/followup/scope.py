"""v0 후속 문서의 권고 범위: 앞 문서를 이어받은 문서(정비 일지·점검표·규정 공문)가 앞 문서의 권고 가운데 어느 것을 다뤘나.

link.py(followup-link-v1)는 문서마다 그 기관의 권고 후보 최대 수십 개(다른 사고 권고 포함)에서 권고를 골랐다.
규칙 r3(link.scoped)로 앞 문서 범위 밖을 버리니 정밀도는 올랐지만, 넓은 후보 속에서 Luna가 놓친 권고가 많았다
(재현율 0.60, docs/research/rec_scope.md). 여기서는 후보를 앞 문서의 권고 범위로 좁혀 다시 고르게 한다.

- 순서: 날짜순. 계획서는 link.py가 고른 권고를 그대로 범위로 쓰고, 뒤 문서는 앞 문서(들)의 범위가 후보다.
- 검사: 후보 밖 rec_id는 버리고, quote가 본문에 글자 그대로 없으면 버린다(근거 없는 선택 차단).
- 아무것도 못 고르면 빈 목록이다. link.scoped가 그 문서를 '범위 미확인'(inherited)으로 표시한다.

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
from .docs import SynDoc, load_all
from .link import CACHE, LINKS, body, recommendations

PROMPT_VERSION = "followup-scope-v1"
SCOPES = ROOT / "evaluation/results" / f"followup_scope_{PROMPT_VERSION}.jsonl"

SYSTEM = """너는 철도 운영기관의 사내 후속 문서가 안전권고 가운데 어느 것을 실제로 다뤘는지 가리는 작업자다.
[문서]는 앞선 계획서나 작업 일지를 이어받은 문서(정비 작업 일지, 점검표, 규정 개정 공문)다. [후보 권고]는 앞 문서가 다룬 권고다.

1. 문서의 작업·점검·개정 내용이 직접 다룬 권고만 고른다. 앞 문서가 다룬 권고라고 해서 이 문서도 다뤘다고 보지 않는다.
2. 문서에 적힌 권고 번호는 틀리거나 빠져 있을 수 있으니 내용으로 판단한다.
3. 고른 권고마다 그 권고를 다뤘다는 문서 속 구절을 quote에 글자 그대로 옮긴다(20~80자, 표의 한 칸이나 한 문장 일부).
4. 어느 권고도 다뤘다고 판단할 수 없으면 빈 목록.

JSON 하나만 출력한다:
{"recs": [{"rec_id": "...", "quote": "...", "basis": "한 문장"}]}"""


def build_user(doc: SynDoc, cands: list[dict]) -> str:
    lines = [f"[문서] 문서번호 {doc.doc_no} · 작성 {doc.date} · 기관 {doc.org}", body(doc, 4000), "", "[후보 권고]"]
    for r in cands:
        lines.append(f"- rec_id {r['rec_id']} | 보고서 {r['report_no']} {r['title']} | 권고 {r['number'] or '번호 없음'}: "
                     f"{r['text'][:400]}")
    return "\n".join(lines)


def _norm(s: str) -> str:
    return re.sub(r"[\s|*·,.]+", "", s)


def verify(out: dict, doc: SynDoc, cands: list[dict]) -> tuple[list[dict], list[dict]]:
    ids = {r["rec_id"] for r in cands}
    text = _norm(doc.text)
    keep, dropped = [], []
    for r in out.get("recs") or []:
        q = str(r.get("quote") or "")
        ok = r.get("rec_id") in ids and len(_norm(q)) >= 6 and _norm(q) in text
        (keep if ok else dropped).append(r)
    return list({r["rec_id"]: r for r in keep}.values()), dropped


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
    links = {json.loads(l)["doc_id"]: json.loads(l) for l in LINKS.read_text(encoding="utf-8").splitlines() if l}
    drv = driver()
    try:
        recs = {r["rec_id"]: r for r in recommendations(drv)}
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
