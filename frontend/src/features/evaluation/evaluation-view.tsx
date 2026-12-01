"use client";

import { ArrowDownRight, ArrowUpRight, Equal } from "lucide-react";

import { cn } from "@/components/ui/cn";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { summarize, summarizeByType, type RetrieverSummary } from "@/domain/evaluation-summary";
import { FAILURE_STAGE_LABEL, QUESTION_TYPE_ORDER, RETRIEVER_LABEL, formatCost, formatDate, formatLatency } from "@/domain/labels";
import type { FailureStage, RetrieverKind } from "@/domain/types";

import { RetrieverBadge } from "@/features/ask/retriever-badge";

import { CaseList } from "./case-list";
import { TypeBreakdown } from "./type-breakdown";

const RETRIEVERS: RetrieverKind[] = ["baseline", "graphrag"];

function PairedStat({
  label,
  hint,
  values,
}: {
  label: string;
  hint: string;
  values: Record<RetrieverKind, string>;
}) {
  return (
    <div className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <dt className="text-[0.6875rem] font-semibold uppercase tracking-[0.08em] text-ink-subtle">{label}</dt>
      <dd className="mt-3 space-y-2">
        {RETRIEVERS.map((retriever) => (
          <p key={retriever} className="flex items-center justify-between gap-3">
            <RetrieverBadge retriever={retriever} size="sm" />
            <span className="tabular text-2xl font-bold tracking-[-0.03em]">{values[retriever]}</span>
          </p>
        ))}
        <p className="border-t border-line pt-2.5 text-xs leading-5 text-ink-subtle">{hint}</p>
      </dd>
    </div>
  );
}

