import type {
  Facets,
  IncidentDetail,
  IncidentFilters,
  IncidentRow,
  IncidentSort,
  RecommendationFilters,
  RecommendationRow,
  RecommendationSort,
  ReportDetail,
  ReportFilters,
  ReportRow,
  ReportSort,
} from "@/domain/knowledge-types";
import type {
  Agency,
  AskOutcome,
  CorpusSnapshot,
  CorpusStats,
  EvaluationRun,
  ExampleQuestion,
  KnowledgeGraph,
  ListQuery,
  Page,
} from "@/domain/types";

/** 예시 데이터 모드에서 로딩·오류 화면을 확인하기 위한 응답 상황. */
export type DemoScenario = "normal" | "slow" | "error";

export type RequestOptions = {
  signal?: AbortSignal;
  /** 예시 데이터 모드에서만 쓴다. 실제 API 구현은 무시한다. */
  scenario?: DemoScenario;
};

/**
 * 화면이 쓰는 데이터 접근 방법의 전부. UI는 이 인터페이스만 알고,
 * 예시 데이터인지 실제 API인지는 data-access/index.ts에서 정한다.
 *
 * 목록은 검색·필터·정렬·페이지 나누기를 서버가 한다고 가정한다(수백~수천 건 대비).
 */
export interface RagDataSource {
  readonly kind: "sample" | "api";

  // 질문하기
  listSnapshots(options?: RequestOptions): Promise<CorpusSnapshot[]>;
  listExampleQuestions(options?: RequestOptions): Promise<ExampleQuestion[]>;
  ask(params: { text: string; snapshotId: string }, options?: RequestOptions): Promise<AskOutcome>;

  // 지식 베이스
  getCorpusStats(options?: RequestOptions): Promise<CorpusStats>;
  getFacets(options?: RequestOptions): Promise<Facets>;
  listIncidents(query: ListQuery<IncidentFilters, IncidentSort>, options?: RequestOptions): Promise<Page<IncidentRow>>;
  getIncident(id: string, options?: RequestOptions): Promise<IncidentDetail | null>;
  listRecommendations(query: ListQuery<RecommendationFilters, RecommendationSort>, options?: RequestOptions): Promise<Page<RecommendationRow>>;
  getRecommendationCountsByAgency(options?: RequestOptions): Promise<{ agency: Agency; count: number }[]>;
  listReports(query: ListQuery<ReportFilters, ReportSort>, options?: RequestOptions): Promise<Page<ReportRow>>;
  getReport(id: string, options?: RequestOptions): Promise<ReportDetail | null>;
  getKnowledgeGraph(options?: RequestOptions): Promise<KnowledgeGraph>;

  // 검색 품질 평가
  getEvaluationRun(options?: RequestOptions): Promise<EvaluationRun>;
}

export class DataSourceError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DataSourceError";
  }
}
