"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo } from "react";

import { api, unwrap, type EvaluationCase, type EvaluationRun, type EvaluationRunDetail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { FilterSelect } from "@/components/ui/filter-select";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { CORRECT_NAME, answerabilityName, CORRECT_TONE, branchName, formatDate } from "@/domain/labels";

function runLabel(run: EvaluationRun) {
  return `${run.date ?? "날짜 없음"} · ${run.methods.join(" / ")}${run.judged ? " · 채점됨" : ""}`;
}

function SummaryCards({ detail }: { detail: EvaluationRunDetail }) {
  if (detail.summary.length === 0) return <p className="text-sm text-ink-muted">이 결과는 아직 채점하지 않았습니다.</p>;
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {detail.summary.map((item) => (
        <div key={item.method} className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
          <p className="font-mono text-xs font-semibold text-ink-muted">{item.method}</p>
          <p className="mt-1 text-[1.75rem] font-bold tabular leading-tight">
            {item.score.toFixed(1)}
            <span className="ml-1 text-sm font-medium text-ink-subtle">/ {item.judged}</span>
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            채점 {item.judged}문항 · 치명 오류 <span className={item.fatal > 0 ? "font-semibold text-danger" : ""}>{item.fatal}</span>
          </p>
        </div>
      ))}
    </div>
  );
}

function CaseRow({ item }: { item: EvaluationCase }) {
  const j = item.judgement;
  return (
    <div className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="font-mono font-semibold text-ink-muted">{item.method}</span>
        {j ? <Badge tone={CORRECT_TONE[j.correct]}>{CORRECT_NAME[j.correct]} · {j.score}</Badge> : <Badge tone="outline">채점 없음</Badge>}
        {item.branches.map((branch) => <Badge key={branch} tone="neutral">{branchName(branch)}</Badge>)}
        {item.first_action === "clarify" && <Badge tone="info">되물음</Badge>}
      </div>
      {j && j.fatal.length > 0 && (
        <ul className="mt-1.5 space-y-0.5 text-xs text-danger">{j.fatal.map((fatal) => <li key={fatal}>치명: {fatal}</li>)}</ul>
      )}
      {j?.note && <p className="mt-1 text-xs leading-5 text-ink-muted">{j.note}</p>}
      <details className="mt-1.5">
        <summary className="w-fit cursor-pointer text-xs font-semibold text-ink-muted hover:text-ink">답 보기</summary>
        <p className="mt-1.5 whitespace-pre-wrap rounded-lg bg-paper px-3 py-2 text-[0.8125rem] leading-6">{item.final_text || "(답 없음)"}</p>
      </details>
    </div>
  );
}

function Cases({ detail }: { detail: EvaluationRunDetail }) {
  const groups = useMemo(() => {
    const map = new Map<string, EvaluationCase[]>();
    for (const item of detail.cases) map.set(item.question_id, [...(map.get(item.question_id) ?? []), item]);
    return [...map.values()];
  }, [detail.cases]);
  return (
    <ol className="space-y-3">
      {groups.map((items) => {
        const first = items[0];
        return (
          <li key={first.question_id} className="overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
            <div className="border-b border-line bg-paper/60 px-4 py-3">
              <p className="flex flex-wrap items-center gap-1.5 text-xs text-ink-subtle">
                <span className="font-mono font-semibold text-ink-muted">{first.question_id}</span>
                <span className="tabular">기준일 {formatDate(first.as_of)}</span>
                <Badge tone="outline">{answerabilityName(first.answerability)}</Badge>
                {first.expected_dialogue && <Badge tone="info">대화: {first.expected_dialogue}</Badge>}
              </p>
              <p className="mt-1 text-sm font-medium">{first.question}</p>
            </div>
            <div className="divide-y divide-line">{items.map((item) => <CaseRow key={item.method} item={item} />)}</div>
          </li>
        );
      })}
    </ol>
  );
}

export function EvaluationView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const runs = useResource("eval-runs", (signal) => unwrap(api.GET("/api/evaluation/runs", { signal })));
  const list = runs.resource.status === "ready" ? runs.resource.data : [];
  // 기본은 채점된 가장 최근 결과다.
  const runId = params.get("run") ?? list.find((run) => run.judged)?.run_id ?? list[0]?.run_id ?? null;
  const detail = useResource(runId ? `eval-run|${runId}` : null, (signal) =>
    unwrap(api.GET("/api/evaluation/runs/{run_id}", { params: { path: { run_id: runId! } }, signal })),
  );

  if (runs.resource.status === "loading") return <p role="status" className="text-sm text-ink-muted">평가 결과 목록을 불러오는 중…</p>;
  if (runs.resource.status === "error") return <StateMessage tone="error" title="평가 결과 목록을 불러오지 못했습니다" onRetry={runs.retry}>{runs.resource.message}</StateMessage>;
  if (list.length === 0) return <StateMessage tone="empty" title="평가 결과가 없습니다">evaluation/results에 결과 파일이 없습니다.</StateMessage>;

  const current = list.find((run) => run.run_id === runId);
  return (
    <div className="space-y-6">
      <section aria-label="결과 고르기" className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-2xl bg-surface px-5 py-3.5 text-sm shadow-[var(--shadow-card)] ring-1 ring-line">
        <FilterSelect
          label="평가 결과"
          allLabel="결과를 고르세요"
          value={runId ?? undefined}
          options={list.map((run) => ({ value: run.run_id, label: runLabel(run) }))}
          onChange={(value) => value && router.replace(`${pathname}?run=${encodeURIComponent(value)}`, { scroll: false })}
          className="min-w-[18rem]"
        />
        {current && (
          <details className="ml-auto text-xs">
            <summary className="cursor-pointer font-semibold text-action">비교 조건</summary>
            <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-ink-muted">
              <span className="font-mono">{current.run_id}</span>
              {current.prompt_version && <span>답 프롬프트 {current.prompt_version}</span>}
              {current.route_version && <span>라우팅 {current.route_version}</span>}
              {current.note && <span>{current.note}</span>}
            </p>
          </details>
        )}
      </section>

      {detail.resource.status === "loading" && <p role="status" className="text-sm text-ink-muted">결과를 불러오는 중…</p>}
      {detail.resource.status === "error" && <StateMessage tone="error" title="결과를 불러오지 못했습니다" onRetry={detail.retry}>{detail.resource.message}</StateMessage>}
      {detail.resource.status === "ready" && (
        <>
          <section aria-labelledby="summary-heading" className="space-y-3">
            <h2 id="summary-heading" className="text-lg font-bold tracking-[-0.02em]">방식별 점수</h2>
            <SummaryCards detail={detail.resource.data} />
            <p className="text-xs leading-5 text-ink-subtle">점수는 문항마다 정답 1, 부분 정답 0.5, 오답 0을 더한 값이며, 치명 오류가 있으면 그 문항은 0점입니다. 같은 답도 채점 회차에 따라 1.5점까지 흔들립니다.</p>
          </section>
          <section aria-labelledby="cases-heading" className="space-y-3">
            <h2 id="cases-heading" className="text-lg font-bold tracking-[-0.02em]">질문별 결과 <span className="tabular text-sm font-semibold text-ink-subtle">{new Set(detail.resource.data.cases.map((c) => c.question_id)).size}</span></h2>
            <Cases detail={detail.resource.data} />
          </section>
        </>
      )}
    </div>
  );
}
