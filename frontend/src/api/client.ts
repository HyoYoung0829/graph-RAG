/**
 * 백엔드 API 클라이언트. 계약의 원본은 백엔드(backend/app/api/schemas.py)이고,
 * 타입(schema.d.ts)은 docs/api/openapi.json에서 생성한다. 손으로 고치지 않는다.
 *
 *   cd backend && uv run python -m app.api.export_openapi   # 계약 갱신
 *   cd frontend && npm run api:types                         # 타입 재생성
 */
import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export const api = createClient<paths>({ baseUrl: API_BASE_URL });

type Schemas = components["schemas"];

export type Stats = Schemas["Stats"];
export type Facets = Schemas["Facets"];
export type IncidentRow = Schemas["IncidentRow"];
export type IncidentDetail = Schemas["IncidentDetail"];
export type ReportRow = Schemas["ReportRow"];
export type ReportDetail = Schemas["ReportDetail"];
export type Chunk = Schemas["Chunk"];
export type Cause = Schemas["Cause"];
export type Recommendation = Schemas["Recommendation"];
export type RecommendationRow = Schemas["RecommendationRow"];
export type RecommendationDetail = Schemas["RecommendationDetail"];
export type RecommendationStatus = Schemas["RecommendationStatus"];
export type OrganizationCount = Schemas["OrganizationCount"];
export type Vehicle = Schemas["Vehicle"];
export type SimilarIncident = Schemas["SimilarIncident"];
export type Graph = Schemas["Graph"];
export type GraphNode = Schemas["GraphNode"];
export type GraphEdge = Schemas["GraphEdge"];
export type AskRequest = Schemas["AskRequest"];
export type AskResponse = Schemas["AskResponse"];
export type Decision = Schemas["Decision"];
export type Evidence = Schemas["Evidence"];
export type Claim = Schemas["Claim"];
export type ClaimTag = Schemas["ClaimTag"];
export type Pending = Schemas["Pending"];
export type EvaluationRun = Schemas["EvaluationRun"];
export type EvaluationRunDetail = Schemas["EvaluationRunDetail"];
export type EvaluationCase = Schemas["EvaluationCase"];
export type EvaluationQuestion = Schemas["EvaluationQuestion"];
export type MethodSummary = Schemas["MethodSummary"];
export type Judgement = Schemas["Judgement"];
export type TimelineDoc = Schemas["TimelineDoc"];
export type Recipient = Schemas["Recipient"];
export type Turn = Schemas["Turn"];
export type RecStatus = RecommendationStatus["status"];
export type NodeLabel = GraphNode["label"];
export type Method = NonNullable<AskRequest["method"]>;

/** 목록 응답(Page[T]). 백엔드는 page_size를 쓴다. */
export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** openapi-fetch 결과에서 데이터를 꺼내고, 실패면 ApiError를 던진다. */
export async function unwrap<T>(call: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await call;
  if (error !== undefined || data === undefined) {
    const detail = (error as { detail?: unknown } | undefined)?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail : `요청 실패 (${response.status})`);
  }
  return data;
}
