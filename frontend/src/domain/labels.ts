import type { FailureStage, GraphNodeType, QuestionType, RetrieverKind, TraceStep, Verdict } from "./types.ts";

export const QUESTION_TYPE_LABEL: Record<QuestionType, string> = {
  single_incident: "단일 사건",
  agency_relation: "기관·관계",
  recurrence: "반복·집계",
  follow_up: "후속 변화",
  time_cutoff: "기준일 제한",
  insufficient: "자료 부족",
};

export const QUESTION_TYPE_ORDER: QuestionType[] = [
  "single_incident",
  "agency_relation",
  "recurrence",
  "follow_up",
  "time_cutoff",
  "insufficient",
];

export const RETRIEVER_LABEL: Record<RetrieverKind, string> = {
  baseline: "기준선",
  graphrag: "GraphRAG",
};

export const RETRIEVER_DESCRIPTION: Record<RetrieverKind, string> = {
  baseline: "BM25·벡터 하이브리드 원문 검색",
  graphrag: "원문 검색 + 관계 탐색·사건 단위 집계",
};

export const VERDICT_LABEL: Record<Verdict, string> = {
  correct: "근거를 갖춘 정답",
  partial: "일부 근거 누락",
  wrong: "오답",
  abstained_ok: "적절히 보류",
  missed: "답할 수 있는데 보류",
};

export const FAILURE_STAGE_LABEL: Record<FailureStage, string> = {
  retrieval_miss: "검색 누락",
  incident_confusion: "사건 혼동",
  double_count: "중복 집계",
  future_leak: "기준일 이후 정보 사용",
  unsupported_claim: "근거 없는 주장",
  over_expansion: "관계 과확장",
  query_translation: "질의 변환 오류",
};

export const NODE_TYPE_LABEL: Record<GraphNodeType, string> = {
  incident: "사건",
  finding: "조사 결과",
  recommendation: "안전권고",
  agency: "기관",
  report: "보고서",
};

export const TRACE_KIND_LABEL: Record<TraceStep["kind"], string> = {
  text_search: "원문 검색",
  entity_link: "사건·개체 식별",
  graph_traverse: "관계 탐색",
  aggregate: "집계",
  generate: "답변 생성",
};

/** 정답으로 세는 판정. 답할 수 있는 질문은 correct, 답할 수 없는 질문은 abstained_ok. */
export function isSuccess(verdict: Verdict) {
  return verdict === "correct" || verdict === "abstained_ok";
}

export function formatDate(value: string) {
  const [year, month, day] = value.split("-");
  return `${year}. ${Number(month)}. ${Number(day)}.`;
}

export function formatLatency(ms: number) {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}초` : `${Math.round(ms)}ms`;
}

export function formatCost(usd: number) {
  return `$${usd.toFixed(4)}`;
}
