"""엉뚱한 사고 점검 (2026-12-08, 로드맵 9단계 "그래프가 관련 없는 사고를 늘리면").

개발용 24문항 결과에서 답의 주장(claims.incident_ids)과 근거 조각(보고서 → 사고)이 가리킨 사고를
정답 출처(verify_dev_written.jsonl의 sources: 보고서 번호)의 사고와 견준다. 정답 출처에 없는 사고를 '더 나온 사고'로 센다.
- 주장에 더 나온 사고: 답이 그 사고에 대해 무언가를 말했다(가장 나쁨).
- 근거에만 더 나온 사고: 근거 자리를 차지했지만 답에는 쓰이지 않았다(자리 낭비).
LLM을 부르지 않고 그래프는 읽기만 한다.

실행: cd backend && uv run --env-file ../.env python -m app.route.extra_incident_check <결과 jsonl> [<비교 결과 jsonl>]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..ingest.config import ROOT
from ..ingest.stages.load import driver


def gold_incidents(rep_inc: dict[str, str]) -> dict[str, set[str]]:
    rows = [json.loads(x) for x in (ROOT / "evaluation/datasets/verify_dev_written.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return {r["id"]: {rep_inc[m] for s in r.get("sources") or [] for m in re.findall(r"\d{6}", s) if m in rep_inc} for r in rows}


def measure(path: str, gold: dict[str, set[str]], rep_inc: dict[str, str]) -> dict:
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        resp = r.get("response") or {}
        claim = {i for c in resp.get("claims") or [] for i in c.get("incident_ids") or []}
        ev = {rep_inc.get(str(e.get("source_id") or "")) for e in resp.get("evidence") or []} - {None}
        g = gold.get(r["id"], set())
        out[r["id"]] = {"gold": sorted(g), "claim_extra": sorted(claim - g), "evidence_extra": sorted(ev - g - claim),
                        "evidence_n": len(resp.get("evidence") or []),
                        "evidence_extra_chunks": sum(1 for e in resp.get("evidence") or []
                                                     if rep_inc.get(str(e.get("source_id") or "")) not in g | {None})}
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    drv = driver()
    try:
        with drv.session() as s:
            rep_inc = {r["b"]: r["i"] for r in s.run("MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS b, i.incident_id AS i")}
    finally:
        drv.close()
    gold = gold_incidents(rep_inc)
    runs = [(p, measure(p, gold, rep_inc)) for p in sys.argv[1:]]
    for p, m in runs:
        ce = sum(bool(v["claim_extra"]) for v in m.values())
        ee = sum(v["evidence_extra_chunks"] for v in m.values())
        en = sum(v["evidence_n"] for v in m.values())
        print(f"{p}: 주장에 정답 밖 사고가 나온 질문 {ce}/{len(m)}, 근거 조각 중 정답 밖 사고 {ee}/{en}")
        for k, v in m.items():
            if v["claim_extra"] or v["evidence_extra"]:
                print(f"  {k}: 정답 {v['gold']} 주장 밖 {v['claim_extra']} 근거만 밖 {v['evidence_extra']} ({v['evidence_extra_chunks']}/{v['evidence_n']}조각)")


if __name__ == "__main__":
    main()
