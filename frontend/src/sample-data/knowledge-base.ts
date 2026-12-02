/**
 * 예시 자료에서 목록·상세·그래프 응답을 만든다. 실제 서비스에서는 백엔드가 같은 일을 한다.
 */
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
} from "../domain/knowledge-types.ts";
import { applyListQuery } from "../domain/list-query.ts";
import type {
  Agency,
  CorpusStats,
  Finding,
  Incident,
  KnowledgeEdge,
  KnowledgeGraph,
  KnowledgeNode,
  ListQuery,
  Page,
  Recommendation,
  SourceDocument,
} from "../domain/types.ts";
import {
  SAMPLE_AGENCIES,
  SAMPLE_DOCUMENTS,
  SAMPLE_FINDINGS,
  SAMPLE_INCIDENTS,
  SAMPLE_PAGES,
  SAMPLE_RECOMMENDATIONS,
} from "./corpus.ts";

const agencyById = new Map(SAMPLE_AGENCIES.map((agency) => [agency.id, agency]));
const incidentById = new Map(SAMPLE_INCIDENTS.map((incident) => [incident.id, incident]));
const documentById = new Map(SAMPLE_DOCUMENTS.map((document) => [document.id, document]));

const documentsByIncident = new Map<string, SourceDocument[]>();
for (const document of SAMPLE_DOCUMENTS) {
  for (const id of document.incidentIds) documentsByIncident.set(id, [...(documentsByIncident.get(id) ?? []), document]);
}
const recommendationsByIncident = new Map<string, Recommendation[]>();
for (const recommendation of SAMPLE_RECOMMENDATIONS) {
  recommendationsByIncident.set(recommendation.incidentId, [...(recommendationsByIncident.get(recommendation.incidentId) ?? []), recommendation]);
}

// ── 사건 ───────────────────────────────────────────────────────────────

function toIncidentRow(incident: Incident): IncidentRow {
  const reports = documentsByIncident.get(incident.id) ?? [];
  return {
    ...incident,
    operatorName: agencyById.get(incident.operatorId)?.name ?? incident.operatorId,
    reportCount: reports.length,
    recommendationCount: recommendationsByIncident.get(incident.id)?.length ?? 0,
    reportStage: reports.some((report) => report.kind === "final_report") ? "final" : "interim",
  };
}

const INCIDENT_ROWS = SAMPLE_INCIDENTS.map(toIncidentRow);

export function listIncidents(query: ListQuery<IncidentFilters, IncidentSort>): Page<IncidentRow> {
  return applyListQuery(INCIDENT_ROWS, query, {
    searchText: (row) => `${row.code} ${row.title} ${row.line} ${row.station} ${row.category} ${row.operatorName}`,
    matches: (row, filters) =>
      (!filters.category || row.category === filters.category) &&
      (!filters.operatorId || row.operatorId === filters.operatorId) &&
      (!filters.year || row.occurredAt.startsWith(filters.year)) &&
      (!filters.stage || row.reportStage === filters.stage),
    sortValue: (row, field) => (field === "recommendationCount" ? row.recommendationCount : field === "code" ? row.code : row.occurredAt),
  });
}

export function getIncidentDetail(id: string): IncidentDetail | null {
  const incident = incidentById.get(id);
  if (!incident) return null;
  const reports = [...(documentsByIncident.get(id) ?? [])].sort((a, b) => a.publishedAt.localeCompare(b.publishedAt));
  const findings = SAMPLE_FINDINGS.filter((finding) => finding.incidentId === id);
  const recommendations = recommendationsByIncident.get(id) ?? [];
  const agencyIds = new Set([incident.operatorId, ...recommendations.map((item) => item.agencyId)]);
  const related = INCIDENT_ROWS
    .filter((row) => row.id !== id && (row.category === incident.category || row.operatorId === incident.operatorId))
    .sort((a, b) => Number(b.category === incident.category && b.operatorId === incident.operatorId) - Number(a.category === incident.category && a.operatorId === incident.operatorId) || b.occurredAt.localeCompare(a.occurredAt))
    .slice(0, 6);
  return {
    incident: toIncidentRow(incident),
    reports,
    findings,
    recommendations,
    agencies: SAMPLE_AGENCIES.filter((agency) => agencyIds.has(agency.id)),
    related,
  };
}

