"use client";

import { useState } from "react";

import { cn } from "@/components/ui/cn";
import { QUESTION_TYPE_LABEL, RETRIEVER_LABEL } from "@/domain/labels";
import type { TypeSummary } from "@/domain/evaluation-summary";
import type { RetrieverKind } from "@/domain/types";

const RETRIEVERS: RetrieverKind[] = ["baseline", "graphrag"];
const BAR_CLASS: Record<RetrieverKind, string> = { baseline: "bg-baseline", graphrag: "bg-graph" };

function successOf(summary: TypeSummary, retriever: RetrieverKind) {
  const result = summary.byRetriever[retriever];
  return result.groundedCorrect + result.abstainedOk;
}

/** 유형별 성공 수를 두 방식의 막대로 비교한다. 표 자체가 수치를 담고, 막대는 비교를 돕는다. */
export function TypeBreakdown({ summaries }: { summaries: TypeSummary[] }) {
  const [hover, setHover] = useState<string | null>(null);

  return (
    <div className="rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
        <h2 className="text-base font-semibold">질문 유형별 결과</h2>
        <ul className="flex gap-4 text-xs text-ink-muted" aria-label="범례">
          {RETRIEVERS.map((retriever) => (
            <li key={retriever} className="flex items-center gap-1.5">
              <span className={cn("h-2.5 w-4 rounded-sm", BAR_CLASS[retriever])} aria-hidden />
              {RETRIEVER_LABEL[retriever]}
            </li>
          ))}
        </ul>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">질문 유형별 기준선과 GraphRAG의 성공 수. 답할 수 있는 질문은 근거를 갖춘 정답, 답할 수 없는 질문은 적절한 보류를 성공으로 셉니다.</caption>
          <thead className="text-xs text-ink-muted">
            <tr className="border-b border-line">
              <th scope="col" className="px-4 py-2 font-medium sm:pl-5">유형</th>
              <th scope="col" className="px-2 py-2 font-medium sm:w-[52%] sm:px-4">성공 / 질문 수</th>
              <th scope="col" className="px-4 py-2 text-right font-medium max-sm:hidden">개선</th>
              <th scope="col" className="px-4 py-2 pr-5 text-right font-medium max-sm:hidden">퇴보</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {summaries.map((summary) => {
              const unanswerable = summary.byRetriever.baseline.answerable === 0;
              return (
                <tr
                  key={summary.type}
                  className={cn("align-middle transition-colors", hover === summary.type && "bg-paper/70")}
                  onMouseEnter={() => setHover(summary.type)}
                  onMouseLeave={() => setHover(null)}
                >
                  <th scope="row" className="px-4 py-3 font-medium sm:pl-5">
                    {QUESTION_TYPE_LABEL[summary.type]}
                    <span className="block text-xs font-normal text-ink-subtle">
                      {unanswerable ? "성공 = 적절히 보류" : "성공 = 근거를 갖춘 정답"}
                    </span>
                    <span className="mt-0.5 block text-xs font-normal tabular text-ink-muted sm:hidden">
                      개선 {summary.improved} · 퇴보 {summary.regressed}
                    </span>
                  </th>
                  <td className="py-3 pl-1 pr-4 sm:px-4">
                    <div className="space-y-[2px]">
                      {RETRIEVERS.map((retriever) => {
                        const success = successOf(summary, retriever);
                        const ratio = summary.total === 0 ? 0 : success / summary.total;
                        return (
                          <div
                            key={retriever}
                            className="grid grid-cols-[minmax(0,1fr)_2.5rem] items-center gap-x-2 sm:grid-cols-[4.75rem_minmax(0,1fr)_2.75rem]"
                            title={`${RETRIEVER_LABEL[retriever]}: ${success} / ${summary.total}`}
                          >
                            <span className="text-xs text-ink-muted max-sm:sr-only">{RETRIEVER_LABEL[retriever]}</span>
                            <span className="relative h-3 rounded-r bg-sunken/70" aria-hidden>
                              <span
                                className={cn("absolute inset-y-0 left-0 rounded-r-[4px]", BAR_CLASS[retriever])}
                                style={{ width: `${Math.max(ratio * 100, ratio > 0 ? 2 : 0)}%` }}
                              />
                            </span>
                            <span className="tabular text-right text-[0.8125rem] font-medium">{success}/{summary.total}</span>
                          </div>
                        );
                      })}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right tabular max-sm:hidden">{summary.improved}</td>
                  <td className="px-4 py-3 pr-5 text-right tabular max-sm:hidden">{summary.regressed}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
