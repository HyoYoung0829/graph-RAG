import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { SAMPLE_AGENCIES, SAMPLE_DOCUMENTS, SAMPLE_FINDINGS, SAMPLE_INCIDENTS, SAMPLE_RECOMMENDATIONS, findParagraph } from "./corpus.ts";
import { buildKnowledgeGraph, getIncidentDetail, listIncidents, listRecommendations, listReports } from "./knowledge-base.ts";

describe("지식 베이스 예시 자료", () => {
  it("수백 건 규모를 갖는다", () => {
    assert.ok(SAMPLE_DOCUMENTS.length >= 150);
    assert.ok(SAMPLE_INCIDENTS.length >= 100);
  });

  it("id가 겹치지 않는다", () => {
    for (const items of [SAMPLE_DOCUMENTS, SAMPLE_INCIDENTS, SAMPLE_FINDINGS, SAMPLE_RECOMMENDATIONS, SAMPLE_AGENCIES]) {
      const ids = items.map((item) => item.id);
      assert.equal(new Set(ids).size, ids.length);
    }
    const codes = SAMPLE_INCIDENTS.map((incident) => incident.code);
    assert.equal(new Set(codes).size, codes.length);
  });

  it("조사 결과와 안전권고는 실제 문단을 근거로 가진다", () => {
    for (const item of [...SAMPLE_FINDINGS, ...SAMPLE_RECOMMENDATIONS]) {
      const found = findParagraph(item.paragraphId);
      assert.ok(found, `${item.id} → ${item.paragraphId}`);
      assert.equal(found.page.documentId, item.reportId);
    }
  });

  it("안전권고의 대상 기관과 사건이 존재한다", () => {
    const agencyIds = new Set(SAMPLE_AGENCIES.map((agency) => agency.id));
    const incidentIds = new Set(SAMPLE_INCIDENTS.map((incident) => incident.id));
    for (const recommendation of SAMPLE_RECOMMENDATIONS) {
      assert.ok(agencyIds.has(recommendation.agencyId));
      assert.ok(incidentIds.has(recommendation.incidentId));
    }
  });

  it("처리에 실패한 보고서는 추출 결과가 없다", () => {
    for (const document of SAMPLE_DOCUMENTS.filter((item) => item.processing.status === "failed")) {
      assert.equal(document.processing.entityCount, 0);
      assert.ok(!SAMPLE_FINDINGS.some((finding) => finding.reportId === document.id));
    }
  });
});

describe("지식 그래프", () => {
  const graph = buildKnowledgeGraph();

  it("모든 관계의 양 끝 노드가 있다", () => {
    const nodeIds = new Set(graph.nodes.map((node) => node.id));
    assert.equal(nodeIds.size, graph.nodes.length);
    for (const edge of graph.edges) {
      assert.ok(nodeIds.has(edge.source), `${edge.id} source`);
      assert.ok(nodeIds.has(edge.target), `${edge.id} target`);
    }
  });

  it("그래프에 반영되지 않은 보고서는 제외한다", () => {
    const pending = SAMPLE_DOCUMENTS.filter((document) => document.processing.status !== "indexed").map((document) => document.id);
    assert.ok(pending.length > 0);
    for (const id of pending) assert.ok(!graph.nodes.some((node) => node.id === id));
  });
});

describe("목록 조회", () => {
  it("검색·필터·정렬·페이지를 적용한다", () => {
    const page = listIncidents({ search: "분기기", page: 1, pageSize: 5, sort: { field: "occurredAt", direction: "desc" } });
    assert.ok(page.total > 5);
    assert.equal(page.items.length, 5);
    assert.ok(page.items.every((row) => `${row.title}${row.category}`.includes("분기기")));
    for (let index = 1; index < page.items.length; index += 1) {
      assert.ok(page.items[index - 1].occurredAt >= page.items[index].occurredAt);
    }
  });

  it("범위를 넘은 페이지는 마지막 페이지로 맞춘다", () => {
    const page = listReports({ page: 999, pageSize: 20 });
    assert.equal(page.page, Math.ceil(page.total / 20));
    assert.ok(page.items.length > 0);
  });

  it("필터를 조합한다", () => {
    const page = listRecommendations({ filters: { agencyId: "ag-garam" }, page: 1, pageSize: 50 });
    assert.equal(page.total, 4);
    assert.ok(page.items.every((row) => row.agencyName === "가람교통공사"));
  });

  it("사건 상세는 보고서를 공개일 순서로 돌려준다", () => {
    const detail = getIncidentDetail("inc-c");
    assert.ok(detail);
    assert.deepEqual(detail.reports.map((report) => report.id), ["doc-03", "doc-05"]);
    assert.ok(detail.findings.some((finding) => finding.superseded));
  });
});
