"""평가 결과 읽기. evaluation/results/answers_final_*.jsonl(첫 줄 config, 나머지 질문별 결과)과 _judged.json(채점)."""
from __future__ import annotations

import json
from pathlib import Path

from ..answer.evaluate import CONTEXT, FINAL, OUT
from . import schemas as S

SCORE = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}


def _lines(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _questions() -> dict[str, dict]:
    return {r["id"]: r for r in _lines(FINAL)}


def _judged(path: Path) -> dict:
    j = path.with_name(path.stem + "_judged.json")
    return json.loads(j.read_text(encoding="utf-8")).get("items", {}) if j.exists() else {}


def _run(path: Path) -> S.EvaluationRun:
    config = _lines(path)[0].get("config", {})
    return S.EvaluationRun(run_id=path.stem, date=config.get("date"), methods=config.get("methods", []),
                           prompt_version=config.get("prompt_version"), route_version=config.get("route_version"),
                           judged=path.with_name(path.stem + "_judged.json").exists(),
                           note=", ".join(f"{k} {config[k]}" for k in ("auto_router", "dialogue_version", "verify_version")
                                          if k in config) or None)


def runs() -> list[S.EvaluationRun]:
    return [_run(p) for p in sorted(OUT.glob("answers_final_*.jsonl"))]


def run_detail(run_id: str) -> S.EvaluationRunDetail | None:
    path = OUT / f"{run_id}.jsonl"
    if not path.exists() or not path.name.startswith("answers_final_"):
        return None
    qs, judged = _questions(), _judged(path)
    cases, summary = [], {}
    for r in _lines(path)[1:]:
        q = qs.get(r["id"], {})
        j = judged.get(f"{r['method']}/{r['id']}")
        jm = None
        if j:
            jm = S.Judgement(correct=j["correct"], fatal=j.get("fatal", []), note=j.get("note", ""),
                             score=0.0 if j.get("fatal") else SCORE[j["correct"]])
            m = summary.setdefault(r["method"], S.MethodSummary(method=r["method"], score=0, judged=0, fatal=0))
            m.score += jm.score
            m.judged += 1
            m.fatal += bool(jm.fatal)
        last = r["turns"][-1]
        cases.append(S.EvaluationCase(method=r["method"], question_id=r["id"], question=q.get("question", ""),
                                      as_of=q.get("as_of", ""), answerability=q.get("answerability", ""),
                                      expected_dialogue=r.get("expected_dialogue"), branches=last.get("branches", []),
                                      first_action=r.get("first_action"), final_text=last.get("text", ""), judgement=jm))
    return S.EvaluationRunDetail(run=_run(path), summary=list(summary.values()), cases=cases)


def questions() -> list[S.EvaluationQuestion]:
    ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
    return [S.EvaluationQuestion(question_id=r["id"], question=r["question"], as_of=r["as_of"], scenario=r.get("scenario", ""),
                                 context=ctx["contexts"][ctx["questions"][r["id"]]], follows=r.get("follows"),
                                 answerability=r.get("answerability", ""))
            for r in _lines(FINAL)]
