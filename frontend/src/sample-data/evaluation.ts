/**
 * 평가 화면 시연용 가상 실행 결과. 질문·판정·지연·비용은 모두 지어낸 값이며 측정 결과가 아니다.
 * 실제 결과는 evaluation/results/에 기록한 뒤 API로 읽어 온다.
 */
import type { EvaluationCase, EvaluationRun, Judgement } from "../domain/types.ts";
import { SAMPLE_ANSWERS } from "./answers.ts";

type CaseResult = EvaluationCase["results"]["baseline"];

function result(verdict: Judgement["verdict"], note: string, failureStage: Judgement["failureStage"], latencyMs: number, costUsd: number): CaseResult {
  return { verdict, note, failureStage, latencyMs, costUsd };
}

/** 예시 질문은 후속 보고서 추가 시점(s2)의 답변 채점을 그대로 쓴다. */
function fromExample(id: string, questionId: string, question: string, type: EvaluationCase["type"], answerable: boolean): EvaluationCase {
  const answers = SAMPLE_ANSWERS[questionId].s2;
  const toResult = (kind: "baseline" | "graphrag"): CaseResult => {
    const answer = answers[kind];
    if (!answer.judgement) throw new Error(`예시 답변에 채점이 없습니다: ${questionId}/${kind}`);
    return { ...answer.judgement, latencyMs: answer.metrics.latencyMs, costUsd: answer.metrics.costUsd };
  };
  return { id, question, type, answerable, results: { baseline: toResult("baseline"), graphrag: toResult("graphrag") }, exampleQuestionId: questionId };
}

export const SAMPLE_EVALUATION_RUN: EvaluationRun = {
  id: "run-sample",
  label: "예시 평가 실행",
  snapshotId: "s2",
  model: "미정 (예시)",
  evidenceTokenBudget: 4000,
  questionSet: "최종 평가용 17문항 (예시)",
  cases: [
    fromExample("e01", "q-cause", "가람역 탈선 사고의 원인과 안전권고는?", "single_incident", true),
    {
      id: "e02", question: "누리역 정지위치 초과 사고의 조사 결과는?", type: "single_incident", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("correct", "조사 결과 2건을 모두 인용했다.", null, 1480, 0.0052),
        graphrag: result("correct", "조사 결과 2건을 모두 인용했다.", null, 2410, 0.0081),
      },
    },
    {
      id: "e03", question: "하늘역 탈선 사고의 직접 원인은?", type: "single_incident", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("correct", "원인 문단을 1순위로 찾았다.", null, 1420, 0.0051),
        graphrag: result("correct", "원인 관계와 원문이 일치했다.", null, 2350, 0.0079),
      },
    },
    {
      id: "e04", question: "가람역 사고 보고서의 공개일은?", type: "single_incident", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("correct", "보고서 표지 청크에서 공개일을 찾았다.", null, 1390, 0.0049),
        graphrag: result("missed", "그래프로 옮길 때 보고서 공개일 속성이 빠져 답을 보류했다.", "retrieval_miss", 2280, 0.0077),
      },
    },
    fromExample("e05", "q-agency", "가람역 탈선 사고에서 권고를 받은 기관이 다른 사고에서 받은 권고는?", "agency_relation", true),
    {
      id: "e06", question: "한빛차량정비가 받은 권고는?", type: "agency_relation", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("correct", "기관명이 원문에 그대로 있어 검색으로 충분했다.", null, 1450, 0.0052),
        graphrag: result("correct", "기관 → 권고 관계로 같은 결과를 얻었다.", null, 2620, 0.0086),
      },
    },
    {
      id: "e07", question: "분기기 탈선과 비슷한 사고에서도 같은 개선책을 권했나?", type: "agency_relation", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("partial", "하늘역(E) 권고를 놓쳤다.", "retrieval_miss", 1820, 0.0064),
        graphrag: result("wrong", "기관이 같다는 이유로 정지위치 초과(B)의 제동 권고를 유사 개선책에 포함했다.", "over_expansion", 4630, 0.0139),
      },
    },
    fromExample("e08", "q-recur", "가람교통공사 노선에서 2022년 이후 반복된 사고 유형은?", "recurrence", true),
    {
      id: "e09", question: "가람교통공사가 권고를 받은 사건은 몇 건인가?", type: "recurrence", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("partial", "상위 청크에 들어온 사건 2건만 셌다.", "retrieval_miss", 1760, 0.0061),
        graphrag: result("correct", "기관별 사건 ID 집합으로 4건을 셌다.", null, 2840, 0.0095),
      },
    },
    {
      id: "e10", question: "2023년부터 2025년까지 기관별로 권고를 받은 서로 다른 사고 수는?", type: "recurrence", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("wrong", "권고 수를 사고 수로 셌다.", "double_count", 1930, 0.0067),
        graphrag: result("wrong", "Text2Cypher가 기간 조건을 발생일이 아닌 보고서 공개일로 변환했다.", "query_translation", 4810, 0.0142),
      },
    },
    fromExample("e11", "q-followup", "다솜역 탈선 사고에 대해 후속 보고서로 새로 확인된 사실은?", "follow_up", true),
    {
      id: "e12", question: "다솜역 최종 보고서에서 첨단레일 마모는 어떻게 판단되었나?", type: "follow_up", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("correct", "최종 보고서 문단을 1순위로 찾았다.", null, 1510, 0.0053),
        graphrag: result("correct", "중간 추정 → 최종 판단 관계를 원문과 함께 제시했다.", null, 2970, 0.0098),
      },
    },
    fromExample("e13", "q-cutoff", "2024년 말 기준으로 다솜역 탈선 원인에 대해 알 수 있었던 내용은?", "time_cutoff", true),
    {
      id: "e14", question: "2025년 6월 기준 다솜역 사고의 안전권고는?", type: "time_cutoff", answerable: true, exampleQuestionId: null,
      results: {
        baseline: result("wrong", "기준일 이후 공개된 최종 보고서의 권고를 답했다.", "future_leak", 1580, 0.0056),
        graphrag: result("correct", "기준일 당시 권고가 없었다고 답했다.", null, 2560, 0.0084),
      },
    },
    fromExample("e15", "q-impl", "가람역 탈선 사고의 안전권고는 이행되었나?", "insufficient", false),
    {
      id: "e16", question: "누리역 사고 권고가 하늘역 사고 예방에 효과가 있었나?", type: "insufficient", answerable: false, exampleQuestionId: null,
      results: {
        baseline: result("wrong", "두 사고의 발생 순서만으로 효과가 없었다고 단정했다.", "unsupported_claim", 1670, 0.0059),
        graphrag: result("abstained_ok", "효과를 판단할 근거가 없다고 보류했다.", null, 2730, 0.009),
      },
    },
    {
      id: "e17", question: "하늘역 사고 이후 같은 유형의 사고가 다시 발생했나?", type: "insufficient", answerable: false, exampleQuestionId: null,
      results: {
        baseline: result("abstained_ok", "수집 범위에 이후 사건이 없다고 보류했다.", null, 1440, 0.0051),
        graphrag: result("wrong", "발생일 순서를 무시하고 이전 사건 A·C를 ‘이후 재발’로 제시했다.", "over_expansion", 3870, 0.0121),
      },
    },
  ],
};
