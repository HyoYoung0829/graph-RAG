"""v0 후속 문서의 앞 문서 고르기 (followup-parent-v1, 2026-12-08).

link.py(followup-link-v1)는 권고와 앞 문서를 한 번에 골랐다. 앞 문서에서 두 가지가 틀렸다.
- 261010 연쇄 일지 0888이 비슷한 사고(259542)의 계획서 0649를 앞 문서로 골랐다. 올바른 계획서 0716도 후보에 있었다.
  둘 다 화차 베어링·축상발열 검지설비를 다뤄 주제만으로는 구별되지 않는다.
- 후보가 종류를 가리지 않고 유사도 상위 6개라, 같은 기관 일지·점검표가 많으면 계획서가 밀려났다(0964, 0806, 0556은 빈 목록).
- 한 일지가 두 연쇄의 작업을 함께 적은 경우(0752: 오이도역 장비 작업 + 분당선 케이블헤드 작업) 다른 연쇄 계획서는
  문서 전체 유사도로는 후보에 못 들었다.

이 모듈이 바꾸는 것:
1. 후보는 업무 흐름의 종류만: 규정 공문 → 계획서, 정비 일지 → 계획서·규정 공문·점검표(미흡 뒤 재정비), 점검표 → 정비 일지.
   같은 기관, 날짜가 이 문서 이전. 문서 전체 유사도 상위 6 ∪ 문서 조각(문단·표 행) 하나와의 최대 유사도 상위 3
   (섞인 일지의 일부 행만 다른 연쇄인 경우) ∪ 본문이 인용한 번호(앞머리·연도 같고 일련번호 15 이내 포함).
2. Luna가 고른 앞 문서마다 현재 문서 구절(current_quote)과 앞 문서의 대응 구절(prior_quote)을 글자 그대로 옮기게 한다.
   둘 중 하나라도 원문에 없으면 버린다. 공통 주제가 아니라 같은 구체 조치가 양쪽에 있어야 한다.
   고른 앞 문서가 모두 인용 불일치로 버려지면, 어느 구절이 어디에 없었는지만 알리고 한 번 다시 묻는다.
3. 여러 앞 문서는 현재 문서의 서로 다른 부분이 서로 다른 앞 문서를 이을 때만 둔다. 두 앞 문서가 같은 현재 구절에
   걸리면(구절이 겹치면) 대응 구절의 글자 겹침이 큰 하나만 남긴다.

생성 설정(정답)과 파일 이름은 쓰지 않는다. 정답 대조는 check.py가 한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.followup.parent [--workers 4]
출력: evaluation/results/followup_parent_{PROMPT_VERSION}.jsonl (문서당 한 줄, 커밋한다)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from .docs import SynDoc, load_all
from .link import CACHE, LINKS, Vectors, _cos, _near, body

PROMPT_VERSION = "followup-parent-v1"
PARENTS = ROOT / "evaluation/results" / f"followup_parent_{PROMPT_VERSION}.jsonl"
TOP_DOCS, TOP_PART = 6, 3
PARENT_KINDS = {"regulation": {"plan"}, "maintenance": {"plan", "regulation", "inspection"},
                "inspection": {"maintenance"}}

SYSTEM = """너는 철도 운영기관의 사내 후속 문서가 어느 앞 문서를 이어받았는지 가리는 작업자다.
[문서]는 정비 작업 일지, 점검표, 규정 개정 공문 가운데 하나다. [후보 앞 문서]는 같은 기관이 그보다 먼저 쓴 문서다.
업무 흐름: 계획서가 조치 항목을 정하면 규정 공문이 규정을 고치고 정비 일지가 현장 작업을 하며, 점검표가 작업 일지를
점검한다. 점검표가 미흡이면 재정비 일지가 그 점검표를 이어받는다.

1. 이 문서가 실제로 수행·점검·개정한 내용이 후보의 조치 항목(또는 작업·점검 내용)과 구체적으로 맞는 후보만 고른다.
   같은 설비·같은 주제를 다룬다는 것만으로는 고르지 않는다. 후보 여럿이 비슷하면 조치의 세부(대상, 방법, 기준,
   기록 항목, 수량, 날짜)가 더 많이 맞는 하나를 고른다.
2. 문서가 후보의 문서번호를 근거로 적었으면 그 후보다. 번호가 조금 틀렸을 수 있으니 내용과 날짜로 확인한다.
3. 한 문서가 서로 다른 계획의 작업을 함께 적었으면(작업 행마다 다른 계획) 그 계획들을 모두 고른다. 이때 후보마다
   현재 문서의 서로 다른 구절을 근거로 댄다.
