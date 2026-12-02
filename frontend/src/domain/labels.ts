import type { AgencyKind, FailureStage, FindingKind, GraphNodeType, ImplementationRecord, KnowledgeRelation, ProcessingStatus, QuestionType, RetrieverKind, TraceStep, Verdict } from "./types.ts";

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

/**
 * 그래프 노드 색. 사건·안전권고·기관은 색각 이상까지 구분되는 3색(검증 통과)을 쓰고,
 * 보고서·조사 결과는 회색 계열로 둔다. 색만으로 구분하지 않도록 항상 범례와 유형 이름을 함께 쓴다.
 */
export const NODE_COLOR: Record<GraphNodeType, string> = {
  incident: "#2a78d6",
  recommendation: "#eb6834",
  agency: "#1baf7a",
  report: "#8e8e99",
  finding: "#b3b3bd",
};

export const NODE_TYPE_DESCRIPTION: Record<GraphNodeType, string> = {
  incident: "조사 대상이 된 철도사고",
  report: "사건을 다룬 조사보고서(중간·최종)",
  finding: "보고서가 밝힌 원인·기여 요인·관찰",
  recommendation: "보고서가 기관에 요구한 개선 사항",
  agency: "운영 기관과 권고를 받은 기관",
};

export const RELATION_LABEL: Record<KnowledgeRelation, string> = {
  covers: "보고서가 다룬 사건",
  has_finding: "사건의 조사 결과",
  has_recommendation: "사건에 대한 안전권고",
  addressed_to: "권고 대상 기관",
  operated_by: "사건 노선의 운영 기관",
  follow_up_of: "후속 보고서",
};

export const AGENCY_KIND_LABEL: Record<AgencyKind, string> = {
  operator: "운영 기관",
  facility: "시설 관리",
  rolling_stock: "차량 정비",
  regulator: "안전 감독",
};

export const FINDING_KIND_LABEL: Record<FindingKind, string> = {
  direct_cause: "직접 원인",
  contributing: "기여 요인",
  observation: "중간 관찰",
};

export const IMPLEMENTATION_LABEL: Record<ImplementationRecord, string> = {
  no_record: "이행 기록 없음",
  plan_submitted: "이행 계획 제출",
};

export const PROCESSING_LABEL: Record<ProcessingStatus, string> = {
  indexed: "검색·그래프 반영",
  graph_pending: "그래프 반영 대기",
  failed: "처리 실패",
};

/** 문단 id(예: doc-01-p4-1)에서 보고서 id를 꺼낸다. */
export function reportIdOfParagraph(paragraphId: string) {
  return paragraphId.slice(0, paragraphId.lastIndexOf("-p"));
}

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
