"use client";

import { ArrowDownRight, ArrowUpRight, Equal, Info } from "lucide-react";
import { Tabs } from "radix-ui";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource, isSampleData } from "@/data-access";
import { summarize, summarizeByType, type RetrieverSummary } from "@/domain/evaluation-summary";
import { FAILURE_STAGE_LABEL, QUESTION_TYPE_LABEL, QUESTION_TYPE_ORDER, RETRIEVER_LABEL, formatCost, formatDate, formatLatency } from "@/domain/labels";
import type { FailureStage, RetrieverKind } from "@/domain/types";
import { RetrieverBadge } from "@/features/ask/retriever-badge";

import { CaseList } from "./case-list";

const RETRIEVERS: RetrieverKind[] = ["baseline", "graphrag"];
const SERIES_COLOR: Record<RetrieverKind, string> = { baseline: "#0891b2", graphrag: "#7c3aed" };

function percent(numerator: number, denominator: number) {
  return denominator === 0 ? 0 : Math.round((numerator / denominator) * 100);
}

function MetricCard({
  title,
  definition,
  values,
}: {
  title: string;
  definition: string;
  values: Record<RetrieverKind, { main: string; sub: string; ratio: number }>;
}) {
  const delta = values.graphrag.ratio - values.baseline.ratio;
  return (
    <div className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <Badge tone={delta > 0 ? "success" : delta < 0 ? "danger" : "neutral"}>
          GraphRAG {delta > 0 ? "+" : ""}{delta}%p
        </Badge>
      </div>
      <p className="mt-1 text-xs leading-5 text-ink-subtle">{definition}</p>
      <dl className="mt-4 space-y-3">
        {RETRIEVERS.map((retriever) => (
          <div key={retriever}>
            <div className="flex items-baseline justify-between gap-3">
              <dt><RetrieverBadge retriever={retriever} size="sm" /></dt>
              <dd className="flex items-baseline gap-2">
                <span className="tabular text-2xl font-bold tracking-[-0.03em]">{values[retriever].main}</span>
                <span className="tabular text-xs text-ink-subtle">{values[retriever].sub}</span>
              </dd>
            </div>
            <div className="mt-1.5 h-1.5 rounded-full bg-sunken" aria-hidden>
              <div className="h-full rounded-full" style={{ width: `${values[retriever].ratio}%`, background: SERIES_COLOR[retriever] }} />
            </div>
          </div>
        ))}
      </dl>
    </div>
  );
}

