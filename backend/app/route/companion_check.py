"""'두 번째 사고 찾기'(link.companion, 2026-12-08) 새 질문 확인. 질문은 코드를 보지 않은 서브에이전트가 사고 목록만 보고 썼다.

질문마다 실제 질문 경로(AskService)를 돌려 본다.
- 두 사고 질문: 가지 메모에 두 번째 사고가 잡혔는가, 근거에 두 번째 사고의 보고서 조각이 들어왔는가.
- 대조 질문(second 없음): 두 번째 사고를 잡지 않았는가.
메타패스가 아닌 가지(문서 검색 등)로 가면 규칙이 돌지 않는다. 그 경우도 근거에 두 번째 사고가 들어왔는지로 함께 본다.

실행: cd backend && uv run --env-file ../.env python -m app.route.companion_check <질문 jsonl> <결과 jsonl>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ..api.ask import AskService
from ..api.schemas import AskRequest
from ..ingest.stages.load import driver


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    src, out = sys.argv[1], sys.argv[2]
    rows = [json.loads(x) for x in Path(src).read_text(encoding="utf-8").splitlines() if x.strip()]
    drv = driver()
    try:
        svc = AskService(drv)
        with drv.session() as s:
            rep_inc = {r["b"]: r["i"] for r in s.run("MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS b, i.incident_id AS i")}
        res, ok = [], 0
        for r in rows:
            resp = svc.ask(AskRequest(question=r["question"], as_of=r["as_of"], context="")).model_dump()
            notes = json.dumps(resp.get("branch_notes") or {}, ensure_ascii=False)
            ev_inc = {rep_inc.get(str(e.get("source_id") or "")) for e in resp.get("evidence") or []} - {None}
            caught = bool(r["second"]) and r["second"] in notes
            in_ev = bool(r["second"]) and r["second"] in ev_inc
            if r["second"]:
                good = caught or in_ev
            else:
                good = "구분해 달라고 한 다른 사고" not in notes
            ok += good
            res.append({**r, "branches": resp.get("branches"), "companion_note": caught, "second_in_evidence": in_ev,
                        "first_in_evidence": r["first"] in ev_inc, "evidence_incidents": sorted(ev_inc), "pass": good,
                        "text": resp.get("text")})
            print(f"{r['id']}: {'맞음' if good else '틀림'} 가지 {resp.get('branches')} 메모 {caught} 근거 {in_ev}", flush=True)
        with open(out, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in res)
        print(f"{ok}/{len(rows)}")
    finally:
        drv.close()


if __name__ == "__main__":
    main()
