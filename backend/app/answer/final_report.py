"""최종 비교 표(2026-12-08). 결과 파일과 API 채점 파일을 모아 방식별 점수·치명·유형별 점수·질문별 개선과 퇴보·지연·비용을 낸다.

모델 시간: 질문 하나에 든 모델 호출 시간의 합(캐시에서 꺼낸 호출도 처음 걸린 시간으로 더함). 방식끼리 지연을 견줄 때 쓴다.
지연: 질문 경로 결과는 처음 실행(캐시 없음)의 질문별 시간(first_run), 기준선은 답 쓰기 호출 시간(검색 시간 제외).
비용: 답 쓰는 모델의 토큰(캐시에서 꺼낸 호출 포함, 즉 캐시 없이 한 번 돌릴 때의 값)에 단가를 곱한다.
단가는 2026-12-08 공개 가격표 기준(아래 PRICE, 100만 토큰당 달러). 추론 토큰은 출력 토큰에 들어 있다.

실행 (저장소 루트):
    cd backend && uv run python -m app.answer.final_report evaluation/results/final_api_baseline.jsonl evaluation/results/final_api_route_cost.jsonl
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from ..ingest.config import ROOT
from .score import mechanical

PRICE = {"gpt-6-luna": {"input": 0.10, "cached": 0.01, "output": 0.50},
         "gpt-6.2-sol": {"input": 2.00, "cached": 0.10, "output": 10.00},
         "gpt-6-sol": {"input": 2.00, "cached": 0.20, "output": 10.00},
         "gpt-6.1-terra": {"input": 1.00, "cached": 0.05, "output": 5.00}}
JUDGES = ("gpt-6.2-sol", "gpt-6-sol", "gpt-6.1-terra")   # 있는 채점 파일만 표에 나온다
POINT = {"correct": 1, "partial": 0.5, "wrong": 0}


def cost(u: dict, model: str, prefix: str = "") -> float:
    p = PRICE[model]
    inp, cached, out = (u.get(f"{prefix}{k}") or 0 for k in ("input", "cached", "output"))
    return ((inp - cached) * p["input"] + cached * p["cached"] + out * p["output"]) / 1e6


def turn_usage(t: dict) -> dict:
    """답 하나(한 턴)에 든 토큰. 질문 경로 결과(final_run)는 all_*(캐시 포함), 기준선 결과(evaluate)는 그 호출의 usage."""
    u = t.get("usage") or {}
    if "all_calls" in u:
        return {k: u[f"all_{k}"] for k in ("calls", "input", "cached", "output", "reasoning", "seconds")}
    return {"calls": 1, **{k: u.get(k) or 0 for k in ("input", "cached", "output", "reasoning")}, "seconds": t.get("seconds", 0)}


def load(path: Path) -> tuple[dict, list[dict], dict[str, dict]]:
    lines = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    judged = {}
    for j in JUDGES:
        jp = path.with_name(f"{path.stem}_api_{j}_judged.json")
        if jp.exists():
            judged[j] = json.loads(jp.read_text(encoding="utf-8"))["items"]
    return lines[0]["config"], lines[1:], judged


def point(v: dict | None) -> float | None:
    if v is None:
        return None
    return 0.0 if v["fatal"] else POINT[v["correct"]]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    final = {r["id"]: r for r in map(json.loads, (ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v1.jsonl")
                                      .read_text(encoding="utf-8").splitlines()) if r}
    table, per_q, types = {}, defaultdict(dict), defaultdict(lambda: defaultdict(list))
    for p in sys.argv[1:]:
        config, rows, judged = load(ROOT / p)
        tag = "실제+합성" if "synthetic" in json.dumps(config.get("sources", "")) else "실제만"
        model = config["model"]
        for m in dict.fromkeys(r["method"] for r in rows):
            rs = [r for r in rows if r["method"] == m]
            name = f"{m}({tag})"
            scores = {j: sum(point(judged[j].get(f"{m}/{r['id']}")) or 0 for r in rs) for j in judged}
            fatal = {j: sum(bool(judged[j][f"{m}/{r['id']}"]["fatal"]) for r in rs if f"{m}/{r['id']}" in judged[j]) for j in judged}
            us = [turn_usage(t) for r in rs for t in r["turns"]]
            wall = [r["first_run"]["wall_seconds"] if "first_run" in r else sum(t.get("seconds", 0) for t in r["turns"]) for r in rs]
            mech = [mechanical(r) for r in rs]
            table[name] = {"n": len(rs), "scores": scores, "fatal": fatal,
                           "calls": sum(u["calls"] for u in us), "input": sum(u["input"] for u in us),
                           "output": sum(u["output"] for u in us),
                           "cost": sum(cost(u, model) for u in us), "wall_median": statistics.median(wall),
                           "wall_max": max(wall),
                           "model_median": statistics.median(sum(turn_usage(t)["seconds"] for t in r["turns"]) for r in rs),
                           "format_broken": sum(not x["format"] for x in mech),
                           "dialogue_off": sum(x["dialogue"] != "ok" for x in mech)}
            for r in rs:
                pts = [point(judged[j].get(f"{m}/{r['id']}")) for j in judged]
                pts = [x for x in pts if x is not None]
                avg = sum(pts) / len(pts) if pts else None
                per_q[r["id"]][name] = avg
                if avg is not None:
                    types["상황:" + final[r["id"]]["situation"]][name].append(avg)
                    types["답 유형:" + final[r["id"]]["answerability"]][name].append(avg)
    names = list(table)
    shown = [j for j in JUDGES if any(j in v["scores"] for v in table.values())]
    print("| 방식 | " + " | ".join(f"점수({j})" for j in shown) + " | 치명 | 형식 깨짐 | 대화 규칙 어긋남 | 호출 | 입력 토큰 | 출력 토큰 | 비용($) | 지연 중앙값(s) | 최대(s) | 모델 시간 중앙값(s) |")
    print("|---|" + "---:|" * (len(shown) + 10))
    for n, v in table.items():
        print(f"| {n} | " + " | ".join(f"{v['scores'].get(j, float('nan')):.1f}/{v['n']}" for j in shown)
              + f" | {'·'.join(str(v['fatal'].get(j, '-')) for j in shown)} | {v['format_broken']} | {v['dialogue_off']}"
              + f" | {v['calls']} | {v['input']:,} | {v['output']:,} | {v['cost']:.4f} | {v['wall_median']:.1f} | {v['wall_max']:.1f} | {v['model_median']:.1f} |")
    print("\n유형별 평균 점수(두 채점 평균, 문항당 0~1)")
    print("| 유형 | " + " | ".join(names) + " |")
    print("|---|" + "---:|" * len(names))
    for t in sorted(types):
        print(f"| {t} (n={len(next(iter(types[t].values())))}) | "
              + " | ".join(f"{statistics.mean(types[t][n]):.2f}" if types[t].get(n) else "-" for n in names) + " |")
    print("\n질문별(두 채점 평균)")
    print("| 질문 | " + " | ".join(names) + " |")
    print("|---|" + "---:|" * len(names))
    for q in sorted(per_q, key=lambda x: (x[:2], int(x.split("-")[1]))):
        print(f"| {q} | " + " | ".join("-" if per_q[q].get(n) is None else f"{per_q[q][n]:.2f}" for n in names) + " |")


if __name__ == "__main__":
    main()
