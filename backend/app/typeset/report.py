"""유형별 평가 점수표(2026-12-08). 결과 파일과 Terra 채점 파일을 읽어 방식 × 유형 × 나눔 점수를 낸다.

봉인용(test)은 유형별 합계만 낸다. 문항별 판정·답은 --dev-detail로 개선용만 보인다.

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.report evaluation/results/typeset_v1_base.jsonl [--dev-detail]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict

from ..answer.final_report import cost, turn_usage
from ..ingest.config import ROOT
from .finalize import OUT as DATASET

POINT = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}
TYPES = ("multihop", "global", "aggregate", "constraint")
NAME = {"multihop": "① 여러 단계", "global": "② 전체 요약", "aggregate": "③ 집계", "constraint": "④ 관계 조건"}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--judge", default="gpt-6.1-terra")
    ap.add_argument("--dev-detail", action="store_true")
    args = ap.parse_args()
    path = ROOT / args.results
    lines = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    config, rows = lines[0]["config"], lines[1:]
    judged = json.loads(path.with_name(f"{path.stem}_api_{args.judge}_judged.json").read_text(encoding="utf-8"))["items"]
    src = DATASET.with_name(config.get("dataset") or DATASET.name)
    gold = {r["id"]: r for r in map(json.loads, src.read_text(encoding="utf-8").splitlines()) if r}
    methods = list(dict.fromkeys(r["method"] for r in rows))
    score = defaultdict(float)
    n = defaultdict(int)
    fatal = defaultdict(int)
    spend = defaultdict(float)
    for r in rows:
        g, v = gold[r["id"]], judged[f"{r['method']}/{r['id']}"]
        pt = 0.0 if v["fatal"] else POINT[v["correct"]]
        for key in ((r["method"], g["type"], g["split"]), (r["method"], "all", g["split"])):
            score[key] += pt
            n[key] += 1
            fatal[key] += bool(v["fatal"])
        spend[r["method"]] += sum(cost(turn_usage(t), config["model"]) for t in r["turns"])
    for split, label in (("dev", "개선용"), ("test", "봉인용"), ("new", "확인용 새 질문")):
        if not any(n[(m, "all", split)] for m in methods):
            continue
        print(f"\n### {label}\n")
        print("| 방식 | " + " | ".join(NAME[t] for t in TYPES) + " | 합계 | 치명 |")
        print("|---|" + "---:|" * (len(TYPES) + 2))
        for m in methods:
            cells = [f"{score[(m, t, split)]:.1f}/{n[(m, t, split)]}" for t in TYPES]
            print(f"| {m} | " + " | ".join(cells) + f" | **{score[(m, 'all', split)]:.1f}/{n[(m, 'all', split)]}** | {fatal[(m, 'all', split)]} |")
    print("\n비용(답 쓰기, 캐시 없이 한 번 돌릴 때): " + ", ".join(f"{m} ${spend[m]:.3f}" for m in methods))
    if args.dev_detail:
        print("\n### 개선용 문항별\n")
        print("| 질문 | " + " | ".join(methods) + " | 가지(graph_auto) |")
        print("|---|" + "---|" * (len(methods) + 1))
        by = {(r["method"], r["id"]): r for r in rows}
        for qid in sorted(k for k, g in gold.items() if g["split"] == "dev"):
            cells = []
            for m in methods:
                v = judged[f"{m}/{qid}"]
                cells.append(("치명 " if v["fatal"] else "") + v["correct"])
            br = by.get(("graph_auto", qid))
            print(f"| {qid} | " + " | ".join(cells) + f" | {'+'.join((br or {}).get('turns', [{}])[0].get('branches') or [])} |")


if __name__ == "__main__":
    main()
