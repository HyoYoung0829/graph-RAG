"use client";

import { Check, Contrast, Minus, Trophy, TriangleAlert, X, type LucideIcon } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Fragment, useMemo, useState } from "react";

import { api, unwrap, type EvaluationCase, type EvaluationRun, type EvaluationRunDetail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { FilterSelect } from "@/components/ui/filter-select";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { ANSWERABILITY_NAME, answerabilityName, branchName, formatDate } from "@/domain/labels";

import { DecisionsSection } from "./decisions-view";
import {
  VERDICTS,
  buildMatrix,
  filterRows,
  groupKind,
  groupScores,
  leadOverNoise,
  methodStats,
  noisePoints,
  percent,
  methodName,
  scenarioName,
  verdictOf,
  type MatrixRow,
  type MethodStat,
  type Verdict,
} from "./evaluation-model";

function runLabel(run: EvaluationRun) {
  const name = run.title ?? run.methods.join(" / ");
  return `${name} · ${run.date ?? "날짜 없음"}${run.judged ? "" : " · 채점 없음"}`;
}

/** 방식 이름(읽는 말)과 결과 파일의 이름(작은 글씨). */
function MethodLabel({ method, className }: { method: string; className?: string }) {
  const name = methodName(method);
  return (
    <span className={cn("inline-flex flex-col leading-tight", className)}>
      <span className="font-semibold">{name}</span>
      {name !== method && <span className="font-mono text-[0.6875rem] font-normal text-ink-subtle">{method}</span>}
    </span>
  );
}

type Design = NonNullable<EvaluationRun["design"]>;

/** 처음 보는 사람용 평가 설계: 결론 → 무엇을 알고 싶었나 → 무엇을 비교했나 → 어떤 질문으로 → 어떻게 채점했나. */
function DesignCard({ title, design }: { title: string | null | undefined; design: Design }) {
  return (
    <section aria-labelledby="design-heading" className="space-y-3 rounded-2xl bg-surface p-4 shadow-[var(--shadow-card)] ring-1 ring-line sm:p-5">
      <div className="space-y-2">
        {title && (
          <h2 id="design-heading" className="text-lg font-bold tracking-[-0.02em]">
            {title}
          </h2>
        )}
        <p className="rounded-xl bg-action-soft/60 px-4 py-3 text-[0.9375rem] font-semibold leading-7 text-ink ring-1 ring-action/25">
          {design.conclusion}
        </p>
      </div>
      <dl className="grid gap-2 text-sm leading-6 md:grid-cols-2">
        <div className="rounded-xl bg-paper/70 px-4 py-3 ring-1 ring-line">
          <dt className="text-sm font-bold text-ink">무엇을 알고 싶었나</dt>
          <dd className="mt-1 text-ink-muted">{design.goal}</dd>
        </div>
        <div className="rounded-xl bg-paper/70 px-4 py-3 ring-1 ring-line">
          <dt className="text-sm font-bold text-ink">무엇을 비교했나</dt>
          <dd className="mt-1">
            <ul className="space-y-1.5">
              {design.compare.map((c) => (
                <li key={c.name} className="text-ink-muted">
                  <strong className="text-ink">{c.name}</strong> — {c.description}
                </li>
              ))}
            </ul>
          </dd>
        </div>
        <div className="rounded-xl bg-paper/70 px-4 py-3 ring-1 ring-line">
          <dt className="text-sm font-bold text-ink">어떤 질문으로</dt>
          <dd className="mt-1 text-ink-muted">{design.questions}</dd>
        </div>
        <div className="rounded-xl bg-paper/70 px-4 py-3 ring-1 ring-line">
          <dt className="text-sm font-bold text-ink">어떻게 채점했나</dt>
          <dd className="mt-1 text-ink-muted">{design.scoring}</dd>
        </div>
      </dl>
      {design.types.length > 0 && (
        <div>
          <h3 className="text-sm font-bold text-ink">질문 유형 <span className="text-action">· 일반 RAG가 약하다고 알려진 네 가지</span></h3>
          <ul className="mt-2 grid gap-2 sm:grid-cols-2">
            {design.types.map((t) => (
              <li key={t.name} className="rounded-xl bg-paper/70 px-4 py-3 ring-1 ring-line">
                <p className="text-sm font-bold">{t.name}</p>
                <p className="mt-0.5 text-xs leading-5 text-ink-muted">{t.description}</p>
                <p className="mt-2 text-xs leading-5 text-ink">
                  <span className="font-semibold text-ink-subtle">예: </span>“{t.example}”
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function formatScore(score: number) {
  return Number.isInteger(score) ? `${score}` : score.toFixed(1);
}

/** 판정마다 색·기호·이름을 함께 쓴다. 색만으로 구분하지 않는다. */
const VERDICT_STYLE: Record<Verdict, { name: string; short: string; icon: LucideIcon; cell: string; ink: string }> = {
  correct: { name: "정답", short: "정답", icon: Check, cell: "bg-supported-soft text-supported ring-supported/25", ink: "text-supported" },
  partial: { name: "부분 정답", short: "부분", icon: Contrast, cell: "bg-unresolved-soft text-unresolved ring-unresolved/30", ink: "text-unresolved" },
  wrong: { name: "오답", short: "오답", icon: X, cell: "bg-danger-soft text-danger ring-danger/20", ink: "text-danger" },
  fatal: { name: "치명 오류", short: "치명", icon: TriangleAlert, cell: "bg-danger text-white ring-danger", ink: "text-danger" },
  none: { name: "채점 없음", short: "없음", icon: Minus, cell: "bg-paper text-ink-subtle ring-line", ink: "text-ink-subtle" },
};

function VerdictMark({ verdict, className }: { verdict: Verdict; className?: string }) {
  const Icon = VERDICT_STYLE[verdict].icon;
  return <Icon className={cn("size-3.5 shrink-0", className)} strokeWidth={2.5} aria-hidden />;
}

/* ───────── 방식별 카드 ───────── */

function MethodCard({ stat }: { stat: MethodStat }) {
  return (
    <div
      className={cn(
        "relative flex flex-col rounded-2xl px-5 py-4 shadow-[var(--shadow-card)] ring-1",
        stat.best ? "bg-action-soft/60 ring-action/35" : "bg-surface ring-line",
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <MethodLabel method={stat.method} className="text-sm text-ink" />
        {stat.best && (
          <Badge tone="accent" className="font-semibold">
            <Trophy className="size-3" aria-hidden />
            가장 높음
          </Badge>
        )}
      </div>
      <p className="mt-2 flex items-baseline gap-2">
        <span className={cn("text-[2.25rem] font-bold leading-none tracking-[-0.03em] tabular", stat.best && "text-action")}>
          {stat.percent ?? "–"}
          <span className="text-xl">점</span>
        </span>
        <span className="text-xs tabular text-ink-subtle">
          {stat.judged}문항 중 {formatScore(stat.score)}
        </span>
      </p>
      <div
        role="meter"
        aria-label={`${methodName(stat.method)} 점수`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={stat.percent ?? 0}
        className="mt-3 h-2 overflow-hidden rounded-full bg-sunken ring-1 ring-inset ring-line/60"
      >
        <div
          className={cn("h-full rounded-full transition-[width] duration-500", stat.best ? "bg-action" : "bg-ink-muted/55")}
          style={{ width: `${stat.percent ?? 0}%` }}
        />
      </div>
      <dl className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-muted">
        {VERDICTS.map((v) => (
          <div key={v} className={cn("flex items-center gap-1", v === "fatal" && stat.counts.fatal > 0 && "font-semibold text-danger")}>
            <dt className="flex items-center gap-1">
              <VerdictMark verdict={v} className={VERDICT_STYLE[v].ink} />
              {VERDICT_STYLE[v].short}
            </dt>
            <dd className="tabular">{stat.counts[v]}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/* ───────── 방식 비교 막대 ───────── */

const TICKS = [0, 25, 50, 75, 100];

/** 묶음(업무 상황·유형) × 방식 점수. 유형별 평가는 개선용·봉인용을 나눠 볼 수 있고, 처음에는 봉인용을 보인다. */
function GroupTable({ rows, methods }: { rows: MatrixRow<EvaluationCase>[]; methods: string[] }) {
  const groups = groupScores(rows, methods);
  if (groups.length < 2) return null;
  const totals = Object.fromEntries(
    methods.map((m) => [m, groups.reduce((a, g) => ({ score: a.score + g.scores[m].score, judged: a.judged + g.scores[m].judged }), { score: 0, judged: 0 })]),
  );
  return (
    <div className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <div>
          <h3 className="text-sm font-bold">{groupKind(groups.map((g) => g.group))}별 점수 (100점 만점)</h3>
          <p className="mt-0.5 text-xs text-ink-subtle">옆의 작은 글씨는 얻은 점수와 문항 수입니다.</p>
        </div>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[28rem] border-collapse text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-ink-subtle">
              <th scope="col" className="py-2 pr-3 font-medium">{groupKind(groups.map((g) => g.group))}</th>
              {methods.map((m) => (
                <th key={m} scope="col" className="px-3 py-2 text-right font-medium">
                  <MethodLabel method={m} className="items-end" />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...groups.map((g) => ({ key: g.group, label: scenarioName(g.group), scores: g.scores })), { key: "_total", label: "합계", scores: totals }].map((g) => {
              const top = Math.max(...methods.map((m) => percent(g.scores[m].score, g.scores[m].judged) ?? -1));
              return (
                <tr key={g.key} className={cn("border-b border-line last:border-0", g.key === "_total" && "font-semibold")}>
                  <th scope="row" className="py-2 pr-3 text-left font-medium">{g.label}</th>
                  {methods.map((m) => {
                    const c = g.scores[m];
                    const p = percent(c.score, c.judged);
                    return (
                      <td key={m} className={cn("px-3 py-2 text-right tabular", methods.length > 1 && p !== null && p === top ? "text-action" : "text-ink-muted")}>
                        {p === null ? "–" : `${p}점`}
                        <span className="ml-1.5 text-xs font-normal text-ink-subtle">
                          {formatScore(c.score)}/{c.judged}문항
                        </span>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function CompareBars({ stats }: { stats: MethodStat[] }) {
  const lead = leadOverNoise(stats);
  const sorted = [...stats].sort((a, b) => b.score - a.score);
  const judged = Math.max(...stats.map((s) => s.judged));
  const noise = noisePoints(judged) ?? 0;
  return (
    <div className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="text-sm font-bold">같은 축에서 비교</h3>
        <p className="flex items-center gap-1.5 text-xs text-ink-subtle">
          <span className="inline-block h-3 w-5 rounded-sm bg-[repeating-linear-gradient(135deg,rgb(97_108_128/0.28)_0_3px,rgb(97_108_128/0.12)_3px_6px)] ring-1 ring-ink-subtle/30" aria-hidden />
          다시 채점하면 흔들리는 폭 ±{noise}점
        </p>
      </div>
      <div className="mt-3 grid grid-cols-[minmax(5.5rem,auto)_1fr_3rem] items-center gap-x-3 gap-y-2.5">
        {sorted.map((s) => {
          const p = s.percent ?? 0;
          const lo = Math.max(0, p - noise);
          const hi = Math.min(100, p + noise);
          return (
            <Fragment key={s.method}>
              <span className={cn("truncate text-xs font-semibold", s.best ? "text-action" : "text-ink-muted")}>{methodName(s.method)}</span>
              <div className="relative h-6" aria-hidden>
                {TICKS.map((t) => (
                  <span key={t} className="absolute inset-y-0 w-px bg-line" style={{ left: `${t}%` }} />
                ))}
                <div className={cn("absolute inset-y-1 left-0 rounded-r-md", s.best ? "bg-action" : "bg-ink-muted/45")} style={{ width: `${p}%` }} />
                <div
                  className="absolute inset-y-0 rounded-sm bg-[repeating-linear-gradient(135deg,rgb(97_108_128/0.28)_0_3px,rgb(97_108_128/0.12)_3px_6px)] ring-1 ring-ink-subtle/30"
                  style={{ left: `${lo}%`, width: `${hi - lo}%` }}
                />
              </div>
              <span className={cn("text-right text-sm font-semibold tabular", s.best && "text-action")}>{s.percent}점</span>
            </Fragment>
          );
        })}
        <span />
        <div className="relative h-4 text-[0.6875rem] tabular text-ink-subtle" aria-hidden>
          {TICKS.map((t) => (
            <span key={t} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${t}%` }}>
              {t}
            </span>
          ))}
        </div>
        <span />
      </div>
      {lead && (
        <p className="mt-3 border-t border-line pt-3 text-xs leading-5 text-ink-muted">
          <span className="font-semibold text-ink">{methodName(sorted[0].method)}</span>가{" "}
          <span className="font-semibold text-ink">{methodName(sorted[1].method)}</span>보다{" "}
          <span className="font-semibold tabular text-ink">{(sorted[0].percent ?? 0) - (sorted[1].percent ?? 0)}점</span> 높습니다.{" "}
          {lead.beyondNoise ? (
            <>같은 답을 다시 채점해도 흔들리는 폭(회색 구간, ±{noise}점)보다 큰 차이입니다.</>
          ) : (
            <>같은 답을 다시 채점하면 흔들리는 폭(회색 구간, ±{noise}점) 안쪽이라 우열을 가리지 않습니다.</>
          )}
        </p>
      )}
    </div>
  );
}

/* ───────── 질문 × 방식 표 ───────── */

function CaseDetail({ row, item }: { row: MatrixRow<EvaluationCase>; item: EvaluationCase }) {
  const j = item.judgement;
  const verdict = verdictOf(item);
  return (
    <div className="space-y-2.5 px-4 py-4 sm:px-5">
      <p className="text-sm font-medium leading-6">{row.question}</p>
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="font-mono font-semibold text-ink">{item.method}</span>
        <span className={cn("inline-flex items-center gap-1 rounded px-2 py-0.5 font-semibold ring-1", VERDICT_STYLE[verdict].cell)}>
          <VerdictMark verdict={verdict} />
          {VERDICT_STYLE[verdict].name}
          {j && <span className="tabular">· {j.score}점</span>}
        </span>
        <span className="tabular text-ink-subtle">기준일 {formatDate(item.as_of)}</span>
        <Badge tone="outline">{answerabilityName(item.answerability)}</Badge>
        {item.expected_dialogue && <Badge tone="info">대화: {item.expected_dialogue}</Badge>}
        {item.branches.map((branch) => (
          <Badge key={branch} tone="neutral">
            {branchName(branch)}
          </Badge>
        ))}
        {item.first_action === "clarify" && <Badge tone="info">되물음</Badge>}
      </div>
      {j && j.fatal.length > 0 && (
        <ul className="space-y-0.5 rounded-lg bg-danger-soft px-3 py-2 text-xs leading-5 text-danger ring-1 ring-danger/20">
          {j.fatal.map((fatal) => (
            <li key={fatal} className="flex gap-1.5">
              <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              {fatal}
            </li>
          ))}
        </ul>
      )}
      <div>
        <p className="text-xs font-semibold text-ink-subtle">판정 메모</p>
        <p className="mt-0.5 text-[0.8125rem] leading-6 text-ink-muted">{j ? j.note || "메모 없음" : "채점하지 않은 결과입니다."}</p>
      </div>
      <div>
        <p className="text-xs font-semibold text-ink-subtle">답</p>
        <p className="mt-1 max-h-80 overflow-y-auto whitespace-pre-wrap rounded-lg bg-paper px-3 py-2 text-[0.8125rem] leading-6 ring-1 ring-line">
          {item.final_text || "(답 없음)"}
        </p>
      </div>
    </div>
  );
}

type Selected = { questionId: string; method: string } | null;

function Matrix({ detail, methods }: { detail: EvaluationRunDetail; methods: string[] }) {
  const rows = useMemo(() => buildMatrix(detail.cases), [detail.cases]);
  const [scenario, setScenario] = useState<string>("all");
  const [answerability, setAnswerability] = useState<string | null>(null);
  const [splitOnly, setSplitOnly] = useState(false);
  const [selected, setSelected] = useState<Selected>(null);
  const [openQuestions, setOpenQuestions] = useState<Set<string>>(() => new Set());

  const scenarios = useMemo(() => [...new Set(rows.map((r) => r.scenario))], [rows]);
  const grades = useMemo(() => [...new Set(rows.map((r) => r.answerability))].sort(), [rows]);
  const splitCount = rows.filter((r) => r.split).length;
  const canSplit = methods.length > 1 && detail.summary.length > 0;
  const visible = filterRows(rows, {
    scenario: scenario === "all" ? null : scenario,
    answerability,
    splitOnly: canSplit && splitOnly,
  });

  const toggleQuestion = (id: string) =>
    setOpenQuestions((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-2xl bg-surface px-5 py-3.5 shadow-[var(--shadow-card)] ring-1 ring-line">
        <SegmentedControl
          legend={groupKind(scenarios)}
          size="sm"
          value={scenario}
          onChange={setScenario}
          options={[{ value: "all", label: "전체" }, ...scenarios.map((s) => ({ value: s, label: scenarioName(s) }))]}
        />
        <div className="min-w-0">
          <p className="mb-1.5 text-xs font-medium text-ink-subtle">답할 수 있는 정도</p>
          <FilterSelect
            label="분류"
            value={answerability ?? undefined}
            options={grades.map((g) => ({ value: g, label: ANSWERABILITY_NAME[g] ? `${g} · ${ANSWERABILITY_NAME[g]}` : g }))}
            onChange={setAnswerability}
          />
        </div>
        <label
          className={cn(
            "flex h-9 items-center gap-2 rounded-lg px-3 text-sm ring-1 transition-colors",
            !canSplit ? "cursor-not-allowed text-ink-subtle ring-line" : splitOnly ? "cursor-pointer bg-action-soft font-semibold text-action ring-action/35" : "cursor-pointer ring-line hover:ring-line-strong",
          )}
        >
          <input type="checkbox" className="size-4 accent-[var(--color-action)]" checked={canSplit && splitOnly} disabled={!canSplit} onChange={(e) => setSplitOnly(e.target.checked)} />
          방식끼리 결과가 갈린 질문만
          {canSplit && <span className="tabular text-xs font-semibold text-ink-subtle">{splitCount}</span>}
        </label>
        <p className="ml-auto text-xs tabular text-ink-subtle" aria-live="polite">
          {rows.length}개 중 <span className="font-semibold text-ink">{visible.length}</span>개
        </p>
      </div>

      <ul className="flex flex-wrap gap-x-4 gap-y-1 px-1 text-xs text-ink-muted" aria-label="판정 기호">
        {[...VERDICTS, "none" as const].map((v) => (
          <li key={v} className="flex items-center gap-1.5">
            <span className={cn("inline-flex size-5 items-center justify-center rounded ring-1", VERDICT_STYLE[v].cell)}>
              <VerdictMark verdict={v} />
            </span>
            {VERDICT_STYLE[v].name}
          </li>
        ))}
        <li className="text-ink-subtle">칸을 누르면 답과 판정 메모가 열립니다.</li>
      </ul>

      <div className="overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] border-collapse text-sm">
            <thead>
              <tr className="border-b border-line bg-paper/70 text-left text-xs text-ink-subtle">
                <th scope="col" className="px-4 py-2.5 font-semibold">질문</th>
                {methods.map((m) => (
                  <th key={m} scope="col" className="w-[7.5rem] px-1.5 py-2.5 text-center font-semibold text-ink-muted">
                    <MethodLabel method={m} className="items-center" />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.length === 0 && (
                <tr>
                  <td colSpan={methods.length + 1} className="px-4 py-10 text-center text-sm text-ink-muted">
                    조건에 맞는 질문이 없습니다.
                  </td>
                </tr>
              )}
              {visible.map((row) => {
                const open = openQuestions.has(row.questionId);
                const sel = selected?.questionId === row.questionId ? row.cells[selected.method] : undefined;
                return (
                  <Fragment key={row.questionId}>
                    <tr className={cn("border-b border-line align-middle", sel && "bg-action-soft/30")}>
                      <th scope="row" className="max-w-0 px-4 py-2 text-left font-normal">
                        <div className="flex items-center gap-1.5 text-xs">
                          <span className="font-mono font-semibold text-ink-muted">{row.questionId}</span>
                          <span className="text-ink-subtle">{row.answerability}</span>
                          {canSplit && row.split && <Badge tone="accent" className="px-1.5 py-0 text-[0.6875rem]">갈림</Badge>}
                        </div>
                        <button
                          type="button"
                          title={open ? undefined : row.question}
                          aria-expanded={open}
                          onClick={() => toggleQuestion(row.questionId)}
                          className={cn("mt-0.5 block w-full text-left text-[0.8125rem] leading-5 hover:text-action", open ? "whitespace-normal" : "truncate")}
                        >
                          {row.question}
                        </button>
                      </th>
                      {methods.map((m) => {
                        const item = row.cells[m];
                        const verdict = item ? verdictOf(item) : "none";
                        const isSel = selected?.questionId === row.questionId && selected.method === m;
                        return (
                          <td key={m} className="px-1.5 py-1.5">
                            {item ? (
                              <button
                                type="button"
                                aria-expanded={isSel}
                                aria-label={`${row.questionId} ${m}: ${VERDICT_STYLE[verdict].name}. 답 보기`}
                                onClick={() => setSelected(isSel ? null : { questionId: row.questionId, method: m })}
                                className={cn(
                                  "flex h-9 w-full items-center justify-center gap-1 rounded-lg text-xs font-semibold ring-1 transition-[box-shadow,transform] hover:-translate-y-px hover:shadow-sm",
                                  VERDICT_STYLE[verdict].cell,
                                  isSel && "ring-2 ring-action ring-offset-1",
                                )}
                              >
                                <VerdictMark verdict={verdict} />
                                {VERDICT_STYLE[verdict].short}
                              </button>
                            ) : (
                              <span className="flex h-9 items-center justify-center text-xs text-ink-subtle">—</span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                    {sel && (
                      <tr className="border-b border-line bg-paper/50">
                        <td colSpan={methods.length + 1} className="p-0">
                          <CaseDetail row={row} item={sel} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

/* ───────── 화면 ───────── */

function Headline({ stats, splitCount, total }: { stats: MethodStat[]; splitCount: number; total: number }) {
  const best = stats.filter((s) => s.best);
  const top = best[0] ?? stats[0];
  const lead = leadOverNoise(stats);
  if (!top) return null;
  return (
    <p className="text-[0.9375rem] leading-7 text-ink-muted">
      {stats.length > 1 ? (
        <>
          가장 높은 방식은 <strong className="text-ink">{best.map((s) => methodName(s.method)).join(" · ")}</strong>{" "}
          <strong className="tabular text-action">{top.percent}점</strong>
          {lead && !lead.beyondNoise && <> (2위와의 차이는 판정 흔들림 안쪽)</>}
          {splitCount > 0 && (
            <>
              , 방식끼리 결과가 갈린 질문은 <strong className="tabular text-ink">{total}개 중 {splitCount}개</strong>
            </>
          )}
          입니다.
        </>
      ) : (
        <>
          <strong className="text-ink">{methodName(top.method)}</strong> 한 방식만 돌린 결과로 <strong className="tabular text-action">{top.percent}점</strong>입니다.
        </>
      )}
    </p>
  );
}

/** 카드가 한 줄에 외톨이로 남지 않게 방식 수에 맞춰 칸을 나눈다. */
const CARD_COLUMNS: Record<number, string> = { 1: "sm:grid-cols-2", 2: "sm:grid-cols-2", 3: "sm:grid-cols-3", 4: "sm:grid-cols-2 xl:grid-cols-4" };

function RunResult({ detail }: { detail: EvaluationRunDetail }) {
  const stats = useMemo(() => methodStats(detail.summary, detail.cases), [detail]);
  const rows = useMemo(() => buildMatrix(detail.cases), [detail.cases]);
  const methods = detail.summary.length > 0 ? detail.summary.map((s) => s.method) : detail.run.methods;
  const judged = detail.summary.length > 0;
  return (
    <>
      <section aria-labelledby="summary-heading" className="space-y-3">
        <div className="space-y-1">
          <h2 id="summary-heading" className="text-lg font-bold tracking-[-0.02em]">
            방식별 점수
          </h2>
          {judged && <Headline stats={stats} splitCount={methods.length > 1 ? rows.filter((r) => r.split).length : 0} total={rows.length} />}
        </div>
        {judged ? (
          <>
            <div className={cn("grid gap-3", CARD_COLUMNS[Math.min(stats.length, 4)])}>
              {stats.map((stat) => (
                <MethodCard key={stat.method} stat={stat} />
              ))}
            </div>
            {stats.length > 1 && <CompareBars stats={stats} />}
            <GroupTable rows={rows} methods={methods} />
            <p className="text-xs leading-5 text-ink-subtle">
              문항마다 정답 1, 부분 정답 0.5, 오답 0으로 더하고(치명 오류는 0) 100점 만점으로 바꿨습니다.
            </p>
          </>
        ) : (
          <StateMessage tone="empty" title={detail.run.judged ? "채점 결과를 방식에 맞추지 못했습니다" : "아직 채점하지 않은 결과입니다"}>
            {detail.run.judged
              ? "채점 파일은 있지만 판정 항목의 이름이 이 결과의 방식 이름과 달라 점수를 낼 수 없습니다. 답은 아래 표에서 볼 수 있습니다."
              : "답은 아래 표에서 볼 수 있습니다. 점수와 비교 막대는 채점된 결과를 고르면 보입니다."}
          </StateMessage>
        )}
      </section>
      <section aria-labelledby="cases-heading" className="space-y-3">
        <h2 id="cases-heading" className="text-lg font-bold tracking-[-0.02em]">
          질문 × 방식 <span className="tabular text-sm font-semibold text-ink-subtle">{rows.length}</span>
        </h2>
        <Matrix detail={detail} methods={methods} />
      </section>
    </>
  );
}

export function EvaluationView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const runs = useResource("eval-runs", (signal) => unwrap(api.GET("/api/evaluation/runs", { signal })));
  const list = runs.resource.status === "ready" ? runs.resource.data : [];
  // 목록은 최근 것부터 온다. 기본은 맨 위(가장 최근) 결과다.
  const runId = params.get("run") ?? list[0]?.run_id ?? null;
  const detail = useResource(runId ? `eval-run|${runId}` : null, (signal) =>
    unwrap(api.GET("/api/evaluation/runs/{run_id}", { params: { path: { run_id: runId! } }, signal })),
  );

  if (runs.resource.status === "loading") return <p role="status" className="text-sm text-ink-muted">평가 결과 목록을 불러오는 중…</p>;
  if (runs.resource.status === "error") return <StateMessage tone="error" title="평가 결과 목록을 불러오지 못했습니다" onRetry={runs.retry}>{runs.resource.message}</StateMessage>;
  if (list.length === 0) return <StateMessage tone="empty" title="평가 결과가 없습니다">evaluation/results에 결과 파일이 없습니다.</StateMessage>;

  const current = list.find((run) => run.run_id === runId);
  return (
    <div className="space-y-10">
      <DecisionsSection finalComparison={
      <section aria-labelledby="final-heading" className="space-y-6">
        <div>
          <h2 id="final-heading" className="text-lg font-bold tracking-[-0.02em]">
            마지막 비교와 최종 테스트
          </h2>
          {runId === "typeset_new2" ? (
            <>
              <p className="mt-1 text-sm leading-6 text-ink-muted">위의 선택을 모두 모은 그래프 RAG를, 처음 보는 질문으로 일반 RAG와 견줬습니다.</p>
              <p className="mt-1 text-xs leading-5 text-ink-subtle">아래 결과는 문서 검색을 가중 RRF로 바꾸기 전의 평가 기록입니다.</p>
            </>
          ) : (
            <p className="mt-1 text-sm leading-6 text-ink-muted">유형마다 25문항으로 그래프 RAG 자체의 정확도를 재고, 약한 유형을 고친 뒤 같은 질문으로 다시 쟀습니다. 일반 RAG와의 비교는 결과 고르기에서 볼 수 있습니다.</p>
          )}
        </div>
        {list.length > 1 && (
          <section aria-label="결과 고르기" className="rounded-2xl bg-surface px-5 py-3.5 text-sm shadow-[var(--shadow-card)] ring-1 ring-line">
            <FilterSelect
              label="평가 결과"
              allLabel="결과를 고르세요"
              value={runId ?? undefined}
              options={list.map((run) => ({ value: run.run_id, label: runLabel(run) }))}
              onChange={(value) => value && router.replace(`${pathname}?run=${encodeURIComponent(value)}`, { scroll: false })}
              className="min-w-0 max-w-full sm:min-w-[18rem]"
            />
          </section>
        )}

      {current?.design && <DesignCard title={current.title} design={current.design} />}

      {detail.resource.status === "loading" && <p role="status" className="text-sm text-ink-muted">결과를 불러오는 중…</p>}
      {detail.resource.status === "error" && <StateMessage tone="error" title="결과를 불러오지 못했습니다" onRetry={detail.retry}>{detail.resource.message}</StateMessage>}
      {detail.resource.status === "ready" && <RunResult key={runId} detail={detail.resource.data} />}
      </section>
      } />
    </div>
  );
}
