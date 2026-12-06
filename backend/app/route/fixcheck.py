"""7단계: route-manual-v2에서 고친 세 가지의 효과를 새 질문으로 잰다. 최종 질문은 다시 돌리지 않는다.

새 질문(evaluation/datasets/fix_check_written.jsonl)은 최종 질문, 시스템 코드, 결과를 보지 않은 별도 작성자가 썼다.
정답도 작성자가 정했다(출발 사고 ID, 집합은 incident_table.csv에서 스크립트로 센 사고 ID, 권고 상태는 참고 답).
고친 것마다 고치기 전과 후를 같은 입력으로 돌려, 고친 것만의 차이를 본다.

1. seed (link-v2 동점 풀기): 특정 사고를 묻는 질문의 출발 사고 1순위. 전 = 후보 점수순(동점이면 발생일 이른 것),
   후 = break_ties. 정답 사고와 같으면 맞음.
2. set (slots-v3 해석·기간 검사): 기간이 들어간 건수·목록 질문의 Text2Cypher 결과 사고 집합. 전 = slots-v1(한 번 받기),
   후 = slots-v3(어긋나면 한 번 다시 받기). 첫 호출은 캐시를 같이 쓰므로 차이는 다시 받기에서만 난다.
   보고서 ID는 그 보고서의 사고로 바꿔 사고 집합을 정답과 비교한다.
3. status (권고 상태 이름 "점검 적합(점검 범위만 확인)"·점검 범위·안내 문구): 특정 사고의 권고 이행을 묻는 질문을
   recs_seed 가지로 답한다. 전 = 옛 이름 "점검 적합", 점검 범위와 안내 문구 없음. 후 = 지금. 답은 따로 블라인드 채점한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.route.fixcheck
출력: evaluation/results/fix_check_{날짜}.jsonl (status 답 포함), 요약은 화면에
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer import prompt as P
from ..answer.evaluate import META, OUT, Retriever, _call as answer_call
from ..answer.generate import generator
from ..graph_search import link as lk
from ..graph_search import temporal as T
from ..graph_search.metapath import expand
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from ..text2cypher.gold import ids_in
from ..text2cypher.run import _call as t2c_call, _parse, build_user as t2c_user, execute
from ..text2cypher.slots import build_cypher, check_and_retry, clean as slot_clean
from .manual import Runner, evidence

DATA = ROOT / "evaluation/datasets/fix_check_written.jsonl"
OLD_INSPECTED = "점검 적합"


def old_status(res):
    """route-manual-v1의 권고 상태 표시로 되돌린다: 옛 이름, 점검 범위 없음, 안내 문구 없음."""
    for c in res.candidates:
        if c.data.get("status") == T.INSPECTED:
            c.data["status"] = OLD_INSPECTED
        for t in c.data.get("timeline", []):
            t["scope"] = None
    res.notes = [n for n in res.notes if n != T.SCOPE_NOTE]
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    published = {r["board_id"]: r["published_date"] for r in csv.DictReader(open(META, encoding="utf-8-sig"))}
    gen = generator("codex")
    drv = driver()
    out = []
    try:
        runner = Runner(drv, Retriever(drv))
        with drv.session() as s:
            rep_inc = {r["r"]: r["i"] for r in s.run(
                "MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS r, i.incident_id AS i")}

        def seed(it):
            text = f"{it.get('context', '')} {it['question']}".strip()
            linked = lk.link(text, runner.cat)
            cands = lk.candidate_incidents(drv, linked, it["as_of"])
            missing = lk.target_missing(linked, cands)
            before = None if missing or not cands else cands[0]["incident"]
            after_c = lk.break_ties(drv, [dict(c) for c in cands], text, runner.vec.embedder, it["as_of"])
            after = None if missing or not after_c else after_c[0]["incident"]
            tie = len(cands) > 1 and cands[0]["score"] == cands[1]["score"]
            return {"id": it["id"], "kind": "seed", "gold": it["incident_id"], "before": before, "after": after,
                    "tie": tie, "before_hit": before == it["incident_id"], "after_hit": after == it["incident_id"]}

        def incidents(rows):
            return sorted(ids_in(rows, "incidents") | {rep_inc[r] for r in ids_in(rows, "reports") if r in rep_inc})

        def set_q(it):
            item = {"question": it["question"], "as_of": it["as_of"], "context": it.get("context", ""), "previous": []}
            user = t2c_user(item)
            res = {"id": it["id"], "kind": "set", "gold": sorted(it["expected_incidents"])}
            raw = _parse(t2c_call(runner.t2c_gen, runner.t2c_system, user)["raw"])
            c1 = slot_clean(raw, runner.t2c_cat)[0] if raw else None
            r3 = check_and_retry(runner.t2c_gen, runner.t2c_system, user, runner.t2c_cat)
            for tag, cond in (("before", c1), ("after", r3["cond"])):
                got = incidents(execute(drv, *build_cypher(cond, it["as_of"]))["rows"]) if cond else None
                res[tag] = got
                res[f"{tag}_hit"] = got == res["gold"]
                res[f"{tag}_period"] = cond and [cond.get("date_basis"), cond.get("date_from"), cond.get("date_to")]
            res.update(retried=r3["retried"], mismatch=r3["mismatch"])
            return res

        def status_q(it):
            text = f"{it.get('context', '')} {it['question']}".strip()
            linked, cands, missing = runner.seed(text, it["as_of"])
            res = {"id": it["id"], "kind": "status", "seed": cands[0]["incident"] if cands and not missing else None}
            if res["seed"] is None:
                return {**res, "before": "(출발 사고 없음)", "after": "(출발 사고 없음)"}
            recs = sorted({p["path"][2]["key"] for p in expand(drv, [res["seed"]], "recs", it["as_of"])})
            for tag in ("before", "after"):
                b = T.rec_status(drv, recs=recs or ["-"], as_of=it["as_of"])
                if tag == "before":
                    b = old_status(b)
                ev = evidence(runner, [b], it["as_of"], published)
                system, user = P.build(it["as_of"], it.get("context", ""), [], it["question"], ev)
                o = P.parse(answer_call(gen, system, user)["raw"])
                res[tag] = o["text"]
                res[f"{tag}_statuses"] = sorted({c.data["status"] for c in b.candidates})
            return res

        jobs = {"seed": seed, "set": set_q, "status": status_q}
        with ThreadPoolExecutor(args.workers) as pool:
            out = list(pool.map(lambda it: jobs[it["kind"]](it), items))
    finally:
        drv.close()

    for kind in ("seed", "set"):
        xs = [x for x in out if x["kind"] == kind]
        for x in xs:
            print(f"{x['id']:8} 전 {'O' if x['before_hit'] else 'X'} 후 {'O' if x['after_hit'] else 'X'}"
                  + (f"  동점 {x['tie']}" if kind == "seed" else f"  다시 받음 {x['retried']}")
                  + f"  정답 {x['gold']}  전 {x['before']}  후 {x['after']}"[:200])
        print(f"{kind}: 전 {sum(x['before_hit'] for x in xs)}/{len(xs)} → 후 {sum(x['after_hit'] for x in xs)}/{len(xs)}\n")
    path = OUT / f"fix_check_{dt.date.today().isoformat()}.jsonl"
    path.write_text("".join(json.dumps(x, ensure_ascii=False, default=str) + "\n" for x in out), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
