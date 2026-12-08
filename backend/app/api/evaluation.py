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
TYPESETS = {p.name: p for p in (TYPESET, ROOT / "evaluation/datasets/rail_typeset_new.jsonl")}   # 유형별 평가 질문(typeset/finalize.py). 결과 config.dataset이 이 이름이다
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

RUNS: dict[str, dict] = {
    "typeset_new": {
        "title": "기존 RAG가 약한 질문에서 그래프 RAG가 나은가",
        "conclusion": "처음 보는 질문 18개에서 그래프 RAG 72점, 일반 RAG 28점. 네 유형 모두 그래프 RAG가 앞섰고, 집계와 전체 요약에서 차이가 가장 컸다.",
        "goal": "일반 RAG가 약하다고 알려진 네 가지 질문 유형에서, 그래프를 쓰면 실제로 더 정확하게 답하는지 확인한다.",
        "compare": [GENERAL_RAG, GRAPH_RAG],
        "questions": "철도사고 조사보고서 142건과 사내 후속 문서로 답할 수 있는 질문 18개. 시스템 구조를 모르는 별도 모델이 썼고, "
                     "다른 모델이 정답을 따로 써서 핵심이 맞는 질문만 남겼다. 시스템을 고칠 때는 쓰지 않은 새 질문이다.",
        "types": TYPES,
        "scoring": SCORING,
    },
    "typeset_v2": {
        "title": "개선 후: 같은 40문항",
        "conclusion": "그래프 RAG 45점 → 81점. 실패 원인(두 사고 중 하나만 찾기, 원인 종류 잘못 읽기, 근거가 부족한 집계)을 고친 결과다.",
        "goal": "처음 40문항에서 틀린 이유를 찾아 고친 뒤 같은 질문으로 다시 잰다. 처음 보는 질문으로 잰 결과는 맨 위 평가다.",
        "compare": [GENERAL_RAG, GRAPH_RAG],
        "questions": "네 유형 10개씩 40문항. 질문 작성 방식은 맨 위 평가와 같다.",
        "types": TYPES,
        "scoring": SCORING,
    },
    "typeset_v1_base": {
        "title": "개선 전: 40문항 첫 측정",
        "conclusion": "그래프 RAG 45점, 일반 RAG 29점. 전체 요약은 그래프 RAG도 0점이었다.",
        "goal": "네 유형 질문을 처음 만들어, 고치기 전의 실력을 잰다.",
        "compare": [GENERAL_RAG, GRAPH_RAG],
        "questions": "네 유형 10개씩 40문항.",
        "types": TYPES,
        "scoring": SCORING,
    },
    "final_api_route": {
        "title": "업무 상황 21문항: 그래프 RAG와 일반 RAG (이전 버전)",
        "conclusion": "그래프 RAG 62점, 일반 RAG 45점. 유형별 평가 전의 시스템으로 잰 결과다.",
        "goal": "새 사고 대응·장치 도입 검토·안전회의 준비라는 세 업무 상황에서 쓸 만한지 본다.",
        "compare": [GENERAL_RAG, GRAPH_RAG,
                    ("그래프 RAG (사람이 경로 지정)", "질문마다 어떤 연결을 따라갈지 사람이 정해 준 경우. 모델이 고르는 방식의 상한을 보려고 넣었다.")],
        "questions": "세 업무 상황의 대화형 질문 21개. 앞 질문을 이어받는 질문과 자료가 없어 답하면 안 되는 질문이 섞여 있다.",
        "types": [],
        "scoring": SCORING,
    },
    "final_api_baseline": {
        "title": "업무 상황 21문항: 검색 방법만 바꾼 기준선",
        "conclusion": "그래프 없이 검색 방법만 바꾸면 57~64점에서 거의 차이가 없다. 정답 근거를 직접 줘도 74점이다.",
        "goal": "그래프 없이 검색 방법만 바꿨을 때 얼마나 달라지는지, 검색이 완벽하면 어디까지 가는지 본다.",
        "compare": [("낱말 검색", "질문의 낱말이 많이 겹치는 문서 조각을 찾는다(BM25)."),
                    ("일반 RAG", "질문과 뜻이 비슷한 문서 조각을 찾는다."),
                    ("낱말+뜻 검색", "두 검색 결과를 섞는다."),
                    ("정답 근거 제공", "정답 근거 조각을 직접 준다. 검색이 완벽할 때의 상한이다.")],
        "questions": "위와 같은 업무 상황 21문항. 실제 보고서만 쓴다.",
        "types": [],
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