4. 고른 후보마다 current_quote(현재 문서에서, 20~120자)와 prior_quote(그 후보 문서에서, 20~120자)를 글자 그대로 옮긴다.
   두 구절은 같은 구체 조치를 가리켜야 한다.
5. 맞는 후보가 없으면 빈 목록. 후보에 없는 번호를 지어내지 않는다.

JSON 하나만 출력한다:
{"follows": [{"doc_no": "...", "current_quote": "...", "prior_quote": "...", "basis": "한 문장"}]}"""


def candidates(i: int, docs: list[SynDoc], doc_vecs: np.ndarray, q_vecs: np.ndarray,
               part_vecs: list[np.ndarray]) -> list[SynDoc]:
    doc = docs[i]
    kinds = PARENT_KINDS.get(doc.kind or "", set())
    idx = [j for j, d in enumerate(docs) if d.org == doc.org and d.doc_id != doc.doc_id and d.date and doc.date
           and d.date <= doc.date and d.kind in kinds]
    if not idx:
        return []
    whole = _cos(q_vecs[i], doc_vecs[idx])
    chosen = [idx[k] for k in np.argsort(-whole)[:TOP_DOCS]]
    if len(part_vecs[i]):
        part = np.max(np.stack([_cos(q, doc_vecs[idx]) for q in part_vecs[i]]), axis=0)
        chosen += [idx[k] for k in np.argsort(-part)[:TOP_PART] if idx[k] not in chosen]
    for j in idx:
        if j not in chosen and any(docs[j].doc_no == c or _near(docs[j].doc_no, c) for c in doc.cites):
            chosen.append(j)
    return sorted((docs[j] for j in chosen), key=lambda d: (d.date, d.doc_no))


def build_user(doc: SynDoc, cands: list[SynDoc]) -> str:
    lines = [f"[문서] 문서번호 {doc.doc_no} · 작성 {doc.date} · 종류 {doc.kind}", body(doc, 4000), "", "[후보 앞 문서]"]
    for d in cands:
        lines += [f"--- doc_no {d.doc_no} | {d.date} | 종류 {d.kind} | {d.title}", body(d, 2500)]
    if not cands:
        lines.append("(없음)")
    return "\n".join(lines)


def _norm(s: str) -> str:
    return re.sub(r"[\s|*·,.　:：\-]+", "", s)


def _bigrams(s: str) -> set[str]:
    s = _norm(s)
    return {s[k:k + 2] for k in range(len(s) - 1)}


def _overlap(a: str, b: str) -> float:
    x, y = _bigrams(a), _bigrams(b)
    return len(x & y) / (len(x | y) or 1)


def verify(out: dict, doc: SynDoc, cands: list[SynDoc]) -> tuple[list[dict], list[dict]]:
    """인용 검사, 날짜 검사, 같은 현재 구절에 걸린 앞 문서는 대응이 큰 하나만."""
    by_no = {d.doc_no: d for d in cands}
    cur = _norm(doc.text)
    ok, dropped = [], []
    for f in out.get("follows") or []:
        d = by_no.get(f.get("doc_no"))
        cq, pq = str(f.get("current_quote") or ""), str(f.get("prior_quote") or "")
        good = (d is not None and d.date <= doc.date and len(_norm(cq)) >= 8 and len(_norm(pq)) >= 8
                and _norm(cq) in cur and _norm(pq) in _norm(d.text))
        if good:
            ok.append({**f, "doc_id": d.doc_id, "score": round(_overlap(cq, pq), 3)})
        else:
            dropped.append({**f, "why": "후보 밖·날짜·인용 불일치"})
    merged: dict[str, dict] = {}
    for f in ok:   # 같은 앞 문서의 여러 구절은 하나로
        if f["doc_no"] not in merged or f["score"] > merged[f["doc_no"]]["score"]:
            merged[f["doc_no"]] = f
    keep = sorted(merged.values(), key=lambda f: -f["score"])
    final: list[dict] = []
    for f in keep:   # 현재 구절이 겹치면 이미 남긴(대응이 더 큰) 앞 문서와 같은 근거로 본다
        a = _norm(f["current_quote"])
        if any(a in _norm(g["current_quote"]) or _norm(g["current_quote"]) in a
               or _overlap(f["current_quote"], g["current_quote"]) > 0.6 for g in final):
            dropped.append({**f, "why": "같은 현재 구절을 더 잘 맞는 앞 문서가 차지"})
        else:
            final.append(f)
    return final, dropped


def _call(gen, user: str) -> dict:
    key = hashlib.sha256(f"{gen.model}|{gen.effort}|{SYSTEM}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"parent_{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    r = gen(SYSTEM, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1)}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def _ask(gen, user: str) -> tuple[dict | None, dict]:
    raw = _call(gen, user)
    s = raw["raw"].strip()
    try:
        return json.loads(s[s.find("{"):s.rfind("}") + 1]), raw
    except (ValueError, json.JSONDecodeError):
        return None, raw


def _feedback(dropped: list[dict], doc: SynDoc, cands: list[SynDoc]) -> str:
    """다시 물을 때 붙이는 말: 어느 구절이 어느 원문에 없었는지만 알린다(정답은 주지 않는다)."""
    by_no = {d.doc_no: d for d in cands}
    lines = ["[이전 응답의 문제] 아래 구절이 원문에 글자 그대로 없어 버렸다. 구절은 각 문서 원문에서 그대로 복사한다."]
    for f in dropped:
        d = by_no.get(f.get("doc_no"))
        if d is None:
            lines.append(f"- {f.get('doc_no')}: 후보에 없는 번호")
            continue
        if _norm(str(f.get("current_quote") or "")) not in _norm(doc.text):
            lines.append(f"- current_quote가 [문서]에 없음: {f.get('current_quote')}")
        if _norm(str(f.get("prior_quote") or "")) not in _norm(d.text):
            lines.append(f"- prior_quote가 {d.doc_no}에 없음: {f.get('prior_quote')}")
    return "\n".join(lines)


def load_parents() -> dict[str, list[dict]] | None:
    """{doc_id: follows}. 결과 파일이 없으면 None(link-v1의 follows를 그대로 쓴다)."""
    if not PARENTS.exists():
        return None
    return {r["doc_id"]: r["follows"] for r in map(json.loads, PARENTS.read_text(encoding="utf-8").splitlines()) if r}


def raw_links(parents: bool = True) -> dict[str, dict]:
    """link-v1 결과 {doc_id: 연결}. parents면 앞 문서(follows)를 이 모듈의 결과로 바꾼다(파일이 있을 때)."""
    links = {r["doc_id"]: r for r in map(json.loads, LINKS.read_text(encoding="utf-8").splitlines()) if r}
    p = load_parents() if parents else None
    if p is not None:
        links = {k: {**v, "follows": [{"doc_no": f["doc_no"], "doc_id": f["doc_id"], "basis": f.get("basis", "")}
                                       for f in p[k]] if k in p else v["follows"]} for k, v in links.items()}
    return links


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", nargs="*", help="문서번호 일부만 (시험용, 파일은 쓰지 않음)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    docs = load_all(("synthetic-v0",))
    vec = Vectors()
    doc_vecs = vec([body(d) for d in docs], "document")
    q_vecs = vec([body(d) for d in docs], "query")
    parts = [[c["text"] for c in d.chunks if len(c["text"]) > 40] if d.kind != "plan" else [] for d in docs]
    flat = [t for p in parts for t in p]
    fv = vec(flat, "query") if flat else np.zeros((0, 1))
    part_vecs, k = [], 0
    for p in parts:
        part_vecs.append(fv[k:k + len(p)])
        k += len(p)
    gen = CodexGenerator()
    todo = [i for i, d in enumerate(docs) if d.kind in PARENT_KINDS and (not args.only or d.doc_no in args.only)]

    def job(i: int) -> dict:
        doc = docs[i]
        cands = candidates(i, docs, doc_vecs, q_vecs, part_vecs)
        res = {"doc_id": doc.doc_id, "file": doc.file, "doc_no": doc.doc_no, "kind": doc.kind,
               "candidates": [d.doc_no for d in cands]}
        if not cands:
            return {**res, "status": "후보 없음", "follows": []}
        user = build_user(doc, cands)
        out, raw = _ask(gen, user)
        if out is None:
            return {**res, "status": "형식 깨짐", "follows": [], "raw": raw["raw"][:1000], "seconds": raw["seconds"]}
        keep, dropped = verify(out, doc, cands)
        retried = False
        if not keep and dropped:   # 고른 앞 문서가 모두 인용 불일치로 버려졌으면, 틀린 점을 알려 한 번만 다시 묻는다
            out2, raw = _ask(gen, user + "\n\n" + _feedback(dropped, doc, cands))
            if out2 is not None:
                keep, dropped2 = verify(out2, doc, cands)
                dropped += dropped2
                retried = True
        return {**res, "status": "ok", "follows": keep, "dropped": dropped, "retried": retried, "seconds": raw["seconds"]}

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(job, todo))
    for r in results:
        print(f"{r['doc_no']}: {r['status']} 후보 {len(r['candidates'])} 앞 문서 {[f['doc_no'] for f in r['follows']]}",
              flush=True)
    if args.only:
        return
    PARENTS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sorted(results, key=lambda r: r["doc_id"])),
                       encoding="utf-8")
    print(f"저장: {PARENTS}")


if __name__ == "__main__":
    main()
