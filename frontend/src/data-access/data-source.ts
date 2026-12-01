import type {
  Agency,
  AskOutcome,
  CorpusSnapshot,
  DocumentPage,
  EvaluationRun,
  ExampleQuestion,
  Incident,
  SourceDocument,
} from "@/domain/types";

/** 예시 데이터 모드에서 로딩·오류 화면을 확인하기 위한 응답 상황. */
export type DemoScenario = "normal" | "slow" | "error";

export type RequestOptions = {
  signal?: AbortSignal;
  /** 예시 데이터 모드에서만 쓴다. 실제 API 구현은 무시한다. */
  scenario?: DemoScenario;
};

export type DocumentDetail = {
  document: SourceDocument;
  pages: DocumentPage[];
  incidents: Incident[];
};

export type CorpusOverview = {
  snapshots: CorpusSnapshot[];
  documents: SourceDocument[];
  incidents: Incident[];
  agencies: Agency[];
};

/**
 * 화면이 쓰는 데이터 접근 방법의 전부. UI는 이 인터페이스만 알고,
 * 예시 데이터인지 실제 API인지는 data-access/index.ts에서 정한다.
 */
export interface RagDataSource {
  readonly kind: "sample" | "api";
  getCorpusOverview(options?: RequestOptions): Promise<CorpusOverview>;
  listExampleQuestions(options?: RequestOptions): Promise<ExampleQuestion[]>;
  ask(params: { text: string; snapshotId: string }, options?: RequestOptions): Promise<AskOutcome>;
  getDocument(documentId: string, options?: RequestOptions): Promise<DocumentDetail | null>;
  getEvaluationRun(options?: RequestOptions): Promise<EvaluationRun>;
}

export class DataSourceError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DataSourceError";
  }
}
