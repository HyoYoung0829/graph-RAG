"use client";

import { Check, ChevronRight, CircleDashed, Clock3, Coins, FileStack, Layers, MinusCircle, Route, XCircle, CheckCircle2 } from "lucide-react";
import { motion } from "motion/react";
import type { ReactNode } from "react";

import { IncidentMarker } from "@/components/ui/incident-marker";
import { cn } from "@/components/ui/cn";
import { FAILURE_STAGE_LABEL, RETRIEVER_DESCRIPTION, TRACE_KIND_LABEL, VERDICT_LABEL, formatCost, formatDate, formatLatency } from "@/domain/labels";
import type { AnswerDiff, ClaimChange } from "@/domain/snapshot-diff";
import type { AnswerClaim, Citation, Incident, Judgement, RetrievalAnswer, SourceDocument } from "@/domain/types";

import { GraphPaths } from "./graph-paths";
import { RetrieverBadge } from "./retriever-badge";

export type AnswerContext = {
  incidents: Map<string, Incident>;
  documents: Map<string, SourceDocument>;
  focusIncidentId: string | null;
  arrange: "claims" | "incidents";
  showChanges: boolean;
  previousLabel: string | null;
  onOpenEvidence: (citationId: string | null) => void;
};

function citationNumber(answer: RetrievalAnswer, citationId: string) {
  return answer.citations.findIndex((citation) => citation.id === citationId) + 1;
}

function CitationButton({ answer, citation, context }: { answer: RetrievalAnswer; citation: Citation; context: AnswerContext }) {
  const number = citationNumber(answer, citation.id);
  const document = context.documents.get(citation.documentId);
  return (
    <button
      type="button"
      onClick={() => context.onOpenEvidence(citation.id)}
      aria-label={`근거 ${number} 열기: ${document?.title ?? citation.documentId} ${citation.page}쪽`}
      className="ml-1 inline-flex h-[1.125rem] min-w-[1.125rem] translate-y-[-2px] items-center justify-center rounded-md bg-sunken px-1 align-middle text-[0.6875rem] font-semibold tabular text-ink-muted ring-1 ring-inset ring-line transition-colors hover:bg-action hover:text-white hover:ring-action"
    >
      {number}
    </button>
  );
}

function ChangeBadge({ change, previousLabel }: { change: ClaimChange | undefined; previousLabel: string | null }) {
  if (!change || change.kind === "same") return null;
  const isNew = change.kind === "new";
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-[0.6875rem] font-semibold ring-1 ring-inset",
        isNew ? "bg-new-soft text-new ring-new/20" : "bg-updated-soft text-updated ring-updated/20",
      )}
      title={previousLabel ? `${previousLabel} 대비` : undefined}
    >
      {isNew ? "새로 확인" : "갱신"}
    </span>
  );
}

function ClaimItem({ answer, claim, context, change, showIncident }: { showIncident: boolean; answer: RetrievalAnswer; claim: AnswerClaim; context: AnswerContext; change: ClaimChange | undefined }) {
  const dimmed = context.focusIncidentId !== null && !claim.incidentIds.includes(context.focusIncidentId);
  const focused = context.focusIncidentId !== null && !dimmed;
  const citations = claim.citationIds
    .map((id) => answer.citations.find((citation) => citation.id === id))
    .filter((citation): citation is Citation => Boolean(citation));
  const visibleChange = context.showChanges ? change : undefined;

  return (
    <li
      className={cn(
        "relative rounded-xl px-3 py-2.5 transition-[opacity,background-color,box-shadow] duration-200 motion-reduce:transition-none",
        dimmed && "opacity-40",
        focused && "bg-sunken/70",
        visibleChange?.kind === "new" && "bg-new-soft/70 ring-1 ring-inset ring-new/15",
        visibleChange?.kind === "updated" && "bg-updated-soft/70 ring-1 ring-inset ring-updated/15",
      )}
    >
      <div className="flex gap-3">
        <span className="mt-[0.3rem] flex size-[1.125rem] shrink-0 items-center justify-center rounded-full bg-supported-soft text-supported ring-1 ring-inset ring-supported/20">
          <Check className="size-3" strokeWidth={3} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[0.9375rem] leading-7 text-ink">
            {claim.text}
            <span className="whitespace-nowrap">
              {citations.map((citation) => (
                <CitationButton key={citation.id} answer={answer} citation={citation} context={context} />
              ))}
            </span>
          </p>
          {((showIncident && claim.incidentIds.length > 0) || visibleChange) && (
            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              {showIncident && claim.incidentIds.map((id) => {
                const incident = context.incidents.get(id);
                return incident ? <IncidentMarker key={id} incident={incident} /> : null;
              })}
              <ChangeBadge change={visibleChange} previousLabel={context.previousLabel} />
            </div>
          )}
          {visibleChange?.kind === "updated" && (
            <details className="group/prev mt-1.5 text-sm">
              <summary className="inline-flex w-fit items-center gap-1 rounded text-xs font-semibold text-updated marker:content-none [&::-webkit-details-marker]:hidden">
                <ChevronRight className="size-3.5 transition-transform group-open/prev:rotate-90 motion-reduce:transition-none" aria-hidden />
                {context.previousLabel ?? "이전 시점"}의 문장
              </summary>
              <p className="mt-1 border-l-2 border-updated/30 pl-2.5 text-[0.8125rem] leading-6 text-ink-muted">
                <span className="sr-only">이전 문장: </span>
                {visibleChange.previousText}
              </p>
            </details>
          )}
        </div>
      </div>
    </li>
  );
}

