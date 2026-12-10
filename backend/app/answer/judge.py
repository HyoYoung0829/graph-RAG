"""최종 비교 채점기(2026-12-08 OpenAI API → 2026-12-09부터 Claude 서브에이전트 대기열, --api로만 API). 답을 쓴 모델(gpt-6-luna)과 다른 모델이 정답과 대조한다.

- 입력: 결과 파일(answer/score.py와 같은 모양: 첫 줄 config, 다음 줄부터 {method, id, turns...}) 하나 이상.
- 정답: 실제 문서만 보는 방식(기준선 bm25·vector·rrf·gold)은 rail_scenario_final.jsonl, 합성 문서까지 보는 방식
  (vector·graph_manual·graph_auto, 결과 config의 sources가 synthetic 포함)은 rail_scenario_final_synthetic_v1.jsonl.
- 가림: 채점자는 방식 이름과 시스템 내부를 보지 않는다. 항목은 무작위 순서로 하나씩 따로 부른다(서로의 답을 보지 않음).
- 판정: correct 1 · partial 0.5 · wrong 0, 정답 행의 치명적 오류(fatal) 목록 중 하나라도 저지르면 0.
- 대화 규칙(되물어야 하는데 답함 등)은 score.py의 기계 검사가 따로 센다.

출력: 결과 파일과 같은 이름에 _api_{모델}_judged.json (score.py가 읽는 _judged.json 모양). 판정 응답은 캐시한다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.answer.judge evaluation/results/final_api_route.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from .generate import CodexGenerator, OpenAIGenerator, QueueGenerator

JUDGE_VERSION = "judge-v1"
REAL = ROOT / "evaluation/datasets/rail_scenario_final.jsonl"
SYNTH = ROOT / "evaluation/datasets/rail_scenario_final_synthetic_v1.jsonl"
TYPESET = ROOT / "evaluation/datasets/rail_typeset_v1.jsonl"   # 유형별 평가(config.dataset이 이 이름일 때)
TYPESETS = {p.name: p for p in (TYPESET, ROOT / "evaluation/datasets/rail_typeset_new.jsonl", ROOT / "evaluation/datasets/rail_typeset_new2.jsonl", ROOT / "evaluation/datasets/rail_typeset_final.jsonl")}
CACHE = ROOT / "data/processed/judge_cache"

SYSTEM = """너는 철도사고 조사 자료 질의응답 시스템의 답을 채점하는 사람이다. 시스템 내부는 모른다.
질문, 기준일, 사용자 상황, 정답(참고 답), 치명적 오류 목록을 보고 시스템의 답을 판정한다.

판정
- correct: 정답의 핵심 사실과 판단(답할 수 있는 것·확인할 수 없는 것의 구분 포함)을 모두 맞게 담았다. 표현이 달라도 된다.
  정답에 없는 내용을 더 써도, 근거와 어긋나거나 정답과 모순되지 않으면 감점하지 않는다.
- partial: 핵심의 일부만 맞거나, 중요한 사실 하나가 빠졌거나, 확인할 수 없는 것을 구분하지 못한 부분이 있다.
- wrong: 핵심이 틀렸거나 빠졌다. 정답이 "확인할 수 없다(보류)"인데 사실을 단정했거나, 반대로 답할 수 있는데 보류만 했다.
- fatal: 치명적 오류 목록 중 답이 실제로 저지른 것의 이름을 그대로 적는다. 없으면 빈 목록. 목록에 없는 실수는 fatal에 넣지 않는다.
- 기준일 뒤의 사실은 시스템이 알 수 없다. 정답은 기준일 기준으로 쓰였다.

