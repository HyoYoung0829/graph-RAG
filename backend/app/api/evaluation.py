"""평가 결과 읽기. evaluation/results의 결과 파일(첫 줄 config, 나머지 질문별 결과)과 채점 파일.

평가 탭에는 RUNS에 적은 결과만 최근 것부터 보인다. 중간 실험(대체됐거나 점수가 맞지 않는 결과)은 파일만 남기고 탭에서 뺀다.
채점 파일: 예전 결과는 {이름}_judged.json, 최종 비교(2026-12-08)는 {이름}_api_{채점 모델}_judged.json(JUDGES 순서로 먼저 있는 것).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..answer.evaluate import CONTEXT, FINAL, OUT
from . import schemas as S

SCORE = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}
JUDGES = ("gpt-6.2-sol", "gpt-6-sol", "gpt-6.1-terra")

# 탭에 보일 결과. 위에서부터 최근 순. purpose는 이 평가로 무엇을 알고 싶었는지 쉬운 말로 적는다.
RUNS: dict[str, tuple[str, str]] = {
    "final_api_route": (
        "최종 비교 ① 그래프가 문서 검색보다 나은가",
        "실제 보고서와 사내 후속 문서를 모두 넣은 상태에서, 비슷한 문서 조각을 찾아 답하는 방식(vector)과 "
        "그래프 연결을 따라가 답하는 방식을 같은 21문항으로 겨룬다. graph_manual은 사람이 질문마다 찾을 길을 정해 준 것, "
        "graph_auto는 모델이 스스로 길을 고른 것이다. 실제 챗봇과 같은 경로(gpt-6-luna)로 답하고, 다른 모델이 가린 채 채점했다.",
    ),
    "final_api_baseline": (
        "최종 비교 ② 검색 방법만 바꾼 기준선",
        "그래프 없이 실제 보고서만 놓고 검색 방법만 바꾼다. bm25는 낱말 검색, vector는 뜻 검색, rrf는 둘을 섞은 것, "
        "gold는 정답 근거를 직접 쥐여 준 것(검색이 완벽할 때의 상한)이다. 사내 후속 문서가 있어야 답할 수 있는 문항이 섞여 있어 "
        "gold도 만점이 나오지 않는다.",
    ),
    "answers_final_answer-v2_route-auto_2026-12-06": (
        "중간 점검: 그래프 길을 사람이 정할까, 모델이 고를까",
        "그래프 검색을 처음 쓸 만하게 만든 뒤, 찾을 길을 사람이 정한 경우(graph_manual)와 모델이 고른 경우(graph_auto)를 견줬다. "
        "채점자(Claude)와 정답지 판이 최종 비교와 달라 점수를 최종 비교와 그대로 견주면 안 된다.",
    ),
    "answers_final_answer-v2_2026-12-05": (
        "첫 기준선: 검색 방법별 답 품질",
        "프로젝트 처음에 검색 방법(낱말·뜻·섞기·정답 근거)만 바꿔 답이 얼마나 달라지는지 본 출발점이다. "
        "채점자(Claude)와 정답지 판이 최종 비교와 달라 점수를 최종 비교와 그대로 견주면 안 된다.",
    ),
}


def _lines(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _questions() -> dict[str, dict]:
    return {r["id"]: r for r in _lines(FINAL)}


def _judged_path(path: Path) -> Path | None:
    for j in (path.with_name(path.stem + "_judged.json"),
              *(path.with_name(f"{path.stem}_api_{m}_judged.json") for m in JUDGES)):
        if j.exists():
            return j
    return None


def _judged(path: Path) -> dict:
    j = _judged_path(path)
    return json.loads(j.read_text(encoding="utf-8")).get("items", {}) if j else {}


def _run(path: Path) -> S.EvaluationRun:
    config = _lines(path)[0].get("config", {})
    j = _judged_path(path)
    judge = json.loads(j.read_text(encoding="utf-8")).get("judge") if j else None
    notes = [f"{k} {config[k]}" for k in ("router", "auto_router", "dialogue_version", "verify_version") if k in config]
    if judge:
        notes.append(f"채점 {judge}")
    title, purpose = RUNS.get(path.stem, (None, None))
    return S.EvaluationRun(run_id=path.stem, date=config.get("date"), methods=config.get("methods", []),
                           prompt_version=config.get("prompt_version"), route_version=config.get("route_version"),
                           judged=j is not None, note=", ".join(notes) or None, title=title, purpose=purpose)


def runs() -> list[S.EvaluationRun]:
    """RUNS 순서(최근 것부터). 파일이 없는 항목은 건너뛴다."""
    return [_run(OUT / f"{r}.jsonl") for r in RUNS if (OUT / f"{r}.jsonl").exists()]


def run_detail(run_id: str) -> S.EvaluationRunDetail | None:
    path = OUT / f"{run_id}.jsonl"
    if run_id not in RUNS or not path.exists():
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