function ChangeCard({ improved, regressed, total }: { improved: number; regressed: number; total: number }) {
  const same = total - improved - regressed;
  const items = [
    { label: "개선", value: improved, color: "bg-emerald-500", icon: ArrowUpRight, tone: "text-supported", hint: "기준선 실패 → GraphRAG 성공" },
    { label: "퇴보", value: regressed, color: "bg-rose-500", icon: ArrowDownRight, tone: "text-danger", hint: "기준선 성공 → GraphRAG 실패" },
    { label: "변화 없음", value: same, color: "bg-zinc-300", icon: Equal, tone: "text-ink-muted", hint: "둘 다 성공 또는 둘 다 실패" },
  ];
  return (
    <div className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <h3 className="text-sm font-semibold">질문별 변화</h3>
      <p className="mt-1 text-xs leading-5 text-ink-subtle">같은 질문에서 기준선 대비 GraphRAG의 성공 여부가 바뀐 질문 수입니다.</p>
      <div className="mt-4 flex h-2.5 gap-[2px] overflow-hidden rounded-full" aria-hidden>
        {items.map((item) => item.value > 0 && <span key={item.label} className={item.color} style={{ width: `${(item.value / total) * 100}%` }} />)}
      </div>
      <dl className="mt-3 space-y-2">
        {items.map(({ label, value, icon: Icon, tone, hint }) => (
          <div key={label} className="flex items-center justify-between gap-3 text-sm">
            <dt className="flex min-w-0 flex-wrap items-center gap-x-1.5">
              <Icon className={cn("size-4", tone)} aria-hidden />
              <span className="font-semibold">{label}</span>
              <span className="text-xs text-ink-subtle">{hint}</span>
            </dt>
            <dd className="tabular font-bold">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function ChartCard({ title, description, children, table }: { title: string; description: string; children: React.ReactNode; table: React.ReactNode }) {
  return (
    <section aria-label={title} className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          <p className="mt-0.5 text-xs leading-5 text-ink-subtle">{description}</p>
        </div>
        <ul className="flex gap-3 text-xs text-ink-muted" aria-label="범례">
          {RETRIEVERS.map((retriever) => (
            <li key={retriever} className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-sm" style={{ background: SERIES_COLOR[retriever] }} aria-hidden />
              {RETRIEVER_LABEL[retriever]}
            </li>
          ))}
        </ul>
      </div>
      <div className="mt-3" aria-hidden>{children}</div>
      <details className="mt-2 text-sm">
        <summary className="w-fit cursor-pointer text-xs font-semibold text-ink-muted hover:text-ink">표로 보기</summary>
        <div className="mt-2 overflow-x-auto">{table}</div>
      </details>
    </section>
  );
}

type ChartRow = { label: string; baseline: number; graphrag: number; baselineText: string; graphragText: string };

function ChartTooltip({ active, payload }: { active?: boolean; payload?: readonly { payload: ChartRow }[] }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-lg bg-surface px-3 py-2 text-xs shadow-[var(--shadow-float)] ring-1 ring-line">
      <p className="font-semibold">{row.label}</p>
      {RETRIEVERS.map((retriever) => (
        <p key={retriever} className="mt-1 flex items-center gap-1.5">
          <span className="size-2 rounded-sm" style={{ background: SERIES_COLOR[retriever] }} aria-hidden />
          {RETRIEVER_LABEL[retriever]} <span className="tabular font-semibold">{retriever === "baseline" ? row.baselineText : row.graphragText}</span>
        </p>
      ))}
    </div>
  );
}

function DataTableFallback({ rows, header }: { rows: ChartRow[]; header: string }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs text-ink-muted">
        <tr><th className="py-1.5 font-semibold">{header}</th><th className="py-1.5 text-right font-semibold">기준선</th><th className="py-1.5 text-right font-semibold">GraphRAG</th></tr>
      </thead>
      <tbody className="divide-y divide-line">
        {rows.map((row) => <tr key={row.label}><td className="py-1.5">{row.label}</td><td className="py-1.5 text-right tabular">{row.baselineText}</td><td className="py-1.5 text-right tabular">{row.graphragText}</td></tr>)}
      </tbody>
    </table>
  );
}

function HorizontalBars({ rows, percentScale, labelWidth }: { rows: ChartRow[]; percentScale: boolean; labelWidth: number }) {
  return (
    <ResponsiveContainer width="100%" height={rows.length * 46 + 36}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 44, bottom: 0, left: 4 }} barGap={2} barCategoryGap="26%">
        <CartesianGrid horizontal={false} stroke="#e6e6ea" />
        <XAxis
          type="number"
          domain={percentScale ? [0, 100] : [0, "auto"]}
          ticks={percentScale ? [0, 25, 50, 75, 100] : undefined}
          allowDecimals={false}
          tickFormatter={(value: number) => (percentScale ? `${value}%` : String(value))}
          tick={{ fontSize: 11, fill: "#6b6b76" }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis type="category" dataKey="label" width={labelWidth} tick={{ fontSize: 12, fill: "#3f3f46" }} axisLine={false} tickLine={false} />
        <Tooltip content={(props) => <ChartTooltip active={props.active} payload={props.payload as unknown as readonly { payload: ChartRow }[]} />} cursor={{ fill: "#f1f1f3" }} />
        {RETRIEVERS.map((retriever) => (
          <Bar key={retriever} dataKey={retriever} fill={SERIES_COLOR[retriever]} radius={[0, 4, 4, 0]} maxBarSize={14} minPointSize={2} isAnimationActive={false}>
            <LabelList dataKey={retriever === "baseline" ? "baselineText" : "graphragText"} position="right" style={{ fontSize: 11, fill: "#52525b" }} />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

function ratioValues(summary: Record<RetrieverKind, RetrieverSummary>, kind: "answerable" | "unanswerable") {
  const make = (item: RetrieverSummary) => {
    const numerator = kind === "answerable" ? item.groundedCorrect : item.abstainedOk;
    const denominator = kind === "answerable" ? item.answerable : item.unanswerable;
    const ratio = percent(numerator, denominator);
    return { main: `${ratio}%`, sub: `${numerator} / ${denominator}문항`, ratio };
  };
  return { baseline: make(summary.baseline), graphrag: make(summary.graphrag) };
}

export function EvaluationView() {
  const { resource, retry } = useResource("evaluation", async (options) => {
    const [run, snapshots] = await Promise.all([dataSource.getEvaluationRun(options), dataSource.listSnapshots(options)]);
    return { run, snapshot: snapshots.find((item) => item.id === run.snapshotId) ?? null };
  });

  if (resource.status === "loading") {
    return (
      <div aria-busy="true" className="space-y-4">
        <p role="status" className="sr-only">평가 결과를 불러오는 중입니다…</p>
        <div className="grid gap-4 lg:grid-cols-3" aria-hidden>{[0, 1, 2].map((index) => <div key={index} className="skeleton h-52" />)}</div>
        <div className="skeleton h-72" aria-hidden />
      </div>
    );
  }
  if (resource.status === "error") return <StateMessage tone="error" title="평가 결과를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;

  const { run, snapshot } = resource.data;
  if (run.cases.length === 0) {
    return <StateMessage tone="empty" title="아직 평가 결과가 없습니다">평가 세트를 실행하면 질문 유형별 결과와 개선·퇴보 사례가 여기에 표시됩니다.</StateMessage>;
  }

  const total = summarize(run.cases);
  const typeRows: ChartRow[] = summarizeByType(run.cases, QUESTION_TYPE_ORDER).map((item) => {
    const success = (retriever: RetrieverKind) => item.byRetriever[retriever].groundedCorrect + item.byRetriever[retriever].abstainedOk;
    return {
      label: QUESTION_TYPE_LABEL[item.type],
      baseline: percent(success("baseline"), item.total),
      graphrag: percent(success("graphrag"), item.total),
      baselineText: `${success("baseline")}/${item.total}`,
      graphragText: `${success("graphrag")}/${item.total}`,
    };
  });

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
  const stageRows: ChartRow[] = (Object.keys(FAILURE_STAGE_LABEL) as FailureStage[])
    .filter((stage) => stageCounts.has(stage))
    .map((stage) => {
      const counts = stageCounts.get(stage)!;
      return { label: FAILURE_STAGE_LABEL[stage], baseline: counts.baseline, graphrag: counts.graphrag, baselineText: `${counts.baseline}건`, graphragText: `${counts.graphrag}건` };
    });

  const latency = { baseline: total.byRetriever.baseline.medianLatencyMs, graphrag: total.byRetriever.graphrag.medianLatencyMs };
  const cost = { baseline: total.byRetriever.baseline.meanCostUsd, graphrag: total.byRetriever.graphrag.meanCostUsd };

  return (
    <div className="space-y-8">
      <section aria-label="실행 조건" className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-2xl bg-surface px-5 py-3.5 text-sm shadow-[var(--shadow-card)] ring-1 ring-line">
        <span className="font-semibold">{run.label}</span>
        {isSampleData && <Badge tone="warning">예시 수치 · 측정 결과 아님</Badge>}
        <span className="text-ink-muted">평가 질문 <strong className="text-ink">{run.cases.length}개</strong></span>
        <span className="text-ink-muted">자료 기준일 <strong className="tabular text-ink">{snapshot ? formatDate(snapshot.asOf) : run.snapshotId}</strong></span>
        <details className="ml-auto"><summary className="font-semibold text-action">비교 조건</summary><p className="mt-2"><span className="text-ink-muted">답변 모델·근거 분량 <strong className="text-ink">두 방식 동일</strong> (질문당 최대 {run.evidenceTokenBudget.toLocaleString("ko-KR")} 토큰)</span></p></details>
      </section>

      <section aria-labelledby="headline-heading">
        <h2 id="headline-heading" className="text-lg font-bold tracking-[-0.02em]">결과 요약</h2>
        <div className="mt-3 grid gap-4 lg:grid-cols-3">
          <MetricCard title="정답률" definition="답할 수 있는 질문 중 필수 근거를 인용해 맞게 답한 비율" values={ratioValues(total.byRetriever, "answerable")} />
          <MetricCard title="보류 정확도" definition="보고서로 답할 수 없는 질문에 ‘확인할 수 없다’고 답한 비율" values={ratioValues(total.byRetriever, "unanswerable")} />
          <ChangeCard improved={total.improved} regressed={total.regressed} total={total.total} />
        </div>
        <p className="mt-3 flex items-start gap-2 text-sm text-ink-muted">
          <Info className="mt-0.5 size-4 shrink-0 text-ink-subtle" aria-hidden />
          <span>
            GraphRAG의 응답 시간 중앙값은 <strong className="tabular text-ink">{formatLatency(latency.graphrag)}</strong>로 기준선(<span className="tabular">{formatLatency(latency.baseline)}</span>)보다 길고,
            질문당 비용은 <strong className="tabular text-ink">{formatCost(cost.graphrag)}</strong>로 기준선(<span className="tabular">{formatCost(cost.baseline)}</span>)의 <strong className="tabular text-ink">{(cost.graphrag / cost.baseline).toFixed(1)}배</strong>입니다.
          </span>
        </p>
      </section>

      <Tabs.Root defaultValue="charts">
        <Tabs.List aria-label="평가 상세 보기" className="analysis-tabs">
          <Tabs.Trigger value="charts">유형별 분석</Tabs.Trigger>
          <Tabs.Trigger value="cases">질문별 결과 · {run.cases.length}</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="charts"><div className="grid items-start gap-6 xl:grid-cols-2">
        <ChartCard
          title="질문 유형별 성공률"
          description="답할 수 있는 유형은 근거를 갖춘 정답, ‘자료 부족’ 유형은 적절한 보류를 성공으로 셉니다."
          table={<DataTableFallback rows={typeRows} header="유형" />}
        >
          <HorizontalBars rows={typeRows} percentScale labelWidth={76} />
        </ChartCard>
        <ChartCard
          title="실패 원인"
          description="성공하지 못한 답을 원인 단계별로 셉니다. 어느 단계를 먼저 고칠지 정하는 데 씁니다."
          table={<DataTableFallback rows={stageRows} header="원인" />}
        >
          <HorizontalBars rows={stageRows} percentScale={false} labelWidth={112} />
        </ChartCard>
      </div>

      </Tabs.Content><Tabs.Content value="cases"><CaseList cases={run.cases} snapshotId={run.snapshotId} /></Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
