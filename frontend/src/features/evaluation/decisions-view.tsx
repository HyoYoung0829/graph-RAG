"use client";

import { Check } from "lucide-react";

import { api, unwrap, type Decision } from "@/api/client";
import { cn } from "@/components/ui/cn";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";

/** 고른 선택지 이름. */
function chosenName(d: Decision) {
  return d.options.find((o) => o.chosen)?.name ?? "–";
}

/** 갈림길 하나: 왜 생겼나 → 무엇으로 시험했나 → 선택지별 결과 막대 → 그래서 무엇을 골랐나. */
function DecisionCard({ decision }: { decision: Decision }) {
  return (
    <article
      id={`decision-${decision.id}`}
      aria-labelledby={`decision-${decision.id}-title`}
      className="scroll-mt-24 rounded-2xl bg-surface px-6 py-5 shadow-[var(--shadow-card)] ring-1 ring-line"
    >
      <p className="text-xs font-semibold text-action">
        {decision.stage}
      </p>
      <h3 id={`decision-${decision.id}-title`} className="mt-1 text-base font-bold tracking-[-0.01em]">
        {decision.title}
      </h3>
      <p className="mt-1.5 text-sm leading-6 text-ink-muted">{decision.why}</p>

      <div className="mt-4 rounded-xl bg-paper/70 px-4 py-3.5 ring-1 ring-line">
        <p className="text-xs leading-5 text-ink-muted">
          <span className="font-semibold text-ink-subtle">시험 </span>
          {decision.test}
        </p>
        <p className="mt-2 text-xs font-semibold text-ink-subtle">{decision.metric}</p>
        <ul className="mt-2 space-y-2.5">
          {decision.options.map((o) => {
            const width = Math.max(0, Math.min(100, (o.value / decision.scale_max) * 100));
            return (
              <li key={o.name} className="grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-[minmax(12rem,18rem)_1fr]">
                <div className="min-w-0">
                  <p className={cn("flex items-center gap-1.5 text-sm", o.chosen ? "font-bold text-ink" : "font-medium text-ink-muted")}>
                    {o.chosen && <Check aria-hidden className="size-4 shrink-0 text-action" strokeWidth={2.75} />}
                    <span>{o.name}</span>
                    {o.chosen && <span className="sr-only">(선택)</span>}
                  </p>
                  <p className="text-xs leading-5 text-ink-subtle">{o.note}</p>
                </div>
                <div className="flex items-center gap-3 self-center">
                  <div className="relative h-5 flex-1 rounded-md bg-line/45" aria-hidden>
                    <div
                      className={cn("absolute inset-y-0 left-0 rounded-md", o.chosen ? "bg-action" : "bg-ink-muted/40")}
                      style={{ width: `${width}%`, minWidth: o.value > 0 ? "3px" : 0 }}
                    />
                  </div>
                  <span className={cn("w-16 text-right text-sm tabular", o.chosen ? "font-bold text-action" : "font-semibold text-ink-muted")}>
                    {o.display}
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      </div>

      <p className="mt-4 text-sm leading-6">
        <span className="font-bold text-action">→ 선택 </span>
        {decision.conclusion}
      </p>
      <p className="mt-2 font-mono text-[0.6875rem] text-ink-subtle">기록: {decision.doc}</p>
    </article>
  );
}

/** 단계별 기술 선택과 근거. 맨 위 요약표에서 갈림길로 바로 간다. */
export function DecisionsSection() {
  const { resource, retry } = useResource("eval-decisions", (signal) => unwrap(api.GET("/api/evaluation/decisions", { signal })));
  if (resource.status === "loading") return <p role="status" className="text-sm text-ink-muted">단계별 선택을 불러오는 중…</p>;
  if (resource.status === "error") {
    return (
      <StateMessage tone="error" title="단계별 선택을 불러오지 못했습니다" onRetry={retry}>
        {resource.message}
      </StateMessage>
    );
  }
  const list = resource.data;
  return (
    <section aria-labelledby="decisions-heading" className="space-y-4">
      <div>
        <h2 id="decisions-heading" className="text-lg font-bold tracking-[-0.02em]">
          단계별 기술 선택과 근거
        </h2>
        <p className="mt-1 text-sm leading-6 text-ink-muted">
          개발 단계마다 갈림길에서 두 가지 이상을 시험하고, 결과를 보고 골랐습니다. 갈림길마다 질문과 채점 방식이 달라 점수는 한 카드 안에서만 비교합니다.
        </p>
      </div>
      <div className="overflow-x-auto rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
        <table className="w-full min-w-[36rem] text-sm">
          <caption className="sr-only">갈림길 요약</caption>
          <thead>
            <tr className="border-b border-line text-left text-xs text-ink-subtle">
              <th scope="col" className="px-5 py-2.5 font-medium">단계</th>
              <th scope="col" className="px-3 py-2.5 font-medium">갈림길</th>
              <th scope="col" className="px-5 py-2.5 font-medium">고른 것</th>
            </tr>
          </thead>
          <tbody>
            {list.map((d) => (
              <tr key={d.id} className="border-b border-line/60 last:border-0">
                <td className="whitespace-nowrap px-5 py-2.5 text-xs text-ink-muted">
                  {d.stage}
                </td>
                <td className="px-3 py-2.5">
                  <a href={`#decision-${d.id}`} className="font-medium text-ink underline-offset-2 hover:text-action hover:underline">
                    {d.title}
                  </a>
                </td>
                <td className="px-5 py-2.5 font-semibold text-action">{chosenName(d)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="space-y-4">
        {list.map((d) => (
          <DecisionCard key={d.id} decision={d} />
        ))}
      </div>
    </section>
  );
}