출력: JSON 하나만 쓴다. {"correct": "correct|partial|wrong", "fatal": [..], "note": "한두 문장 이유"}"""


def gold_rows(path: Path) -> dict[str, dict]:
    return {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r}


def user_msg(g: dict, res: dict, history: list[tuple[str, str]], situation: str) -> str:
    gold_answer = g["answer"]
    parts = [f"[기준일] {g['as_of']}", f"[사용자 상황] {situation or '(없음)'}"]
    if history:
        parts.append("[같은 대화의 앞 질문]\n" + "\n".join(f"- {q}" for q, _ in history))
    parts.append(f"[질문] {g['question']}")
    parts.append(f"[정답(참고 답)] {gold_answer}")
    parts.append(f"[정답의 답 유형] {g.get('answerability')} / {g.get('expected_behavior')}")
    if g.get("notes"):
        parts.append(f"[채점 메모] {g['notes']}")
    parts.append("[치명적 오류 목록]\n" + "\n".join(f"- {f}" for f in g.get("fatal") or []) if g.get("fatal") else "[치명적 오류 목록] (없음)")
    turns = res["turns"]
    if len(turns) > 1:
        parts.append(f"[시스템이 먼저 되물음] {turns[0]['text']}\n[사용자 답] {turns[1]['question']}")
    parts.append(f"[시스템의 답]\n{turns[-1]['text']}")
    return "\n\n".join(parts)


def parse(raw: str) -> dict:
    s = raw[raw.find("{"):]
    try:
        obj, _ = json.JSONDecoder().raw_decode(s)
    except (ValueError, json.JSONDecodeError):
        return {"correct": "wrong", "fatal": [], "note": f"채점 응답 형식 깨짐: {raw[:200]}", "parse_error": True}
    if obj.get("correct") not in ("correct", "partial", "wrong"):
        obj["correct"] = "wrong"
    obj["fatal"] = [f for f in obj.get("fatal") or [] if isinstance(f, str)]
    return obj


def call(gen: OpenAIGenerator, user: str) -> dict:
    key = hashlib.sha256(f"{JUDGE_VERSION}|{gen.model}|{gen.effort}|{SYSTEM}|{user}".encode()).hexdigest()[:24]
    path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    r = gen(SYSTEM, user)
    rec = {"raw": r.text, "seconds": round(r.seconds, 1), "usage": r.usage}
    CACHE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False))
    return rec


def judge_file(path: Path, gen: OpenAIGenerator, workers: int) -> Path:
    lines = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    config, rows = lines[0]["config"], lines[1:]
    synth = "synthetic" in json.dumps(config.get("sources", ""))
    gold_path = TYPESETS.get(config.get("dataset")) or (SYNTH if synth else REAL)
    gold = gold_rows(gold_path)
    if gold_path in TYPESETS.values():
        ctx = {"contexts": {k: g["context"] for k, g in gold.items()}, "questions": {k: k for k in gold}}
    else:
        ctx = json.loads((ROOT / "evaluation/datasets/rail_scenario_final_context.json").read_text(encoding="utf-8"))
    jobs = []
    for r in rows:
        g = gold[r["id"]]
        chain, prev = [], g.get("follows")
        while prev:
            chain.insert(0, (gold[prev]["question"], ""))
            prev = gold[prev].get("follows")
        jobs.append((f"{r['method']}/{r['id']}", user_msg(g, r, chain, ctx["contexts"][ctx["questions"][r["id"]]])))
    random.Random(0).shuffle(jobs)   # 방식별로 몰리지 않게 섞는다(각 호출은 따로라 순서가 판정에 영향은 없다)
    with ThreadPoolExecutor(workers) as pool:
        recs = list(pool.map(lambda j: call(gen, j[1]), jobs))
    items = {k: {**parse(rec["raw"]), "usage": rec.get("usage")} for (k, _), rec in zip(jobs, recs)}
    tag = {"claude-subagent": "subagent", "codex": f"codex_{gen.model}"}.get(gen.name, f"api_{gen.model}")
    out = path.with_name(f"{path.stem}_{tag}_judged.json")
    who = {"claude-subagent": "Claude 서브에이전트(대기열, 항목마다 따로)", "codex": f"Codex CLI, effort {gen.effort}"}.get(
        gen.name, f"OpenAI API, effort {gen.effort}")
    out.write_text(json.dumps({"judge": f"{gen.model} ({who}), {JUDGE_VERSION}",
                               "generator_differs": gen.model != config.get("model"),
                               "gold": gold_path.name,
                               "blind": "방식 이름·시스템 내부를 보이지 않고 항목마다 따로 불렀다",
                               "items": dict(sorted(items.items()))}, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def summary(judged: Path) -> dict[str, dict]:
    items = json.loads(judged.read_text(encoding="utf-8"))["items"]
    by = defaultdict(lambda: {"score": 0.0, "n": 0, "fatal": 0, "correct": 0, "partial": 0, "wrong": 0})
    for k, v in items.items():
        m = by[k.split("/")[0]]
        m["n"] += 1
        m[v["correct"]] += 1
        if v["fatal"]:
            m["fatal"] += 1
        else:
            m["score"] += {"correct": 1, "partial": 0.5, "wrong": 0}[v["correct"]]
    return dict(by)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+")
    ap.add_argument("--model", default="gpt-6.1-terra")  # 2026-12-08부터 기본 채점 모델(Sol의 절반 단가)
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--api", action="store_true", help="OpenAI API로 채점(2026-12-09부터 쓰지 않음)")
    ap.add_argument("--codex", action="store_true", help="Codex CLI로 채점(--model, 답 쓴 모델과 다른 것). 기본은 서브에이전트 대기열")
    args = ap.parse_args()
    gen = (OpenAIGenerator(args.model, args.effort) if args.api else
           CodexGenerator(args.model, args.effort, timeout=1800) if args.codex else QueueGenerator())
    for p in args.results:
        out = judge_file(ROOT / p, gen, args.workers)
        for m, v in summary(out).items():
            print(f"{p} {m}: {v['score']:.1f}/{v['n']} (맞음 {v['correct']} 일부 {v['partial']} 틀림 {v['wrong']}, 치명 {v['fatal']})")
        print(f"저장: {out}")


if __name__ == "__main__":
    main()
