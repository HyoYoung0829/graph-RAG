import assert from "node:assert/strict";
import test from "node:test";

import { buildMatrix, filterRows, groupScores, leadOverNoise, methodStats, noisePoints, percent, scenarioName, scenarioOf, verdictOf } from "./evaluation-model.ts";

const judged = (correct: "correct" | "partial" | "wrong", fatal: string[] = []) => ({
  correct,
  fatal,
  note: "",
  score: fatal.length ? 0 : { correct: 1, partial: 0.5, wrong: 0 }[correct],
});
const item = (question_id: string, method: string, judgement: ReturnType<typeof judged> | null, answerability = "A") => ({
  question_id,
  method,
  judgement,
  answerability,
  question: `${question_id} 질문`,
});

test("percent는 점수 ÷ 채점 문항 수를 반올림한 정수", () => {
  assert.equal(percent(15.5, 21), 74);
  assert.equal(percent(21, 21), 100);
  assert.equal(percent(0, 0), null);
});

test("noisePoints는 1.5점을 퍼센트 포인트로 바꾼다", () => {
  assert.equal(noisePoints(21), 7.1);
  assert.equal(noisePoints(0), null);
});

test("치명 오류가 있으면 정답 표시와 관계없이 치명", () => {
  assert.equal(verdictOf(item("s1-1", "a", judged("correct", ["다른 사고 섞기"]))), "fatal");
  assert.equal(verdictOf(item("s1-1", "a", judged("partial"))), "partial");
  assert.equal(verdictOf(item("s1-1", "a", null)), "none");
});

test("시나리오는 질문 ID 앞부분", () => {
  assert.equal(scenarioOf("s2-7"), "s2");
  assert.equal(scenarioOf("dev-01"), "기타");
  assert.equal(scenarioName("s1"), "S1 새 사고 대응");
  assert.equal(scenarioName("기타"), "기타");
  assert.equal(scenarioOf("mh-04"), "mh");
  assert.equal(scenarioName("gl"), "② 전체 요약");
});

test("methodStats는 판정 갯수를 세고 같은 최고점은 모두 1위", () => {
  const cases = [item("s1-1", "a", judged("correct")), item("s1-2", "a", judged("wrong", ["x"])), item("s1-1", "b", judged("partial"))];
  const stats = methodStats(
    [
      { method: "a", score: 1, judged: 2, fatal: 1 },
      { method: "b", score: 1, judged: 2, fatal: 0 },
    ],
    cases,
  );
  assert.deepEqual(stats[0].counts, { correct: 1, partial: 0, wrong: 0, fatal: 1 });
  assert.equal(stats[0].percent, 50);
  assert.deepEqual(stats.map((s) => s.best), [true, true]);
  // 방식이 하나면 강조하지 않는다.
  assert.equal(methodStats([{ method: "a", score: 1, judged: 2, fatal: 0 }], cases)[0].best, false);
});

test("leadOverNoise는 1위와 2위 차이를 흔들림과 견준다", () => {
  assert.deepEqual(leadOverNoise([{ method: "a", score: 17.5, judged: 21, fatal: 0 }, { method: "b", score: 15.5, judged: 21, fatal: 0 }]), { gap: 2, beyondNoise: true });
  assert.deepEqual(leadOverNoise([{ method: "a", score: 16, judged: 21, fatal: 0 }, { method: "b", score: 15.5, judged: 21, fatal: 0 }]), { gap: 0.5, beyondNoise: false });
  assert.equal(leadOverNoise([{ method: "a", score: 1, judged: 1, fatal: 0 }]), null);
});

test("buildMatrix는 질문별로 묶고 판정이 갈린 질문을 표시한다", () => {
  const rows = buildMatrix([
    item("s1-1", "a", judged("correct")),
    item("s1-1", "b", judged("correct")),
    item("s2-1", "a", judged("correct"), "C"),
    item("s2-1", "b", judged("correct", ["x"]), "C"),
    item("s3-1", "a", judged("wrong")),
    item("s3-1", "b", null),
  ]);
  assert.deepEqual(rows.map((r) => r.questionId), ["s1-1", "s2-1", "s3-1"]);
  assert.deepEqual(rows.map((r) => r.split), [false, true, false]);
  assert.deepEqual(filterRows(rows, { scenario: null, answerability: null, splitOnly: true }).map((r) => r.questionId), ["s2-1"]);
  assert.deepEqual(filterRows(rows, { scenario: "s3", answerability: null, splitOnly: false }).map((r) => r.questionId), ["s3-1"]);
  assert.deepEqual(filterRows(rows, { scenario: null, answerability: "C", splitOnly: false }).map((r) => r.questionId), ["s2-1"]);
});

test("유형별 평가: 나눔으로 거르고 묶음별 점수를 낸다", () => {
  const j = (score: number, fatal: string[] = []) => ({ correct: score === 1 ? ("correct" as const) : ("partial" as const), fatal, note: "", score });
  const cases = [
    { method: "vector", question_id: "mh-01", question: "q1", answerability: "A", split: "dev", judgement: j(1) },
    { method: "graph", question_id: "mh-01", question: "q1", answerability: "A", split: "dev", judgement: j(0.5) },
    { method: "vector", question_id: "mh-02", question: "q2", answerability: "A", split: "test", judgement: j(0, ["치명"]) },
    { method: "graph", question_id: "mh-02", question: "q2", answerability: "A", split: "test", judgement: j(1) },
    { method: "vector", question_id: "gl-01", question: "q3", answerability: "A", split: "test", judgement: null },
  ];
  const rows = buildMatrix(cases);
  assert.deepEqual(filterRows(rows, { scenario: null, answerability: null, splitOnly: false, part: "test" }).map((r) => r.questionId), ["mh-02", "gl-01"]);
  const g = groupScores(rows, ["vector", "graph"]);
  assert.deepEqual(g.map((x) => [x.group, x.total]), [["mh", 2], ["gl", 1]]);
  assert.deepEqual(g[0].scores, { vector: { score: 1, judged: 2 }, graph: { score: 1.5, judged: 2 } });
  assert.deepEqual(g[1].scores.vector, { score: 0, judged: 0 });
});
