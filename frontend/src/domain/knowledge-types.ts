/**
 * 지식 베이스(사건·안전권고·보고서) 목록과 상세 화면이 쓰는 응답 형태. 백엔드 계약 제안이다.
 */
import type { Agency, DocumentPage, Finding, Incident, Recommendation, SourceDocument } from "./types.ts";

export type IncidentRow = Incident & {
  operatorName: string;
  reportCount: number;
  recommendationCount: number;
  /** 최종 보고서가 있으면 final, 중간 결과만 있으면 interim */
  reportStage: "final" | "interim";
};
export type IncidentFilters = { category?: string; operatorId?: string; year?: string; stage?: string };
export type IncidentSort = "occurredAt" | "code" | "recommendationCount";

export type IncidentDetail = {
  incident: IncidentRow;
  reports: SourceDocument[];
  findings: Finding[];
  recommendations: Recommendation[];
  agencies: Agency[];
  /** 같은 유형이거나 같은 운영 기관의 사건 */
  related: IncidentRow[];
};

export type RecommendationRow = Recommendation & {
  agencyName: string;
  incidentCode: string;
  incidentTitle: string;
  category: string;
};
export type RecommendationFilters = { agencyId?: string; implementation?: string; category?: string };
export type RecommendationSort = "issuedAt" | "agencyName";

export type ReportRow = SourceDocument & { incidentTitles: string[]; incidentCodes: string[] };
export type ReportFilters = { kind?: string; status?: string; year?: string };
export type ReportSort = "publishedAt" | "reportNumber";

export type ReportDetail = {
  document: SourceDocument;
  pages: DocumentPage[];
  incidents: Incident[];
  findings: Finding[];
  recommendations: Recommendation[];
  agencies: Agency[];
};

export type Facets = {
  categories: string[];
  operators: Agency[];
  agencies: Agency[];
  years: string[];
  reportYears: string[];
};
