"""v0 후속 문서 연결: 문서마다 그 문서가 다루는 안전권고와 이어받은 앞 문서를 찾는다.

합성 문서는 실제 업무 문서처럼 흠이 있다. 권고 번호를 안 적거나("지난번 사고 관련") 틀리게 적고, 정비 일지는
계획서를 인용하지 않으며, 점검표가 인용한 작업 일지 번호가 틀리기도 한다. 그래서 규칙만으로 잇지 않고
후보를 좁힌 뒤 LLM(gpt-6-luna, Codex CLI)이 고르게 한다. 규칙이 정하는 것:

- 권고 후보: 문서 작성 기관이 받은 권고 중 문서 날짜까지 공개된 보고서의 것. 문서와 권고 문장의 KURE 유사도로
  상위 15개를 고르고, 그 권고들이 나온 보고서(최대 5건)의 그 기관 권고를 모두 후보로 준다.
- 앞 문서 후보: 같은 기관의 합성 문서 중 날짜가 이 문서보다 앞서는 것. 유사도 상위 6개와 본문이 인용한 번호,
  인용 번호와 앞머리·연도가 같고 일련번호가 15 이내인 문서(번호 오기 대비).
- 검사: 고른 권고·문서가 후보에 없거나 앞 문서 날짜가 더 늦으면 버린다. 연결마다 근거 한 줄을 남긴다.

생성 설정(정답)과 파일 이름은 쓰지 않는다. 정답 대조는 check.py가 한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.followup.link [--workers 4]
출력: evaluation/results/followup_links_{PROMPT_VERSION}.jsonl (문서당 한 줄, 커밋한다)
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
from ..ingest.stages.embed import Embedder
from ..ingest.stages.load import driver
from .docs import SynDoc, load_all

PROMPT_VERSION = "followup-link-v1"
OUT = ROOT / "data/processed/followup"
CACHE = OUT / "cache"
EMB = OUT / "embeddings.json"
LINKS = ROOT / "evaluation/results" / f"followup_links_{PROMPT_VERSION}.jsonl"
TOP_RECS, MAX_REPORTS, TOP_DOCS, NEAR_NO = 15, 5, 6, 15

SYSTEM = """너는 철도 운영기관의 사내 후속 문서를 철도사고 조사보고서의 안전권고와 앞선 사내 문서에 잇는 작업자다.
아래 [문서], [후보 권고], [후보 앞 문서]만 본다.

1. recs: 이 문서의 조치 내용이 직접 다루는 권고의 rec_id. 권고 내용과 조치 내용이 맞을 때만 고른다.
   문서에 적힌 권고 번호나 사고 이름은 틀리거나 빠져 있을 수 있으니 내용으로 판단한다.
   한 문서가 여러 사고의 권고를 함께 다룰 수 있다. 맞는 권고가 없으면 빈 목록.
2. follows: 이 문서가 이어받은 앞 문서의 doc_no. 정비 일지는 그 정비를 지시한 계획서나 재정비를 요구한 점검표를,
   점검표는 점검한 작업 일지를, 규정 공문은 개정을 정한 계획서를 이어받는다. 인용한 번호가 후보에 없으면
   번호·날짜·내용이 가장 가까운 후보를 고르고 basis에 그 사실을 적는다. 이어받은 문서가 없으면 빈 목록.
3. 각 항목의 basis는 한 문장. 후보에 없는 ID를 지어내지 않는다.