function FailureStages({ stages }: { stages: { stage: FailureStage; counts: Record<RetrieverKind, number> }[] }) {
  return (
    <section aria-labelledby="failure-heading" className="rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="border-b border-line px-4 py-3 sm:px-5">
        <h2 id="failure-heading" className="text-base font-semibold">실패가 생긴 단계</h2>
        <p className="mt-0.5 text-[0.8125rem] text-ink-muted">성공하지 못한 판정을 원인 단계별로 셉니다.</p>
      </div>
      <table className="w-full text-left text-sm">
        <caption className="sr-only">실패 단계별 건수</caption>
        <thead className="text-xs text-ink-muted">
          <tr className="border-b border-line">
            <th scope="col" className="px-4 py-2 font-medium sm:pl-5">단계</th>
            {RETRIEVERS.map((retriever) => (
              <th key={retriever} scope="col" className="px-4 py-2 text-right font-medium sm:pr-5">{RETRIEVER_LABEL[retriever]}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {stages.map(({ stage, counts }) => (
            <tr key={stage}>
              <th scope="row" className="px-4 py-2.5 font-medium sm:pl-5">{FAILURE_STAGE_LABEL[stage]}</th>
              {RETRIEVERS.map((retriever) => (
                <td key={retriever} className={cn("px-4 py-2.5 text-right tabular sm:pr-5", counts[retriever] === 0 && "text-ink-subtle")}>
                  {counts[retriever]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function ChangeSplit({ improved, regressed, total }: { improved: number; regressed: number; total: number }) {
  const same = total - improved - regressed;
  const segments = [
    { key: "improved", label: "개선", value: improved, bar: "bg-emerald-500", icon: ArrowUpRight, text: "text-supported" },
    { key: "same", label: "변화 없음", value: same, bar: "bg-zinc-300", icon: Equal, text: "text-ink-muted" },
    { key: "regressed", label: "퇴보", value: regressed, bar: "bg-rose-500", icon: ArrowDownRight, text: "text-danger" },
  ];
  return (
    <section aria-labelledby="change-heading" className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="change-heading" className="text-sm font-semibold">기준선 대비 GraphRAG의 질문별 변화</h2>
        <p className="text-xs text-ink-subtle">전체 {total}문항 · 성공 여부가 바뀐 질문만 개선·퇴보로 셉니다</p>
      </div>
      <div className="mt-3 flex h-2.5 gap-[2px] overflow-hidden rounded-full" aria-hidden>
        {segments.map((segment) => segment.value > 0 && (
          <span key={segment.key} className={cn("h-full first:rounded-l-full last:rounded-r-full", segment.bar)} style={{ width: `${(segment.value / total) * 100}%` }} />
        ))}
      </div>
      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1">
        {segments.map(({ key, label, value, bar, icon: Icon, text }) => (
          <div key={key} className="flex items-center gap-2 text-sm">
            <span className={cn("size-2 rounded-full", bar)} aria-hidden />
            <dt className="flex items-center gap-1 text-ink-muted"><Icon className={cn("size-3.5", text)} aria-hidden />{label}</dt>
            <dd className="tabular font-bold text-ink">{value}건</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function ratio(summary: RetrieverSummary, kind: "answerable" | "unanswerable") {
  return kind === "answerable" ? `${summary.groundedCorrect} / ${summary.answerable}` : `${summary.abstainedOk} / ${summary.unanswerable}`;
}

export function EvaluationView() {
  const { resource, retry } = useResource("evaluation", async (options) => {
    const [run, overview] = await Promise.all([dataSource.getEvaluationRun(options), dataSource.getCorpusOverview(options)]);
    return { run, snapshot: overview.snapshots.find((item) => item.id === run.snapshotId) ?? null };
  });

  if (resource.status === "loading") {
    return (
      <div aria-busy="true" className="space-y-4">
        <p role="status" className="text-sm text-ink-muted">평가 결과를 불러오는 중입니다…</p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-hidden>
          {[0, 1, 2, 3].map((index) => <div key={index} className="skeleton h-32" />)}
        </div>
        <div className="skeleton h-64" aria-hidden />
      </div>
    );
  }
  if (resource.status === "error") {
    return <StateMessage tone="error" title="평가 결과를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;
  }

  const { run, snapshot } = resource.data;
  if (run.cases.length === 0) {
    return <StateMessage tone="empty" title="아직 평가 결과가 없습니다">평가 세트를 실행하면 질문 유형별 결과와 개선·퇴보 사례가 여기에 표시됩니다.</StateMessage>;
  }

  const total = summarize(run.cases);
  const byType = summarizeByType(run.cases, QUESTION_TYPE_ORDER);
  const stageCounts = new Map<FailureStage, Record<RetrieverKind, number>>();
  for (const item of run.cases) {
    for (const retriever of RETRIEVERS) {
      const stage = item.results[retriever].failureStage;
      if (!stage) continue;
      const counts = stageCounts.get(stage) ?? { baseline: 0, graphrag: 0 };
      counts[retriever] += 1;
      stageCounts.set(stage, counts);
    }
  }
  const stages = (Object.keys(FAILURE_STAGE_LABEL) as FailureStage[])
    .filter((stage) => stageCounts.has(stage))
    .map((stage) => ({ stage, counts: stageCounts.get(stage)! }));

  return (
    <div className="space-y-6">
      <section aria-labelledby="conditions-heading" className="rounded-2xl bg-sample-soft/70 ring-1 ring-sample-line px-4 py-3.5 sm:px-5">
        <h2 id="conditions-heading" className="text-sm font-semibold">
          {run.label} <span className="font-normal text-sample">— 화면 시연용 가상 수치이며 측정 결과가 아닙니다</span>
        </h2>
        <dl className="mt-2 grid gap-x-6 gap-y-1.5 text-[0.8125rem] sm:grid-cols-2 lg:grid-cols-4">
          <div><dt className="text-xs text-ink-muted">자료 시점</dt><dd className="font-medium">{snapshot ? `${snapshot.label} (${formatDate(snapshot.asOf)} 기준, 문서 ${snapshot.documentIds.length}건)` : run.snapshotId}</dd></div>
          <div><dt className="text-xs text-ink-muted">평가 질문</dt><dd className="font-medium">{run.questionSet}</dd></div>
          <div><dt className="text-xs text-ink-muted">답변 모델</dt><dd className="font-medium">{run.model} · 두 방식 동일</dd></div>
          <div><dt className="text-xs text-ink-muted">근거 토큰 예산</dt><dd className="tabular font-medium">질문당 최대 {run.evidenceTokenBudget.toLocaleString("ko-KR")} · 두 방식 동일</dd></div>
        </dl>
      </section>

      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <PairedStat
          label="근거를 갖춘 정답"
          hint="답할 수 있는 질문 중, 필수 근거를 인용한 정답"
          values={{ baseline: ratio(total.byRetriever.baseline, "answerable"), graphrag: ratio(total.byRetriever.graphrag, "answerable") }}
        />
        <PairedStat
          label="적절히 보류"
          hint="자료로 답할 수 없는 질문 중, 확인할 수 없다고 답한 수"
          values={{ baseline: ratio(total.byRetriever.baseline, "unanswerable"), graphrag: ratio(total.byRetriever.graphrag, "unanswerable") }}
        />
        <PairedStat
          label="지연 시간 중앙값"
          hint="질문 입력부터 답변 완료까지"
          values={{ baseline: formatLatency(total.byRetriever.baseline.medianLatencyMs), graphrag: formatLatency(total.byRetriever.graphrag.medianLatencyMs) }}
        />
        <PairedStat
          label="질문당 평균 비용"
          hint="검색·생성 모델 호출 합계"
          values={{ baseline: formatCost(total.byRetriever.baseline.meanCostUsd), graphrag: formatCost(total.byRetriever.graphrag.meanCostUsd) }}
        />
      </dl>

      <ChangeSplit improved={total.improved} regressed={total.regressed} total={total.total} />

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <TypeBreakdown summaries={byType} />
        <FailureStages stages={stages} />
      </div>

      <CaseList cases={run.cases} snapshotId={run.snapshotId} />
    </div>
  );
}
