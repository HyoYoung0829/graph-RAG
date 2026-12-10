"""평가 결과 읽기. evaluation/results의 결과 파일(첫 줄 config, 나머지 질문별 결과)과 채점 파일.

평가 탭에는 RUNS에 적은 결과만 최근 것부터 보인다. 중간 실험(대체됐거나 점수가 맞지 않는 결과)은 파일만 남기고 탭에서 뺀다.
채점 파일: 예전 결과는 {이름}_judged.json, 최종 비교(2026-12-08)는 {이름}_api_{채점 모델}_judged.json(JUDGES 순서로 먼저 있는 것).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..answer.evaluate import CONTEXT, FINAL, OUT
from ..ingest.config import ROOT
from . import schemas as S

SCORE = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}
TYPESET = ROOT / "evaluation/datasets/rail_typeset_v1.jsonl"
TYPESETS = {p.name: p for p in (TYPESET, ROOT / "evaluation/datasets/rail_typeset_new.jsonl", ROOT / "evaluation/datasets/rail_typeset_new2.jsonl", ROOT / "evaluation/datasets/rail_typeset_final.jsonl")}   # 유형별 평가 질문(typeset/finalize.py). 결과 config.dataset이 이 이름이다
JUDGES = ("gpt-6.2-sol", "gpt-6-sol", "gpt-6.1-terra")

# 탭에 보일 평가. 위에서부터 먼저 보일 순서. 화면은 면접관·처음 보는 사람이 읽는다: 무엇을 알고 싶었나, 무엇을 비교했나,
# 어떤 질문으로, 어떻게 채점했나, 결론. 내부 절차(질문을 나눈 방식 등)는 docs/research에만 둔다.
GENERAL_RAG = ("일반 RAG", "질문과 뜻이 비슷한 문서 조각 10개를 찾아 답한다. 보통의 RAG 방식이다.")
GRAPH_RAG = ("그래프 RAG", "사고·원인·권고·기관·사내 문서를 연결한 그래프에서 조건으로 찾고 연결을 따라가 답한다. 어느 검색을 쓸지는 모델이 고른다.")
SCORING = ("문항마다 정답 1점, 일부 맞음 0.5점, 틀림 0점이다. 다른 사고와 섞기·건수 틀리기처럼 치명적인 실수가 있으면 0점이다. "
           "답을 쓴 모델과 다른 모델(gpt-6.1-terra)이 정답과 대조해 채점했고, 채점자는 어느 방식의 답인지 모른다. "
           "점수는 100점 만점으로 바꿔 보인다.")
TYPES = [
    ("① 여러 단계 연결", "사고 → 권고 → 받은 기관 → 사내 후속 문서처럼 연결을 두 번 이상 따라가야 답이 나온다.",
     "2019년 화물열차 탈선 중 베어링 결함으로 차축이 끊어진 사례가 몇 건이고, 사고별로 어떤 권고가 나왔나요?"),
    ("② 전체 요약", "여러 사고를 두루 보고 반복되는 원인·주제를 묻는다. 몇 건만 읽어서는 답할 수 없다.",
     "2006~2010년 화물열차 탈선에서 주원인으로 가장 자주 지목된 문제 세 가지는?"),
    ("③ 집계", "조건에 맞는 사고·권고를 빠짐없이 세고 비교한다.",
     "2018~2021년에 보고서가 공개된 충돌 사고는 어느 운영기관에서 가장 많았나요?"),
    ("④ 관계 조건", "조건 여러 개(받은 기관, 긴급 여부, 원인, 차량 계열)를 함께 걸어, '~는 없는' 것까지 골라낸다.",
     "2011~2014년 부산 1호선 전동열차 화재 중 부산교통공사는 권고를 받았지만 다른 운영기관 대상 권고는 없던 사고는?"),
]

GRAPH_BEFORE = ("그래프 RAG (튜닝 전)", "위 그래프 RAG를 최종 테스트 질문에 처음 돌린 결과(2026-12-10).")
GRAPH_AFTER = ("그래프 RAG (튜닝 후)", "약한 유형의 탈락 문항을 보고 고친 뒤 같은 질문으로 다시 돌린 결과. 조건으로 고른 질문에서 조건 밖 사고를 "
               "'참고'로 덧붙이지 않게 했고, 낱말로 고른 후보마다 원인·권고 글을 함께 실었다.")

RUNS: dict[str, dict] = {
    # 2026-12-11: 최종 테스트 100문항(유형마다 25개). 튜닝 전·후를 한 결과로 보인다. docs/research/type_eval_design.md 7절
    "typeset_final": {
        "title": "최종 테스트: 유형마다 25문항, 튜닝 전과 후",
        "conclusion": "같은 100문항에서 그래프 RAG가 튜닝 전 70.5점, 튜닝 후 86점. 관계 조건(13 → 23.5점, 유형마다 25점 만점)과 "
                      "집계(18 → 22점)가 가장 많이 올랐다. 전체 요약은 오르지 않았다(19 → 18.5점): 남은 감점은 '이 권고가 질문의 주제를 "
                      "직접 다뤘나' 같은 경계 판단이 대부분으로, 사람끼리도 갈리는 부분이다. 탈락 문항을 보고 고친 뒤 같은 질문으로 다시 잰 "
                      "점수라 처음 보는 질문에서는 이보다 낮을 수 있다.",
        "goal": "일반 RAG가 약한 네 유형에서 그래프 RAG 자체의 정확도를 넉넉한 표본으로 재고, 약한 유형을 고쳐 얼마나 오르는지 본다.",
        "compare": [GRAPH_BEFORE, GRAPH_AFTER],
        "questions": "철도사고 조사보고서와 사내 후속 문서로 답할 수 있는 질문 100개(유형마다 25개). 시스템 구조를 모르는 별도 모델"
                     "(gpt-6.1-terra)이 이전 질문과 겹치지 않게 썼다. 정답을 다른 호출로 대조한 것은 16개뿐이고, 채점 뒤 자료와 맞지 않는 "
                     "정답 3개를 자료대로 고쳤다.",
        "types": TYPES,
        "scoring": "문항마다 정답 1점, 일부 맞음 0.5점, 틀림 0점이다. 다른 사고와 섞기·건수 틀리기처럼 치명적인 실수가 있으면 0점이다. "
                   "답은 Claude가 쓰고, 다른 모델(gpt-6.2-sol)이 정답과 대조해 채점했다. 채점자는 튜닝 전 답인지 후 답인지 모른다. "
                   "점수는 100점 만점으로 바꿔 보인다.",
    },
    # 2026-12-09: 탭은 '단계별 기술 선택과 근거' 다음에 마지막 비교 하나만 보인다. 개선 전·후 회차(typeset_v1_base·v2·v5, typeset_new·
    # new_v5)와 이전 업무 상황 21문항 결과는 파일과 docs/research/type_eval_design.md에만 둔다.
    "typeset_new2": {
        "title": "일반 RAG가 약한 질문에서 그래프 RAG가 나은가",
        "conclusion": "처음 보는 질문 16개에서 그래프 RAG 63점, 일반 RAG 38점. 조건을 여러 개 거는 질문(75 대 13)과 집계·전체 요약에서 "
                      "크게 앞섰다. 여러 단계 연결은 일반 RAG와 비슷했다(40 대 50): 사내 후속 문서의 세부(목표일·담당자)를 근거에 싣지 못했다.",
        "goal": "일반 RAG가 약하다고 알려진 네 가지 질문 유형에서, 그래프를 쓰면 실제로 더 정확하게 답하는지 확인한다.",
        "compare": [GENERAL_RAG, GRAPH_RAG],
        "questions": "철도사고 조사보고서 142건과 사내 후속 문서로 답할 수 있는 질문 16개. 시스템 구조를 모르는 별도 모델이 썼고, "
                     "다른 모델이 정답을 따로 써서 핵심이 맞는 질문만 남겼다. 시스템을 고칠 때 한 번도 쓰지 않은 질문이다.",
        "types": TYPES,
        "scoring": SCORING,
    },
}


def _lines(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _questions(config: dict | None = None) -> dict[str, dict]:
    src = TYPESETS.get((config or {}).get("dataset"), FINAL)
    return {r["id"]: r for r in _lines(src)}


def _judged_path(path: Path) -> Path | None:
    for j in (path.with_name(path.stem + "_judged.json"),
              *(path.with_name(f"{path.stem}_{how}_{m}_judged.json") for how in ("codex", "api") for m in JUDGES),
              path.with_name(f"{path.stem}_subagent_judged.json")):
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
    spec = RUNS.get(path.stem) or {}
    design = S.EvaluationDesign(
        conclusion=spec["conclusion"], goal=spec["goal"], questions=spec["questions"], scoring=spec["scoring"],
        compare=[S.DesignItem(name=n, description=d) for n, d in spec["compare"]],
        types=[S.QuestionType(name=n, description=d, example=e) for n, d, e in spec["types"]]) if spec else None
    return S.EvaluationRun(run_id=path.stem, date=config.get("date"), methods=config.get("methods", []),
                           prompt_version=config.get("prompt_version"), route_version=config.get("route_version"),
                           judged=j is not None, note=", ".join(notes) or None, title=spec.get("title"), design=design)


def runs() -> list[S.EvaluationRun]:
    """RUNS 순서(최근 것부터). 파일이 없는 항목은 건너뛴다."""
    return [_run(OUT / f"{r}.jsonl") for r in RUNS if (OUT / f"{r}.jsonl").exists()]


def run_detail(run_id: str) -> S.EvaluationRunDetail | None:
    path = OUT / f"{run_id}.jsonl"
    if run_id not in RUNS or not path.exists():
        return None
    qs, judged = _questions(_lines(path)[0].get("config", {})), _judged(path)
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
                                      as_of=q.get("as_of", ""), answerability=q.get("answerability", ""), split=q.get("split"),
                                      expected_dialogue=r.get("expected_dialogue"), branches=last.get("branches", []),
                                      first_action=r.get("first_action"), final_text=last.get("text", ""), judgement=jm))
    return S.EvaluationRunDetail(run=_run(path), summary=list(summary.values()), cases=cases)


def questions() -> list[S.EvaluationQuestion]:
    ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
    return [S.EvaluationQuestion(question_id=r["id"], question=r["question"], as_of=r["as_of"], scenario=r.get("scenario", ""),
                                 context=ctx["contexts"][ctx["questions"][r["id"]]], follows=r.get("follows"),
                                 answerability=r.get("answerability", ""))
            for r in _lines(FINAL)]