// ── 안전권고 ────────────────────────────────────────────────────────────

const RECOMMENDATION_ROWS: RecommendationRow[] = SAMPLE_RECOMMENDATIONS.map((recommendation) => {
  const incident = incidentById.get(recommendation.incidentId);
  return {
    ...recommendation,
    agencyName: agencyById.get(recommendation.agencyId)?.name ?? recommendation.agencyId,
    incidentCode: incident?.code ?? "",
    incidentTitle: incident?.title ?? "",
    category: incident?.category ?? "",
  };
});

export function listRecommendations(query: ListQuery<RecommendationFilters, RecommendationSort>): Page<RecommendationRow> {
  return applyListQuery(RECOMMENDATION_ROWS, query, {
    searchText: (row) => `${row.code} ${row.text} ${row.agencyName} ${row.incidentTitle} ${row.incidentCode}`,
    matches: (row, filters) =>
      (!filters.agencyId || row.agencyId === filters.agencyId) &&
      (!filters.implementation || row.implementation === filters.implementation) &&
      (!filters.category || row.category === filters.category),
    sortValue: (row, field) => (field === "agencyName" ? row.agencyName : row.issuedAt),
  });
}

/** 기관별 권고 수 (많은 순) */
export function recommendationCountsByAgency() {
  const counts = new Map<string, number>();
  for (const row of RECOMMENDATION_ROWS) counts.set(row.agencyId, (counts.get(row.agencyId) ?? 0) + 1);
  return [...counts.entries()]
    .map(([agencyId, count]) => ({ agency: agencyById.get(agencyId) as Agency, count }))
    .sort((a, b) => b.count - a.count);
}

// ── 보고서 ─────────────────────────────────────────────────────────────

const REPORT_ROWS: ReportRow[] = SAMPLE_DOCUMENTS.map((document) => ({
  ...document,
  incidentTitles: document.incidentIds.map((id) => incidentById.get(id)?.title ?? id),
  incidentCodes: document.incidentIds.map((id) => incidentById.get(id)?.code ?? id),
}));

export function listReports(query: ListQuery<ReportFilters, ReportSort>): Page<ReportRow> {
  return applyListQuery(REPORT_ROWS, query, {
    searchText: (row) => `${row.reportNumber} ${row.title} ${row.incidentTitles.join(" ")} ${row.incidentCodes.join(" ")}`,
    matches: (row, filters) =>
      (!filters.kind || row.kind === filters.kind) &&
      (!filters.status || row.processing.status === filters.status) &&
      (!filters.year || row.publishedAt.startsWith(filters.year)),
    sortValue: (row, field) => (field === "reportNumber" ? row.reportNumber : row.publishedAt),
  });
}

export function getReportDetail(id: string): ReportDetail | null {
  const document = documentById.get(id);
  if (!document) return null;
  const findings = SAMPLE_FINDINGS.filter((finding) => finding.reportId === id);
  const recommendations = SAMPLE_RECOMMENDATIONS.filter((recommendation) => recommendation.reportId === id);
  const agencyIds = new Set(recommendations.map((item) => item.agencyId));
  return {
    document,
    pages: SAMPLE_PAGES.filter((page) => page.documentId === id).sort((a, b) => a.page - b.page),
    incidents: document.incidentIds.map((incidentId) => incidentById.get(incidentId)).filter((item): item is Incident => Boolean(item)),
    findings,
    recommendations,
    agencies: SAMPLE_AGENCIES.filter((agency) => agencyIds.has(agency.id)),
  };
}

// ── 필터 선택지와 현황 ───────────────────────────────────────────────────