JSON 하나만 출력한다:
{"recs": [{"rec_id": "...", "basis": "..."}], "follows": [{"doc_no": "...", "basis": "..."}]}"""


def _cos(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (b @ a) / (np.linalg.norm(b, axis=1) * np.linalg.norm(a) + 1e-9)


class Vectors:
    """문서(query)와 권고·문서(document) 임베딩. 텍스트 해시로 캐시한다."""

    def __init__(self) -> None:
        self.emb = Embedder()
        self.cache = json.loads(EMB.read_text(encoding="utf-8")) if EMB.exists() else {}

    def __call__(self, texts: list[str], kind: str) -> np.ndarray:
        keys = [hashlib.sha256(f"{kind}|{self.emb.model}|{t}".encode()).hexdigest()[:20] for t in texts]
        miss = [(k, t) for k, t in zip(keys, texts) if k not in self.cache]
        if miss:
            vs = self.emb([t for _, t in miss], kind)
            self.cache.update({k: v for (k, _), v in zip(miss, vs)})
            OUT.mkdir(parents=True, exist_ok=True)
            write_text_atomic(EMB, json.dumps(self.cache))
        return np.array([self.cache[k] for k in keys])


def body(doc: SynDoc, n: int = 1800) -> str:
    return "\n".join(ln for ln in doc.text.splitlines() if not ln.startswith("※"))[:n]


def recommendations(drv) -> list[dict]:
    with drv.session() as s:
        return s.run("""
            MATCH (rep:Report)-[:ISSUED]->(x:Recommendation)-[:TO]->(o:Organization)
            RETURN x.rec_id AS rec_id, x.number AS number, x.text AS text, coalesce(x.urgent, false) AS urgent,
                   rep.report_id AS report_id,
                   rep.report_no AS report_no, rep.title AS title, rep.published_date AS published, o.name AS org
            ORDER BY rec_id""").data()


def rec_candidates(doc: SynDoc, recs: list[dict], rec_vecs: np.ndarray, dvec: np.ndarray) -> list[dict]:
    idx = [i for i, r in enumerate(recs) if r["org"] == doc.org and r["published"] and r["published"] <= doc.date]
    if not idx:
        return []
    sims = _cos(dvec, rec_vecs[idx])
    top = [idx[i] for i in np.argsort(-sims)[:TOP_RECS]]
    reports: list[str] = []
    for i in top:
        if recs[i]["report_id"] not in reports:
            reports.append(recs[i]["report_id"])
    reports = reports[:MAX_REPORTS]
    out = [recs[i] for i in idx if recs[i]["report_id"] in reports]
    # 긴급권고는 조사 중에 먼저 낸 권고로, 보고서 본문에 "긴급 권고한 바 있으며"로 다시 적히고 같은 내용이 정식 번호 권고로
    # 이어진다. 보고서가 나온 뒤의 사내 문서는 정식 권고를 이행하므로, 같은 보고서에 번호 권고가 있으면 긴급권고는 후보에서 뺀다
    # (2026-12-08: 계획 0706의 기본정비·출발검사 교육 항목이 4.1.2 대신 긴급권고에 이어져 4.1.2가 '기록 없음'이었다).
    numbered = {r["report_id"] for r in out if r.get("number")}
    return [r for r in out if not (r.get("urgent") and r["report_id"] in numbered)]


def _near(a: str, b: str) -> bool:
    pa, pb = a.rsplit("-", 1), b.rsplit("-", 1)
    return pa[0] == pb[0] and abs(int(pa[1]) - int(pb[1])) <= NEAR_NO


def doc_candidates(doc: SynDoc, docs: list[SynDoc], doc_vecs: np.ndarray, dvec: np.ndarray) -> list[SynDoc]:
    idx = [i for i, d in enumerate(docs) if d.org == doc.org and d.doc_id != doc.doc_id and d.date <= doc.date]
    if not idx:
        return []
    sims = _cos(dvec, doc_vecs[idx])
    chosen = [idx[i] for i in np.argsort(-sims)[:TOP_DOCS]]
    for i in idx:
        if any(docs[i].doc_no == c or _near(docs[i].doc_no, c) for c in doc.cites) and i not in chosen:
            chosen.append(i)
    return sorted((docs[i] for i in chosen), key=lambda d: d.date)


def build_user(doc: SynDoc, rc: list[dict], dc: list[SynDoc]) -> str:
    lines = [f"[문서] 문서번호 {doc.doc_no} · 작성 {doc.date} · 기관 {doc.org}", body(doc), "", "[후보 권고]"]
    for r in rc:
        lines.append(f"- rec_id {r['rec_id']} | 보고서 {r['report_no']} ({r['published']} 공개) {r['title']} | "
                     f"권고 {r['number'] or '번호 없음'}: {r['text'][:300]}")
    lines += ["", "[후보 앞 문서]"]
    for d in dc:
        lines.append(f"- doc_no {d.doc_no} | {d.date} | {d.title}\n  {body(d, 300).replace(chr(10), ' ')}")
    if not dc:
        lines.append("(없음)")
    return "\n".join(lines)


def _call(gen, user: str) -> dict:
    key = hashlib.sha256(f"{gen.model}|{gen.effort}|{SYSTEM}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    r = gen(SYSTEM, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1)}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def verify(out: dict, doc: SynDoc, rc: list[dict], dc: list[SynDoc]) -> tuple[dict, list[str]]:
    rec_ids = {r["rec_id"] for r in rc}
    docs = {d.doc_no: d for d in dc}
    dropped, recs, follows = [], [], []
    for r in out.get("recs") or []:
        (recs if r.get("rec_id") in rec_ids else dropped).append(r)
    for f in out.get("follows") or []:
        d = docs.get(f.get("doc_no"))
        if d and d.date <= doc.date:
            follows.append({**f, "doc_id": d.doc_id})
        else:
            dropped.append(f)
    return {"recs": recs, "follows": follows}, dropped


def effective(res: dict, kind: str | None) -> dict:  # r2. 적재는 scoped(r3)를 쓴다. 비교용으로 남긴다.
    """적재에 쓰는 연결. 업무 흐름(계획 → 규정·정비 → 점검)에 맞춰 두 규칙을 더한다(규칙 r2, 2026-12-06).

    - 앞 문서가 있는 문서(정비 일지·점검표·규정 공문)는 권고를 직접 잇지 않고 앞 문서에서 물려받는다.
      Luna가 이런 문서를 내용이 비슷한 옛 사고의 권고에도 이어, 그 권고가 이행된 것처럼 보이게 했기 때문이다.
    - 계획서는 연쇄의 시작이라 앞 문서를 두지 않는다.
    정답 대조(check.py)에서 v1 연결의 잘못을 본 뒤 더했다. 평가 질문은 보지 않았다.
    """
    follows = [] if kind == "plan" else res["follows"]
    recs = res["recs"] if not follows else []
    return {**res, "recs": recs, "follows": follows}


def scoped(raw: dict[str, dict], kinds: dict[str, str], picked: dict[str, list[dict]] | None = None) -> dict[str, dict]:
    """적재에 쓰는 연결, 규칙 r3 (2026-12-07). {doc_id: 연결}.

    r2는 앞 문서가 있는 문서의 권고를 버리고 앞 문서에서 모두 물려받게 했다. 그런데 계획서 41건 중 32건이 권고를
    여러 개 다뤄, 일부 권고만 작업한 정비 일지가 계획의 모든 권고에 퍼졌다(vd-14: 일지 0752가 권고 1~7번 전부에).
    r3는 Luna가 내용으로 고른 권고 가운데 앞 문서의 권고 범위 안에 드는 것만 남긴다. 범위 밖(옛 사고의 비슷한
    권고 등, r2를 만든 이유)은 버린다. 겹치는 것이 없으면 앞 문서의 범위를 물려받되 how='inherited'로 표시해,
    시점 추적이 그 문서를 권고별 이행 기록으로 세지 않게 한다.
    how: direct(앞 문서 없음, Luna가 고른 그대로) | scoped(Luna ∩ 앞 문서 범위) | single(앞 문서 범위가 권고 하나라
    그대로 이어받음, 2026-12-08) | inherited(범위 미확인)
    picked: scope.py가 앞 문서 범위만 후보로 주고 다시 고른 권고. 있으면 앞 문서가 있는 문서는 이것을 쓴다.
    """
    memo: dict[str, dict] = {}

    def go(doc_id: str, seen: frozenset) -> dict:
        if doc_id in memo:
            return memo[doc_id]
        r = raw[doc_id]
        follows = [] if kinds.get(doc_id) == "plan" else r["follows"]
        mine = picked[doc_id] if picked is not None and follows and doc_id in picked else r["recs"]
        own = {x["rec_id"]: x for x in mine}
        if not follows:
            res = {**r, "follows": follows, "recs": [{**x, "how": "direct"} for x in own.values()]}
        else:
            parent: dict[str, dict] = {}
            for f in follows:
                if f["doc_id"] in raw and f["doc_id"] not in seen:
                    for x in go(f["doc_id"], seen | {doc_id})["recs"]:
                        parent.setdefault(x["rec_id"], x)
            keep = [{**own[i], "how": "scoped"} for i in own if i in parent]
            if not keep and len(parent) == 1:   # 앞 문서가 권고 하나만 다뤘으면 이어받은 문서의 범위도 그 하나다
                keep = [{"rec_id": i, "basis": "앞 문서의 권고 범위가 이 권고 하나뿐", "how": "single"} for i in parent]
            if not keep:
                keep = [{"rec_id": i, "basis": "앞 문서에서 물려받음(권고별 범위 미확인)", "how": "inherited"}
                        for i in parent]
            res = {**r, "follows": follows, "recs": keep}
        memo[doc_id] = res
        return res

    return {k: go(k, frozenset()) for k in raw}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    docs = [d for d in load_all(("synthetic-v0",))]
    drv = driver()
    try:
        recs = recommendations(drv)
    finally:
        drv.close()
    vec = Vectors()
    rec_vecs = vec([f"{r['title']}\n{r['text']}" for r in recs], "document")
    doc_vecs = vec([body(d) for d in docs], "document")
    q_vecs = vec([body(d) for d in docs], "query")
    gen = CodexGenerator()

    def job(i: int) -> dict:
        doc = docs[i]
        rc = rec_candidates(doc, recs, rec_vecs, q_vecs[i])
        dc = doc_candidates(doc, docs, doc_vecs, q_vecs[i])
        raw = _call(gen, build_user(doc, rc, dc))
        s = raw["raw"].strip()
        try:
            out = json.loads(s[s.find("{"):s.rfind("}") + 1])
        except (ValueError, json.JSONDecodeError):
            out = None
        res = {"doc_id": doc.doc_id, "file": doc.file, "doc_no": doc.doc_no, "rec_candidates": len(rc),
               "doc_candidates": [d.doc_no for d in dc], "seconds": raw["seconds"]}
        if out is None:
            res.update(status="형식 깨짐", recs=[], follows=[], raw=s[:1000])
        else:
            clean, dropped = verify(out, doc, rc, dc)
            res.update(status="ok", dropped=dropped, **clean)
        print(f"{doc.doc_no}: {res['status']} 권고 {len(res['recs'])} 앞 문서 {len(res['follows'])}", flush=True)
        return res

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(job, range(len(docs))))
    LINKS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {LINKS}")


if __name__ == "__main__":
    main()
