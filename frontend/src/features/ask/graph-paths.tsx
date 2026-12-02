"use client";

import { Fragment } from "react";

import { cn } from "@/components/ui/cn";
import { NODE_TYPE_LABEL } from "@/domain/labels";
import type { GraphNodeType, RetrievalAnswer } from "@/domain/types";

const NODE_STYLE: Record<GraphNodeType, { box: string; dot: string }> = {
  incident: { box: "bg-surface ring-ink/25", dot: "bg-ink" },
  finding: { box: "bg-surface ring-line-strong", dot: "bg-unresolved" },
  recommendation: { box: "bg-surface ring-graph/30", dot: "bg-graph" },
  agency: { box: "bg-surface ring-action/30", dot: "bg-action" },
  report: { box: "bg-surface ring-line-strong", dot: "bg-ink-subtle" },
};

/**
 * 그래프 탐색 경로를 노드 → 관계 → 노드 목록으로 보여준다.
 * 관계마다 근거가 있으면 해당 원문을 열 수 있다.
 */
export function GraphPaths({ answer, onOpenEvidence }: { answer: RetrievalAnswer; onOpenEvidence: (citationId: string | null) => void }) {
  return (
    <ul className="mt-2.5 space-y-2">
      {answer.paths.map((path) => (
        <li key={path.id} className="rounded-xl bg-[radial-gradient(circle_at_1px_1px,rgb(16_16_24/0.07)_1px,transparent_0)] bg-[length:14px_14px] p-2.5 ring-1 ring-inset ring-line">
          <ol className="flex flex-wrap items-center gap-x-1 gap-y-2" aria-label="경로">
            {path.nodes.map((node, index) => {
              const edge = index < path.edges.length ? path.edges[index] : null;
              const citationNumber = edge?.citationId ? answer.citations.findIndex((citation) => citation.id === edge.citationId) + 1 : 0;
              const style = NODE_STYLE[node.type];
              return (
                <Fragment key={`${node.id}-${index}`}>
                  <li className={cn("flex min-w-0 items-center gap-2 rounded-lg px-2.5 py-1.5 shadow-[var(--shadow-card)] ring-1", style.box)}>
                    <span className={cn("size-1.5 shrink-0 rounded-full", style.dot)} aria-hidden />
                    <span className="leading-tight">
                      <span className="block text-[0.625rem] font-semibold uppercase tracking-wide text-ink-subtle">{NODE_TYPE_LABEL[node.type]}</span>
                      <span className="block text-[0.8125rem] font-semibold">{node.label}</span>
                    </span>
                  </li>
                  {edge && (
                    <li className="flex items-center text-[0.6875rem] text-ink-muted" aria-label={`관계: ${edge.label}`}>
                      <span className="h-px w-2.5 bg-line-strong" aria-hidden />
                      {edge.citationId ? (
                        <button
                          type="button"
                          onClick={() => onOpenEvidence(edge.citationId)}
                          className="rounded-full bg-surface px-2 py-0.5 font-medium ring-1 ring-line transition-colors hover:bg-action hover:text-white hover:ring-action"
                          aria-label={`${edge.label} — 근거 ${citationNumber} 열기`}
                        >
                          {edge.label}
                          <sup className="ml-0.5 tabular">{citationNumber}</sup>
                        </button>
                      ) : (
                        <span className="rounded-full bg-sunken px-2 py-0.5 font-medium">{edge.label}</span>
                      )}
                      <span className="h-px w-1.5 bg-line-strong" aria-hidden />
                      <svg viewBox="0 0 6 8" className="h-2 w-1.5 fill-line-strong" aria-hidden><path d="M0 0l6 4-6 4z" /></svg>
                    </li>
                  )}
                </Fragment>
              );
            })}
          </ol>
        </li>
      ))}
    </ul>
  );
}
