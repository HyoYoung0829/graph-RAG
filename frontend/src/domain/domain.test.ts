import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { caseChange, median, summarize, summarizeByType } from "./evaluation-summary.ts";
import { QUESTION_TYPE_ORDER } from "./labels.ts";
import { matchExampleQuestion, normalizeQuestion } from "./question-match.ts";
import { diffAnswers, hasChanges } from "./snapshot-diff.ts";
import type { EvaluationCase, RetrievalAnswer } from "./types.ts";

function answer(partial: Partial<RetrievalAnswer>): RetrievalAnswer {
  return {
    retriever: "graphrag",
    summary: "",
    claims: [],
    unresolved: [],
    citations: [],
    paths: [],
    trace: [],
    metrics: { latencyMs: 0, costUsd: 0, evidenceTokens: 0 },
    judgement: null,
    ...partial,
  };
}

describe("diffAnswers", () => {
  it("주장 id로 새로 확인·갱신·제외를 구분한다", () => {
    const before = answer({
      claims: [
        { id: "a", text: "같음", citationIds: [], incidentIds: [] },
        { id: "b", text: "이전 문장", citationIds: [], incidentIds: [] },
        { id: "c", text: "빠짐", citationIds: [], incidentIds: [] },
      ],
      unresolved: [{ id: "u1", text: "보류", reason: "" }],
    });
    const after = answer({
      claims: [
        { id: "a", text: "같음", citationIds: [], incidentIds: [] },
        { id: "b", text: "새 문장", citationIds: [], incidentIds: [] },
        { id: "d", text: "추가", citationIds: [], incidentIds: [] },
      ],
      unresolved: [{ id: "u2", text: "새 보류", reason: "" }],
    });

    const diff = diffAnswers(before, after);
    assert.deepEqual(diff.claims.get("a"), { kind: "same" });
    assert.deepEqual(diff.claims.get("b"), { kind: "updated", previousText: "이전 문장" });
    assert.deepEqual(diff.claims.get("d"), { kind: "new" });
    assert.deepEqual(diff.removed, [{ id: "c", text: "빠짐" }]);
    assert.deepEqual(diff.resolved, [{ id: "u1", text: "보류" }]);
    assert.ok(diff.newlyUnresolved.has("u2"));
    assert.deepEqual(diff.counts, { new: 1, updated: 1, removed: 1, resolved: 1 });
    assert.equal(hasChanges(diff), true);
  });

  it("같은 답변이면 변화가 없다", () => {
    const same = answer({ claims: [{ id: "a", text: "x", citationIds: [], incidentIds: [] }] });
    assert.equal(hasChanges(diffAnswers(same, same)), false);
  });
});

describe("evaluation summary", () => {
  const make = (id: string, answerable: boolean, baseline: EvaluationCase["results"]["baseline"]["verdict"], graphrag: EvaluationCase["results"]["graphrag"]["verdict"]): EvaluationCase => ({
    id,
    question: id,
    type: answerable ? "single_incident" : "insufficient",
    answerable,
    exampleQuestionId: null,
    results: {
      baseline: { verdict: baseline, failureStage: null, note: "", latencyMs: 1000, costUsd: 0.01 },
      graphrag: { verdict: graphrag, failureStage: null, note: "", latencyMs: 3000, costUsd: 0.02 },
    },
  });

  const cases = [
    make("1", true, "wrong", "correct"),
    make("2", true, "correct", "missed"),
    make("3", true, "partial", "partial"),
    make("4", false, "wrong", "abstained_ok"),
  ];

  it("성공 여부가 바뀐 경우만 개선·퇴보로 센다", () => {
    assert.deepEqual(cases.map(caseChange), ["improved", "regressed", "same", "improved"]);
  });

  it("답할 수 있는 질문과 없는 질문을 따로 센다", () => {
    const summary = summarize(cases);
    assert.equal(summary.byRetriever.baseline.groundedCorrect, 1);
    assert.equal(summary.byRetriever.graphrag.groundedCorrect, 1);
    assert.equal(summary.byRetriever.graphrag.answerable, 3);
    assert.equal(summary.byRetriever.graphrag.abstainedOk, 1);
    assert.equal(summary.byRetriever.graphrag.unanswerable, 1);
    assert.equal(summary.improved, 2);
    assert.equal(summary.regressed, 1);
    assert.equal(summary.byRetriever.baseline.medianLatencyMs, 1000);
  });

  it("질문이 없는 유형은 제외한다", () => {
    const byType = summarizeByType(cases, QUESTION_TYPE_ORDER);
    assert.deepEqual(byType.map((item) => item.type), ["single_incident", "insufficient"]);
  });

  it("중앙값을 계산한다", () => {
    assert.equal(median([3, 1, 2]), 2);
    assert.equal(median([4, 1, 2, 3]), 2.5);
    assert.equal(median([]), 0);
  });
});

describe("matchExampleQuestion", () => {
  const questions = [
    { id: "q1", text: "가람역 탈선 사고의 원인과 안전권고는?", type: "single_incident" as const, keywords: ["가람역", "탈선", "원인"], purpose: "" },
    { id: "q2", text: "가람역 탈선 사고의 안전권고는 이행되었나?", type: "insufficient" as const, keywords: ["가람역", "이행"], purpose: "" },
  ];

  it("공백과 문장부호를 무시하고 같은 문장을 찾는다", () => {
    assert.equal(normalizeQuestion(" 가람역  탈선? "), "가람역탈선");
    assert.equal(matchExampleQuestion("가람역 탈선 사고의 원인과 안전권고는", questions)?.id, "q1");
  });

  it("핵심어를 모두 포함하면 대응한다", () => {
    assert.equal(matchExampleQuestion("가람역 권고가 실제로 이행됐는지 알려줘", questions)?.id, "q2");
  });

  it("대응하지 않으면 null을 돌려준다", () => {
    assert.equal(matchExampleQuestion("부산역 화재 원인", questions), null);
    assert.equal(matchExampleQuestion("   ", questions), null);
  });
});
