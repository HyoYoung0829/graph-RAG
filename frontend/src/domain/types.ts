/**
 * 화면이 필요로 하는 최소한의 데이터 형태.
 *
 * 백엔드 API 계약은 아직 확정되지 않았다. 이 타입은 프론트가 그리는 데 필요한 정보를
 * 정리한 제안이며, 실제 응답이 정해지면 data-access 계층에서 이 형태로 변환한다.
 */

/** 질문 유형. 평가 결과도 이 단위로 집계한다. */
export type QuestionType =
  | "single_incident"
  | "agency_relation"
  | "recurrence"
  | "follow_up"
  | "time_cutoff"
  | "insufficient";

/** 비교하는 두 검색 방식. */
export type RetrieverKind = "baseline" | "graphrag";

/** 자료 기준 시점. 문서가 공개 순서대로 추가된 상태 하나를 뜻한다. */
export type CorpusSnapshot = {
  id: string;
  label: string;
  description: string;
  /** 수집 기준일 (YYYY-MM-DD). 이날까지 공개된 문서를 포함한다. */
  asOf: string;
  documentIds: string[];
};

export type DocumentKind = "final_report" | "interim_report";

export type SourceDocument = {
  id: string;
  title: string;
  reportNumber: string;
  kind: DocumentKind;
  /** 공개일 (YYYY-MM-DD). 사건 발생일과 구분한다. */
  publishedAt: string;
  incidentIds: string[];
  pageCount: number;
  /** 원문 PDF 주소. 예시 문서는 원문이 없으므로 null. */
  originUrl: string | null;
};

export type DocumentPage = {
  documentId: string;
  page: number;
  heading: string;
  paragraphs: { id: string; text: string }[];
};

export type Incident = {
  id: string;
  /** 화면에서 사건을 구분하는 짧은 표지 (A, B, ...) */
  marker: string;
  title: string;
  /** 발생일 (YYYY-MM-DD) */
  occurredAt: string;
  line: string;
  station: string;
  category: string;
};

export type Agency = {
  id: string;
  name: string;
};

/** 답변이 인용한 원문 위치. */
export type Citation = {
  id: string;
  documentId: string;
  page: number;
  /** 인용 문단. 문서 열람 화면에서 이 문단을 강조한다. */
  paragraphId: string;
  excerpt: string;
  /** 이 근거가 뒷받침하는 사건. 보고서 수준 근거면 null. */
  incidentId: string | null;
  /** 어떤 검색 경로로 찾았는지 */
  foundBy: "text_search" | "graph_path" | "aggregation";
  /** 텍스트 검색 순위 (해당할 때) */
  rank?: number;
};

/** 답변을 이루는 하나의 주장. */
export type AnswerClaim = {
  /** 같은 주장은 시점이 달라도 같은 id를 쓴다. 시점 간 변화 비교에 사용한다. */
  id: string;
  text: string;
  citationIds: string[];
  incidentIds: string[];
};

/** 자료로 확인할 수 없어 보류한 내용. */
export type UnresolvedItem = {
  id: string;
  text: string;
  reason: string;
};

export type GraphNodeType = "incident" | "finding" | "recommendation" | "agency" | "report";

export type GraphPath = {
  id: string;
  nodes: { id: string; type: GraphNodeType; label: string }[];
  /** nodes[i] → nodes[i + 1] 관계. 길이는 nodes.length - 1 */
  edges: { label: string; citationId: string | null }[];
};

export type TraceStep = {
  kind: "text_search" | "entity_link" | "graph_traverse" | "aggregate" | "generate";
  label: string;
  detail: string;
};

export type AnswerMetrics = {
  latencyMs: number;
  costUsd: number;
  evidenceTokens: number;
};

/** 평가 기준 답과 대조한 결과. 평가 세트에 있는 질문에만 붙는다. */
export type Verdict = "correct" | "partial" | "wrong" | "abstained_ok" | "missed";

export type FailureStage =
  | "retrieval_miss"
  | "incident_confusion"
  | "double_count"
  | "future_leak"
  | "unsupported_claim"
  | "over_expansion"
  | "query_translation";

export type Judgement = {
  verdict: Verdict;
  failureStage: FailureStage | null;
  note: string;
};

export type RetrievalAnswer = {
  retriever: RetrieverKind;
  summary: string;
  claims: AnswerClaim[];
  unresolved: UnresolvedItem[];
  citations: Citation[];
  paths: GraphPath[];
  trace: TraceStep[];
  metrics: AnswerMetrics;
  judgement: Judgement | null;
};

export type ExampleQuestion = {
  id: string;
  text: string;
  type: QuestionType;
  /** 자유 입력을 예시 질문에 대응시킬 때 쓰는 핵심어. 모두 포함되어야 한다. */
  keywords: string[];
  /** 이 질문으로 보여주려는 점 */
  purpose: string;
};

export type AskResult = {
  question: ExampleQuestion;
  snapshotId: string;
  answers: Record<RetrieverKind, RetrievalAnswer>;
  /** 두 답변이 언급하거나 인용한 사건과 문서. 인용 표시에 필요한 최소 정보다. */
  incidents: Incident[];
  documents: SourceDocument[];
};

/** 질문 결과. 예시 데이터 모드에서는 예시 질문에 대응하지 않는 입력을 범위 밖으로 돌려준다. */
export type AskOutcome =
  | { status: "answered"; result: AskResult }
  | { status: "out_of_scope"; text: string };

/** 평가 세트의 한 질문에 대한 두 방식의 결과. */
export type EvaluationCase = {
  id: string;
  question: string;
  type: QuestionType;
  answerable: boolean;
  results: Record<RetrieverKind, Judgement & { latencyMs: number; costUsd: number }>;
  /** 질문 화면에서 다시 볼 수 있는 예시 질문 */
  exampleQuestionId: string | null;
};

export type EvaluationRun = {
  id: string;
  label: string;
  snapshotId: string;
  model: string;
  evidenceTokenBudget: number;
  questionSet: string;
  cases: EvaluationCase[];
};
