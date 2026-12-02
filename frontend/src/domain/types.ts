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

/** 자료 기준일. 이날까지 공개된 보고서만 사용해 답한다. */
export type CorpusSnapshot = {
  id: string;
  label: string;
  description: string;
  /** 기준일 (YYYY-MM-DD) */
  asOf: string;
  documentIds: string[];
};

export type DocumentKind = "final_report" | "interim_report";

/** 보고서를 검색·그래프에 반영한 처리 상태. */
export type ProcessingStatus = "indexed" | "graph_pending" | "failed";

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
  processing: {
    status: ProcessingStatus;
    /** 검색용으로 나눈 문단 수 */
    chunkCount: number;
    /** 이 보고서에서 추출해 그래프에 넣은 개체(조사 결과·안전권고) 수 */
    entityCount: number;
    ingestedAt: string;
    error?: string;
  };
};

export type DocumentPage = {
  documentId: string;
  page: number;
  heading: string;
  paragraphs: { id: string; text: string }[];
};

export type Incident = {
  id: string;
  /** 사건 관리 번호 */
  code: string;
  /** 답변 화면에서 여러 사건을 구분하는 짧은 표지 (A, B, ...). 답변에 등장하는 사건에만 있다. */
  marker?: string;
  title: string;
  /** 발생일 (YYYY-MM-DD) */
  occurredAt: string;
  line: string;
  station: string;
  category: string;
  /** 운영 기관 */
  operatorId: string;
  summary: string;
};

export type AgencyKind = "operator" | "facility" | "rolling_stock" | "regulator";

export type Agency = {
  id: string;
  name: string;
  kind: AgencyKind;
};

export type FindingKind = "direct_cause" | "contributing" | "observation";

/** 보고서가 밝힌 조사 결과 한 건. */
export type Finding = {
  id: string;
  incidentId: string;
  reportId: string;
  kind: FindingKind;
  text: string;
  paragraphId: string;
  /** 후속(최종) 보고서가 이 내용을 바꿨으면 true */
  superseded: boolean;
};

export type ImplementationRecord = "no_record" | "plan_submitted";

export type Recommendation = {
  id: string;
  code: string;
  incidentId: string;
  reportId: string;
  agencyId: string;
  text: string;
  issuedAt: string;
  /** 수집 자료로 확인되는 이행 관련 기록. 이행 완료를 뜻하지 않는다. */
  implementation: ImplementationRecord;
  paragraphId: string;
};

/** 목록 조회 결과. 서버에서 검색·정렬·페이지 나누기를 한다고 가정한다. */
export type Page<T> = {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
};

export type SortDirection = "asc" | "desc";

export type ListQuery<F extends Record<string, string | undefined>, S extends string> = {
  search?: string;
  filters?: Partial<F>;
  sort?: { field: S; direction: SortDirection };
  page: number;
  pageSize: number;
};

/** 지식 그래프. 노드와 관계마다 원문 근거(문단)를 가질 수 있다. */
export type KnowledgeNodeType = "incident" | "report" | "finding" | "recommendation" | "agency";

export type KnowledgeNode = {
  id: string;
  type: KnowledgeNodeType;
  label: string;
  /** 노드를 설명하는 한 줄 (날짜, 기관 등) */
  detail: string;
};

export type KnowledgeEdge = {
  id: string;
  source: string;
  target: string;
  relation: KnowledgeRelation;
  paragraphId: string | null;
};

export type KnowledgeRelation =
  | "covers"
  | "has_finding"
  | "has_recommendation"
  | "addressed_to"
  | "operated_by"
  | "follow_up_of";

export type KnowledgeGraph = {
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
};

export type CorpusStats = {
  reports: number;
  incidents: number;
  findings: number;
  recommendations: number;
  agencies: number;
  latestPublishedAt: string;
  processing: Record<ProcessingStatus, number>;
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