export function getFacets(): Facets {
  const years = [...new Set(SAMPLE_INCIDENTS.map((incident) => incident.occurredAt.slice(0, 4)))].sort().reverse();
  const reportYears = [...new Set(SAMPLE_DOCUMENTS.map((document) => document.publishedAt.slice(0, 4)))].sort().reverse();
  return {
    categories: [...new Set(SAMPLE_INCIDENTS.map((incident) => incident.category))].sort((a, b) => a.localeCompare(b, "ko")),
    operators: SAMPLE_AGENCIES.filter((agency) => agency.kind === "operator"),
    agencies: SAMPLE_AGENCIES,
    years,
    reportYears,
  };
}

export function getCorpusStats(): CorpusStats {
  const processing = { indexed: 0, graph_pending: 0, failed: 0 };
  for (const document of SAMPLE_DOCUMENTS) processing[document.processing.status] += 1;
  return {
    reports: SAMPLE_DOCUMENTS.length,
    incidents: SAMPLE_INCIDENTS.length,
    findings: SAMPLE_FINDINGS.length,
    recommendations: SAMPLE_RECOMMENDATIONS.length,
    agencies: SAMPLE_AGENCIES.length,
    latestPublishedAt: SAMPLE_DOCUMENTS.reduce((latest, document) => (document.publishedAt > latest ? document.publishedAt : latest), ""),
    processing,
  };
}

// ── 지식 그래프 ──────────────────────────────────────────────────────────

function findingLabel(finding: Finding) {
  return finding.text.length > 24 ? `${finding.text.slice(0, 24)}…` : finding.text;
}

/** 그래프에 반영된(처리 완료) 보고서만으로 지식 그래프를 만든다. */
export function buildKnowledgeGraph(): KnowledgeGraph {
  const nodes: KnowledgeNode[] = [];
  const edges: KnowledgeEdge[] = [];
  const graphDocuments = SAMPLE_DOCUMENTS.filter((document) => document.processing.status === "indexed");
  const graphDocumentIds = new Set(graphDocuments.map((document) => document.id));
  const incidentIds = new Set(graphDocuments.flatMap((document) => document.incidentIds));
  const usedAgencies = new Set<string>();

  for (const incident of SAMPLE_INCIDENTS) {
    if (!incidentIds.has(incident.id)) continue;
    nodes.push({ id: incident.id, type: "incident", label: incident.title, detail: `${incident.code} · ${incident.occurredAt} 발생 · ${incident.category}` });
    edges.push({ id: `${incident.id}>op`, source: incident.id, target: incident.operatorId, relation: "operated_by", paragraphId: null });
    usedAgencies.add(incident.operatorId);
  }
  for (const document of graphDocuments) {
    nodes.push({ id: document.id, type: "report", label: document.reportNumber, detail: `${document.title} · ${document.publishedAt} 공개` });
    for (const incidentId of document.incidentIds) {
      edges.push({ id: `${document.id}>${incidentId}`, source: document.id, target: incidentId, relation: "covers", paragraphId: `${document.id}-p1-2` });
    }
  }
  for (const finding of SAMPLE_FINDINGS) {
    if (!graphDocumentIds.has(finding.reportId)) continue;
    nodes.push({ id: finding.id, type: "finding", label: findingLabel(finding), detail: finding.text });
    edges.push({ id: `${finding.incidentId}>${finding.id}`, source: finding.incidentId, target: finding.id, relation: "has_finding", paragraphId: finding.paragraphId });
  }
  for (const recommendation of SAMPLE_RECOMMENDATIONS) {
    if (!graphDocumentIds.has(recommendation.reportId)) continue;
    nodes.push({ id: recommendation.id, type: "recommendation", label: recommendation.code, detail: recommendation.text });
    edges.push({ id: `${recommendation.incidentId}>${recommendation.id}`, source: recommendation.incidentId, target: recommendation.id, relation: "has_recommendation", paragraphId: recommendation.paragraphId });
    edges.push({ id: `${recommendation.id}>${recommendation.agencyId}`, source: recommendation.id, target: recommendation.agencyId, relation: "addressed_to", paragraphId: recommendation.paragraphId });
    usedAgencies.add(recommendation.agencyId);
  }
  for (const agency of SAMPLE_AGENCIES) {
    if (usedAgencies.has(agency.id)) nodes.push({ id: agency.id, type: "agency", label: agency.name, detail: agency.kind });
  }
  return { nodes, edges };
}
