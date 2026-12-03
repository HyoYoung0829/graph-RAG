import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { SAMPLE_ANSWERS } from "./answers.ts";
import { SAMPLE_DOCUMENTS, SAMPLE_INCIDENTS, SAMPLE_PAGES, SAMPLE_SNAPSHOTS } from "./corpus.ts";
import { SAMPLE_EVALUATION_RUN } from "./evaluation.ts";
import { SAMPLE_QUESTIONS } from "./questions.ts";

describe("예시 데이터 정합성", () => {
  it("모든 예시 질문에 모든 시점의 두 답변이 있다", () => {
    for (const question of SAMPLE_QUESTIONS) {
      for (const snapshot of SAMPLE_SNAPSHOTS) {
        const answers = SAMPLE_ANSWERS[question.id]?.[snapshot.id];
        assert.ok(answers?.baseline && answers.graphrag, `${question.id}/${snapshot.id}`);
      }
    }
  });

  it("주장과 경로가 가리키는 근거가 답변 안에 있다", () => {
    for (const [questionId, bySnapshot] of Object.entries(SAMPLE_ANSWERS)) {
      for (const [snapshotId, answers] of Object.entries(bySnapshot)) {
        for (const answer of Object.values(answers)) {
          const citationIds = new Set(answer.citations.map((citation) => citation.id));
          assert.equal(citationIds.size, answer.citations.length, `${questionId}/${snapshotId} 근거 id 중복`);
          for (const claim of answer.claims) {
            for (const id of claim.citationIds) assert.ok(citationIds.has(id), `${questionId}/${snapshotId}/${claim.id} → ${id}`);
          }
          for (const graphPath of answer.paths) {
            assert.equal(graphPath.edges.length, graphPath.nodes.length - 1, `${graphPath.id} 관계 수`);
            for (const edge of graphPath.edges) {
              if (edge.citationId) assert.ok(citationIds.has(edge.citationId), `${graphPath.id} → ${edge.citationId}`);
            }
          }
        }
      }
    }
  });

  it("두 답변 모두 해당 시점에 포함된 문서만 인용한다", () => {
    for (const bySnapshot of Object.values(SAMPLE_ANSWERS)) {
      for (const [snapshotId, answers] of Object.entries(bySnapshot)) {
        const snapshot = SAMPLE_SNAPSHOTS.find((item) => item.id === snapshotId);
        assert.ok(snapshot);
        for (const answer of Object.values(answers)) {
          for (const citation of answer.citations) {
            assert.ok(snapshot.documentIds.includes(citation.documentId), `${snapshotId}: ${citation.documentId}`);
          }
        }
      }
    }
  });

  it("시점 문서는 수집 기준일 이전에 공개되었다", () => {
    for (const snapshot of SAMPLE_SNAPSHOTS) {
      for (const documentId of snapshot.documentIds) {
        const document = SAMPLE_DOCUMENTS.find((item) => item.id === documentId);
        assert.ok(document && document.publishedAt <= snapshot.asOf, `${snapshot.id}: ${documentId}`);
      }
    }
  });

  it("문서 쪽수와 사건 참조가 맞다", () => {
    const incidentIds = new Set(SAMPLE_INCIDENTS.map((incident) => incident.id));
    for (const document of SAMPLE_DOCUMENTS) {
      const pages = SAMPLE_PAGES.filter((item) => item.documentId === document.id);
      assert.equal(pages.length, document.pageCount, document.id);
      for (const id of document.incidentIds) assert.ok(incidentIds.has(id));
    }
  });

  it("예시 문서 첫 쪽에 가상 자료 안내가 있다", () => {
    for (const document of SAMPLE_DOCUMENTS) {
      const first = SAMPLE_PAGES.find((item) => item.documentId === document.id && item.page === 1);
      assert.match(first?.paragraphs[0].text ?? "", /가상의 예시/);
    }
  });

  it("평가 사례 id가 고유하고 예시 질문을 올바르게 가리킨다", () => {
    const ids = SAMPLE_EVALUATION_RUN.cases.map((item) => item.id);
    assert.equal(new Set(ids).size, ids.length);
    const questionIds = new Set(SAMPLE_QUESTIONS.map((question) => question.id));
    for (const item of SAMPLE_EVALUATION_RUN.cases) {
      if (item.exampleQuestionId) assert.ok(questionIds.has(item.exampleQuestionId));
      if (!item.answerable) {
        for (const result of Object.values(item.results)) {
          assert.ok(["abstained_ok", "wrong"].includes(result.verdict), `${item.id}: 답할 수 없는 질문의 판정`);
        }
      }
    }
  });
});
