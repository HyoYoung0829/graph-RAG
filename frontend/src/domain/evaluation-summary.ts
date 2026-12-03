import { isSuccess } from "./labels.ts";
import type { EvaluationCase, QuestionType, RetrieverKind } from "./types.ts";

export type CaseChange = "improved" | "regressed" | "same";

/** 기준선 대비 GraphRAG 결과가 나아졌는지. 성공 여부가 바뀐 경우만 개선·퇴보로 본다. */
export function caseChange(item: EvaluationCase): CaseChange {
  const before = isSuccess(item.results.baseline.verdict);
  const after = isSuccess(item.results.graphrag.verdict);
  if (!before && after) return "improved";
  if (before && !after) return "regressed";
  return "same";
}

export type RetrieverSummary = {
  /** 답할 수 있는 질문 중 근거를 갖춘 정답 수 */
  groundedCorrect: number;
  answerable: number;
  /** 답할 수 없는 질문 중 적절히 보류한 수 */
  abstainedOk: number;
  unanswerable: number;
  medianLatencyMs: number;
  meanCostUsd: number;
};

export type TypeSummary = {
  type: QuestionType;
  total: number;
  byRetriever: Record<RetrieverKind, RetrieverSummary>;
  improved: number;
  regressed: number;
};

export function median(values: number[]) {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[middle - 1] + sorted[middle]) / 2 : sorted[middle];
}

function summarizeRetriever(cases: EvaluationCase[], retriever: RetrieverKind): RetrieverSummary {
  const answerableCases = cases.filter((item) => item.answerable);
  const unanswerableCases = cases.filter((item) => !item.answerable);
  const results = cases.map((item) => item.results[retriever]);
  return {
    groundedCorrect: answerableCases.filter((item) => item.results[retriever].verdict === "correct").length,
    answerable: answerableCases.length,
    abstainedOk: unanswerableCases.filter((item) => item.results[retriever].verdict === "abstained_ok").length,
    unanswerable: unanswerableCases.length,
    medianLatencyMs: median(results.map((result) => result.latencyMs)),
    meanCostUsd: results.length === 0 ? 0 : results.reduce((sum, result) => sum + result.costUsd, 0) / results.length,
  };
}

export function summarize(cases: EvaluationCase[]) {
  const changes = cases.map(caseChange);
  return {
    total: cases.length,
    byRetriever: {
      baseline: summarizeRetriever(cases, "baseline"),
      graphrag: summarizeRetriever(cases, "graphrag"),
    } satisfies Record<RetrieverKind, RetrieverSummary>,
    improved: changes.filter((change) => change === "improved").length,
    regressed: changes.filter((change) => change === "regressed").length,
  };
}

export function summarizeByType(cases: EvaluationCase[], order: QuestionType[]): TypeSummary[] {
  return order
    .map((type) => {
      const typed = cases.filter((item) => item.type === type);
      const summary = summarize(typed);
      return { type, total: typed.length, byRetriever: summary.byRetriever, improved: summary.improved, regressed: summary.regressed };
    })
    .filter((summary) => summary.total > 0);
}
