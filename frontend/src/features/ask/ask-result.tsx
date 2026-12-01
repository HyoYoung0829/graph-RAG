"use client";

import { ArrowRight, FilePlus2, GitCompareArrows } from "lucide-react";
import { useMemo, useRef, useState } from "react";

import { IncidentMarker } from "@/components/ui/incident-marker";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { cn } from "@/components/ui/cn";
import { QUESTION_TYPE_LABEL, formatDate } from "@/domain/labels";
import { diffAnswers, hasChanges, type AnswerDiff } from "@/domain/snapshot-diff";
import type { AskResult, CorpusSnapshot, RetrieverKind, SourceDocument } from "@/domain/types";

import { AnswerPanel, type AnswerContext } from "./answer-panel";
import { EvidenceDialog } from "./evidence-dialog";
import { RetrieverBadge } from "./retriever-badge";

type View = "both" | RetrieverKind;
const RETRIEVERS: RetrieverKind[] = ["baseline", "graphrag"];

function DiffCount({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ring-1 ring-inset", value > 0 ? tone : "bg-surface text-ink-subtle ring-line")}>
      {label}
      <span className="tabular font-semibold">{value}</span>
    </span>
  );
}

function DiffSummary({
  previous,
  current,
  addedDocuments,
  diffs,
  showChanges,
  onToggle,
}: {
  previous: CorpusSnapshot;
  current: CorpusSnapshot;
  addedDocuments: SourceDocument[];
  diffs: Record<RetrieverKind, AnswerDiff>;
  showChanges: boolean;
  onToggle: (value: boolean) => void;
}) {
  return (
    <section aria-labelledby="diff-heading" className="overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line bg-gradient-to-r from-new-soft/80 to-surface px-5 py-4">
        <div className="min-w-0">
          <h3 id="diff-heading" className="flex flex-wrap items-center gap-2 text-sm font-semibold">
            <span className="flex size-7 items-center justify-center rounded-lg bg-surface text-new shadow-[var(--shadow-card)] ring-1 ring-new/20">
              <GitCompareArrows className="size-4" aria-hidden />
            </span>
            <span>{previous.label}</span>
            <ArrowRight className="size-3.5 text-ink-subtle" aria-hidden />
            <span>{current.label}</span>
            <span className="font-normal text-ink-muted">· 답변 변화</span>
          </h3>
          {addedDocuments.length > 0 && (
            <ul className="mt-2 flex flex-wrap gap-1.5">
              {addedDocuments.map((document) => (
                <li key={document.id} className="inline-flex items-center gap-1 rounded-lg bg-surface/90 px-2 py-1 text-xs text-ink-muted ring-1 ring-line">
                  <FilePlus2 className="size-3.5 text-new" aria-hidden />
                  <span className="font-medium text-ink">{document.title}</span>
                  <span className="tabular">{formatDate(document.publishedAt)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <label className="inline-flex cursor-pointer items-center gap-2 text-[0.8125rem] font-medium">
          <span>변화 표시</span>
          <input
            type="checkbox"
            role="switch"
            checked={showChanges}
            onChange={(event) => onToggle(event.target.checked)}
            className="peer sr-only"
          />
          <span
            aria-hidden
            className="relative h-5 w-9 rounded-full bg-line-strong transition-colors peer-checked:bg-new peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus after:absolute after:left-0.5 after:top-0.5 after:size-4 after:rounded-full after:bg-white after:shadow after:transition-transform peer-checked:after:translate-x-4 motion-reduce:after:transition-none"
          />
        </label>
      </div>
      <dl className="grid gap-px bg-line sm:grid-cols-2">
        {RETRIEVERS.map((retriever) => {
          const diff = diffs[retriever];
          const changed = hasChanges(diff);
          return (
            <div key={retriever} className="flex flex-wrap items-center gap-2 bg-surface px-5 py-3">
              <dt><RetrieverBadge retriever={retriever} size="sm" /></dt>
              <dd className="flex flex-wrap gap-1.5">
                {changed ? (
                  <>
                    <DiffCount label="새로 확인" value={diff.counts.new} tone="bg-new-soft text-new ring-new/20" />
                    <DiffCount label="갱신" value={diff.counts.updated} tone="bg-updated-soft text-updated ring-updated/20" />
                    <DiffCount label="빠짐" value={diff.counts.removed} tone="bg-sunken text-ink ring-line-strong" />
                    <DiffCount label="보류 해소" value={diff.counts.resolved} tone="bg-supported-soft text-supported ring-supported/20" />
                  </>
                ) : (
                  <span className="text-xs text-ink-subtle">변화 없음</span>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

export function AskResultView({
  result,
  snapshot,
  selectedSnapshotId,
  snapshots,
  previous,
  onSnapshotChange,
}: {
  result: AskResult;
  snapshot: CorpusSnapshot;
  /** 사용자가 고른 시점. 새 답변을 불러오는 동안에는 snapshot(표시 중인 답변의 시점)과 다를 수 있다. */
  selectedSnapshotId: string;
  snapshots: CorpusSnapshot[];
  previous: { snapshot: CorpusSnapshot; result: AskResult } | null;
  onSnapshotChange: (snapshotId: string) => void;
}) {
  const [view, setView] = useState<View>("both");
  const [mobileView, setMobileView] = useState<RetrieverKind>("baseline");
  const [arrange, setArrange] = useState<AnswerContext["arrange"]>("claims");
  const [focusIncidentId, setFocusIncidentId] = useState<string | null>(null);
  const [showChanges, setShowChanges] = useState(true);
  const [evidence, setEvidence] = useState<{ retriever: RetrieverKind; citationId: string | null } | null>(null);
  const evidenceOpener = useRef<HTMLElement | null>(null);

  const incidents = useMemo(() => new Map(result.incidents.map((incident) => [incident.id, incident])), [result.incidents]);
  const documents = useMemo(() => {
    const all = [...result.documents, ...(previous?.result.documents ?? [])];
    return new Map(all.map((document) => [document.id, document]));
  }, [result.documents, previous]);

  const diffs = useMemo(() => {
    if (!previous) return null;
    return {
      baseline: diffAnswers(previous.result.answers.baseline, result.answers.baseline),
      graphrag: diffAnswers(previous.result.answers.graphrag, result.answers.graphrag),
    } satisfies Record<RetrieverKind, AnswerDiff>;
  }, [previous, result]);

  const addedDocuments = useMemo(() => {
    if (!previous) return [];
    const before = new Set(previous.snapshot.documentIds);
    return snapshot.documentIds.filter((id) => !before.has(id)).map((id) => documents.get(id)).filter((item): item is SourceDocument => Boolean(item));
  }, [previous, snapshot, documents]);

  // 선택한 사건이 이 결과에 없으면 강조를 푼다.
  const activeFocus = focusIncidentId && incidents.has(focusIncidentId) ? focusIncidentId : null;
  const sortedIncidents = [...result.incidents].sort((a, b) => a.marker.localeCompare(b.marker));

  const contextFor = (retriever: RetrieverKind): AnswerContext => ({
    incidents,
    documents,
    focusIncidentId: activeFocus,
    arrange,
    showChanges,
    previousLabel: previous?.snapshot.label ?? null,
    onOpenEvidence: (citationId) => {
      evidenceOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setEvidence({ retriever, citationId });
    },
  });

  return (
    <section aria-labelledby="result-question" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 max-w-3xl">
          <p className="flex flex-wrap items-center gap-2 text-xs font-medium text-ink-subtle">
            <span className="rounded-md bg-surface px-1.5 py-0.5 font-semibold text-ink-muted ring-1 ring-line">{QUESTION_TYPE_LABEL[result.question.type]}</span>
            <span className="tabular">{snapshot.label} · {formatDate(snapshot.asOf)} 기준 · 문서 {snapshot.documentIds.length}건</span>
          </p>
          <h2 id="result-question" tabIndex={-1} className="mt-2 text-balance text-xl font-bold tracking-[-0.03em] outline-none sm:text-2xl">
            {result.question.text}
          </h2>
          <p className="mt-1.5 text-[0.8125rem] leading-5 text-ink-muted">
            <span className="font-semibold text-ink">확인할 점</span> · {result.question.purpose}
          </p>
        </div>
        <SegmentedControl
          legend="이 질문의 자료 시점"
          size="sm"
          value={selectedSnapshotId}
          onChange={onSnapshotChange}
          options={snapshots.map((item, index) => ({ value: item.id, label: `${index + 1}. ${item.label}` }))}
        />
      </div>

      {previous && diffs && (
        <DiffSummary
          previous={previous.snapshot}
          current={snapshot}
          addedDocuments={addedDocuments}
          diffs={diffs}
          showChanges={showChanges}
          onToggle={setShowChanges}
        />
      )}

      <div className="z-20 -mx-1 flex lg:sticky lg:top-3 flex-wrap items-end gap-x-5 gap-y-3 rounded-2xl bg-surface/85 px-4 py-3 shadow-[var(--shadow-card)] ring-1 ring-line backdrop-blur-md lg:top-3">
        <SegmentedControl
          legend="답변 보기"
          size="sm"
          className="max-lg:hidden"
          value={view}
          onChange={setView}
          options={[
            { value: "both", label: "나란히" },
            { value: "baseline", label: "기준선만" },
            { value: "graphrag", label: "GraphRAG만" },
          ]}
        />
        <SegmentedControl
          legend="답변 보기"
          size="sm"
          className="lg:hidden"
          value={mobileView}
          onChange={setMobileView}
          options={[
            { value: "baseline", label: "기준선" },
            { value: "graphrag", label: "GraphRAG" },
          ]}
        />
        <SegmentedControl
          legend="주장 배열"
          size="sm"
          value={arrange}
          onChange={setArrange}
          options={[
            { value: "claims", label: "답변 순서" },
            { value: "incidents", label: "사건별" },
          ]}
        />
        {sortedIncidents.length > 0 && (
          <div className="min-w-0">
            <p className="mb-1.5 text-xs font-medium text-ink-subtle" id="incident-focus-label">사건 강조</p>
            <div role="group" aria-labelledby="incident-focus-label" className="flex flex-wrap gap-1">
              {sortedIncidents.map((incident) => {
                const pressed = activeFocus === incident.id;
                return (
                  <button
                    key={incident.id}
                    type="button"
                    aria-pressed={pressed}
                    onClick={() => setFocusIncidentId(pressed ? null : incident.id)}
                    title={incident.title}
                    className={cn(
                      "inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-[0.8125rem] ring-1 ring-inset transition-colors",
                      pressed ? "bg-primary font-semibold text-white ring-primary" : "bg-surface text-ink-muted ring-line hover:text-ink hover:ring-line-strong",
                    )}
                  >
                    <IncidentMarker incident={incident} decorative />
                    <span className="max-w-[9rem] truncate">{incident.title}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <div className={cn("grid items-start gap-5", view === "both" && "lg:grid-cols-2")}>
        {RETRIEVERS.map((retriever) => (
          <AnswerPanel
            key={`${retriever}-${result.snapshotId}`}
            answer={result.answers[retriever]}
            diff={diffs?.[retriever] ?? null}
            context={contextFor(retriever)}
            className={cn(
              view !== "both" && view !== retriever && "lg:hidden",
              mobileView !== retriever && "max-lg:hidden",
            )}
          />
        ))}
      </div>

      <EvidenceDialog
        answer={evidence ? result.answers[evidence.retriever] : null}
        selectedCitationId={evidence?.citationId ?? null}
        documents={documents}
        incidents={incidents}
        returnFocusRef={evidenceOpener}
        onClose={() => setEvidence(null)}
      />
    </section>
  );
}