function groupByIncident(claims: AnswerClaim[]) {
  const groups = new Map<string, AnswerClaim[]>();
  for (const claim of claims) {
    const key = claim.incidentIds.length === 0 ? "none" : [...claim.incidentIds].sort().join("+");
    groups.set(key, [...(groups.get(key) ?? []), claim]);
  }
  return [...groups.entries()];
}

function ClaimList({ answer, context, diff }: { answer: RetrievalAnswer; context: AnswerContext; diff: AnswerDiff | null }) {
  const multipleIncidents = new Set(answer.claims.flatMap(claim => claim.incidentIds)).size > 1;
  if (answer.claims.length === 0) {
    return <p className="rounded-xl bg-sunken/60 px-3 py-2.5 text-sm text-ink-muted">근거로 뒷받침한 주장이 없습니다.</p>;
  }

  if (context.arrange === "claims") {
    return (
      <ul className="-mx-3 space-y-0.5">
        {answer.claims.map((claim) => (
          <ClaimItem showIncident={multipleIncidents} key={claim.id} answer={answer} claim={claim} context={context} change={diff?.claims.get(claim.id)} />
        ))}
      </ul>
    );
  }

  return (
    <div className="space-y-4">
      {groupByIncident(answer.claims).map(([key, claims]) => {
        const incidents = key === "none" ? [] : key.split("+").map((id) => context.incidents.get(id)).filter((item): item is Incident => Boolean(item));
        return (
          <section key={key} aria-label={incidents.length ? `사건 ${incidents.map((item) => item.marker).join("·")}` : "사건 미지정"}>
            <h5 className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-ink-muted">
              {incidents.length === 0 && "특정 사건에 묶이지 않은 주장"}
              {incidents.length === 1 && (
                <>
                  <IncidentMarker incident={incidents[0]} decorative />
                  <span className="text-ink">{incidents[0].title}</span>
                  <span className="font-normal tabular text-ink-subtle">{formatDate(incidents[0].occurredAt)} 발생</span>
                </>
              )}
              {incidents.length > 1 && (
                <>
                  {incidents.map((incident) => <IncidentMarker key={incident.id} incident={incident} />)}
                  <span className="text-ink">여러 사건에 걸친 주장</span>
                </>
              )}
            </h5>
            <ul className="-mx-3 mt-1 space-y-0.5">
              {claims.map((claim) => (
                <ClaimItem showIncident={multipleIncidents} key={claim.id} answer={answer} claim={claim} context={context} change={diff?.claims.get(claim.id)} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

const VERDICT_STYLE: Record<Judgement["verdict"], { icon: typeof CheckCircle2; className: string }> = {
  correct: { icon: CheckCircle2, className: "bg-supported-soft text-supported ring-supported/20" },
  abstained_ok: { icon: CheckCircle2, className: "bg-supported-soft text-supported ring-supported/20" },
  partial: { icon: MinusCircle, className: "bg-unresolved-soft text-unresolved ring-unresolved/25" },
  wrong: { icon: XCircle, className: "bg-danger-soft text-danger ring-danger/20" },
  missed: { icon: XCircle, className: "bg-danger-soft text-danger ring-danger/20" },
};

export function JudgementNote({ judgement }: { judgement: Judgement }) {
  const style = VERDICT_STYLE[judgement.verdict];
  const Icon = style.icon;
  return (
    <div className={cn("rounded-xl px-3.5 py-2.5 text-[0.8125rem] leading-5 ring-1 ring-inset", style.className)}>
      <p className="flex flex-wrap items-center gap-x-1.5 font-semibold">
        <Icon className="size-4 shrink-0" aria-hidden />
        <span className="rounded bg-surface/70 px-1 text-[0.6875rem] font-semibold uppercase tracking-wide opacity-90">예시 채점</span>
        {VERDICT_LABEL[judgement.verdict]}
        {judgement.failureStage && <span className="font-medium opacity-90">· {FAILURE_STAGE_LABEL[judgement.failureStage]}</span>}
      </p>
      <p className="mt-1 text-ink-muted">{judgement.note}</p>
    </div>
  );
}

export function SectionLabel({ children, count, icon }: { children: ReactNode; count?: number; icon?: ReactNode }) {
  return (
    <h4 className="flex items-center gap-1.5 text-[0.6875rem] font-semibold uppercase tracking-[0.08em] text-ink-subtle">
      {icon}
      {children}
      {count !== undefined && <span className="rounded-full bg-sunken px-1.5 tabular text-ink-muted">{count}</span>}
    </h4>
  );
}

/** 확인된 사실, 확인할 수 없는 내용, 관계 경로, 검색 과정. 질문하기 답변과 비교 화면이 함께 쓴다. */
export function AnswerBody({
  answer,
  diff,
  context,
  paths,
}: {
  answer: RetrievalAnswer;
  diff: AnswerDiff | null;
  context: AnswerContext;
  paths: ReactNode;
}) {
  const showDiff = context.showChanges && diff !== null;
  return (
    <>
        <section aria-label="확인된 사실" className="reading-block">
          <SectionLabel count={answer.claims.length}>확인된 사실</SectionLabel>
          <div className="mt-2">
            <ClaimList answer={answer} context={context} diff={diff} />
          </div>
          {showDiff && diff.removed.length > 0 && (
            <div className="mt-2 rounded-xl border border-dashed border-line-strong px-3.5 py-2.5 text-[0.8125rem] text-ink-muted">
              <p className="font-semibold text-ink">{context.previousLabel}에는 있었지만 지금은 빠진 주장</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {diff.removed.map((item) => <li key={item.id}><s>{item.text}</s></li>)}
              </ul>
            </div>
          )}
        </section>

        {(answer.unresolved.length > 0 || (showDiff && diff.resolved.length > 0)) && <section aria-label="아직 확인할 수 없는 내용" className="reading-block">
          <SectionLabel count={answer.unresolved.length}>아직 확인할 수 없는 내용</SectionLabel>
          {answer.unresolved.length === 0 ? (
            <p className="mt-2 text-[0.8125rem] leading-6 text-ink-subtle">
              {answer.retriever === "baseline" ? "보류한 내용 없이 답했습니다." : "보류한 내용이 없습니다."}
            </p>
          ) : (
            <ul className="mt-2 space-y-2">
              {answer.unresolved.map((item) => (
                <li key={item.id} className="rounded-xl border border-dashed border-unresolved-line bg-unresolved-soft/70 px-3.5 py-2.5">
                  <p className="flex flex-wrap items-center gap-1.5 text-sm font-semibold text-ink">
                    <CircleDashed className="size-4 shrink-0 text-unresolved" aria-hidden />
                    {item.text}
                    {showDiff && diff.newlyUnresolved.has(item.id) && (
                      <span className="rounded-full bg-new-soft px-2 py-0.5 text-[0.6875rem] font-semibold text-new ring-1 ring-inset ring-new/20">새로 보류</span>
                    )}
                  </p>
                  <p className="mt-0.5 pl-[1.375rem] text-[0.8125rem] leading-5 text-ink-muted">{item.reason}</p>
                </li>
              ))}
            </ul>
          )}
          {showDiff && diff.resolved.length > 0 && (
            <div className="mt-2 rounded-xl bg-new-soft px-3.5 py-2.5 text-[0.8125rem] leading-5 text-ink-muted ring-1 ring-inset ring-new/15">
              <p className="font-semibold text-new">{context.previousLabel}에는 보류했지만 이제 답한 내용</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {diff.resolved.map((item) => <li key={item.id}>{item.text}</li>)}
              </ul>
            </div>
          )}
        </section>}

        {paths && (
          <section aria-label="관계 경로">
            <SectionLabel count={answer.paths.length} icon={<Route className="size-3.5" aria-hidden />}>관계 경로</SectionLabel>
            {paths}
          </section>
        )}

        <details className="group rounded-xl bg-sunken/50 ring-1 ring-inset ring-line/80">
          <summary className="flex items-center gap-2 rounded-xl px-3.5 py-2.5 text-[0.8125rem] font-semibold marker:content-none [&::-webkit-details-marker]:hidden">
            <Layers className="size-4 text-ink-subtle" aria-hidden />
            검색 과정
            <span className="font-normal text-ink-subtle">{answer.trace.length}단계</span>
            <ChevronRight className="ml-auto size-4 text-ink-subtle transition-transform group-open:rotate-90 motion-reduce:transition-none" aria-hidden />
          </summary>
          <ol className="relative space-y-3 px-3.5 pb-3.5 pt-1">
            {answer.trace.map((step, index) => (
              <li key={`${step.kind}-${index}`} className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-2.5 text-[0.8125rem] leading-5">
                <span className="flex size-6 items-center justify-center rounded-full bg-surface text-[0.6875rem] font-semibold tabular text-ink-muted ring-1 ring-line">{index + 1}</span>
                <span>
                  <span className="font-semibold text-ink">{step.label}</span>
                  <span className="ml-1.5 text-xs text-ink-subtle">{TRACE_KIND_LABEL[step.kind]}</span>
                  <span className="mt-0.5 block text-ink-muted">{step.detail}</span>
                </span>
              </li>
            ))}
          </ol>
        </details>
          </>
  );
}

export function AnswerPanel({
  answer,
  diff,
  context,
  className,
}: {
  answer: RetrievalAnswer;
  diff: AnswerDiff | null;
  context: AnswerContext;
  className?: string;
}) {
  const headingId = `answer-${answer.retriever}`;

  return (
    <motion.article
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: [0.2, 0.9, 0.3, 1], delay: answer.retriever === "graphrag" ? 0.06 : 0 }}
      aria-labelledby={headingId}
      className={cn("relative flex min-w-0 flex-col overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-lift)] ring-1 ring-line", className)}
    >
      <header className="px-5 pb-4 pt-5 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <h3 id={headingId}><RetrieverBadge retriever={answer.retriever} /></h3>
          <span className="text-xs text-ink-subtle">{RETRIEVER_DESCRIPTION[answer.retriever]}</span>
        </div>
        <p className="mt-3.5 text-[1.0625rem] font-medium leading-8 tracking-[-0.01em] text-ink">{answer.summary}</p>
      </header>

      <div className="flex flex-1 flex-col gap-6 px-5 pb-5 sm:px-6">
        {answer.judgement && <JudgementNote judgement={answer.judgement} />}
        <AnswerBody answer={answer} diff={diff} context={context} paths={answer.paths.length > 0 ? <GraphPaths answer={answer} onOpenEvidence={context.onOpenEvidence} /> : null} />
      </div>

      <footer className="mt-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-2.5 border-t border-line bg-paper/60 px-5 py-3 sm:px-6">
        <dl className="flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
          <div className="flex items-center gap-1 rounded-full bg-surface px-2 py-1 ring-1 ring-line">
            <Clock3 className="size-3.5" aria-hidden />
            <dt className="sr-only">지연</dt>
            <dd className="tabular font-semibold text-ink">{formatLatency(answer.metrics.latencyMs)}</dd>
          </div>
          <div className="flex items-center gap-1 rounded-full bg-surface px-2 py-1 ring-1 ring-line">
            <Coins className="size-3.5" aria-hidden />
            <dt className="sr-only">비용</dt>
            <dd className="tabular font-semibold text-ink">{formatCost(answer.metrics.costUsd)}</dd>
          </div>
          <div className="flex items-center gap-1 rounded-full bg-surface px-2 py-1 ring-1 ring-line">
            <dt>근거</dt>
            <dd className="tabular font-semibold text-ink">{answer.metrics.evidenceTokens.toLocaleString("ko-KR")} tok</dd>
          </div>
          <div className="text-[0.6875rem] text-ink-subtle">예시 값</div>
        </dl>
        <button
          type="button"
          onClick={() => context.onOpenEvidence(null)}
          className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-surface px-3 text-[0.8125rem] font-semibold text-ink shadow-[var(--shadow-card)] ring-1 ring-line transition-colors hover:bg-sunken"
        >
          <FileStack className="size-4 text-ink-muted" aria-hidden />
          근거 {answer.citations.length}개 보기
        </button>
      </footer>
    </motion.article>
  );
}
