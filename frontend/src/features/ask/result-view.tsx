"use client";

import Link from "next/link";
import { FilePlus2, FlaskConical, GitCompareArrows, List, Network } from "lucide-react";
import { Tabs } from "radix-ui";
import { useCallback, useMemo, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { IncidentMarker } from "@/components/ui/incident-marker";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { cn } from "@/components/ui/cn";
import { QUESTION_TYPE_LABEL, formatDate } from "@/domain/labels";
import { diffAnswers, hasChanges, type AnswerDiff } from "@/domain/snapshot-diff";
import type { AskResult, CorpusSnapshot, RetrievalAnswer, RetrieverKind, SourceDocument } from "@/domain/types";

import { AnswerBody, AnswerPanel, SectionLabel, type AnswerContext } from "./answer-panel";
import { EvidenceDialog, EvidenceList } from "./evidence-dialog";
import { GraphPaths } from "./graph-paths";
import { PathDiagram } from "./path-diagram";
import { RetrieverBadge } from "./retriever-badge";

const RETRIEVERS: RetrieverKind[] = ["baseline", "graphrag"];
const WIDE_SCREEN = "(min-width: 1280px)";

/** 현재 답변이 새로 인용한 보고서 (이전 기준일 답변에는 없던 것) */
function newlyCitedDocuments(current: RetrievalAnswer, previous: RetrievalAnswer, documents: Map<string, SourceDocument>) {
  const before = new Set(previous.citations.map((citation) => citation.documentId));
  const ids = [...new Set(current.citations.map((citation) => citation.documentId))].filter((id) => !before.has(id));
  return ids.map((id) => documents.get(id)).filter((item): item is SourceDocument => Boolean(item));
}

function DiffCount({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs ring-1 ring-inset", value > 0 ? tone : "bg-surface text-ink-subtle ring-line")}>
      {label} <span className="tabular font-semibold">{value}</span>
    </span>
  );
}

function DiffCounts({ diff }: { diff: AnswerDiff }) {
  if (!hasChanges(diff)) return <span className="text-xs text-ink-subtle">달라진 내용 없음</span>;
  return (
    <span className="flex flex-wrap gap-1.5">
      <DiffCount label="새로 확인" value={diff.counts.new} tone="bg-new-soft text-new ring-new/20" />
      <DiffCount label="갱신" value={diff.counts.updated} tone="bg-updated-soft text-updated ring-updated/20" />
      <DiffCount label="빠짐" value={diff.counts.removed} tone="bg-sunken text-ink ring-line-strong" />
      <DiffCount label="보류 해소" value={diff.counts.resolved} tone="bg-supported-soft text-supported ring-supported/20" />
    </span>
  );
}

function ChangeToggle({ checked, onChange }: { checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-[0.8125rem] font-medium">
      <span>변경 표시</span>
      <input type="checkbox" role="switch" checked={checked} onChange={(event) => onChange(event.target.checked)} className="peer sr-only" />
      <span
        aria-hidden
        className="relative h-5 w-9 rounded-full bg-line-strong transition-colors peer-checked:bg-new peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus after:absolute after:left-0.5 after:top-0.5 after:size-4 after:rounded-full after:bg-white after:shadow after:transition-transform peer-checked:after:translate-x-4 motion-reduce:after:transition-none"
      />
    </label>
  );
}

/** 사건이 여럿인 답변에서 주장 배열과 사건 강조를 바꾼다. */
function IncidentControls({
  result,
  answers,
  arrange,
  onArrange,
  focusIncidentId,
  onFocus,
}: {
  result: AskResult;
  /** 이 답변(들)이 다룬 사건만 보여준다. */
  answers: RetrievalAnswer[];
  arrange: AnswerContext["arrange"];
  onArrange: (value: AnswerContext["arrange"]) => void;
  focusIncidentId: string | null;
  onFocus: (id: string | null) => void;
}) {
  const used = new Set(answers.flatMap((answer) => answer.claims.flatMap((claim) => claim.incidentIds)));
  const incidents = result.incidents.filter((incident) => used.has(incident.id)).sort((a, b) => (a.marker ?? "").localeCompare(b.marker ?? ""));
  if (incidents.length < 2) return null;
  return (
    <div className="flex flex-wrap items-end gap-x-5 gap-y-3 border-y border-line py-3">
      <SegmentedControl
        legend="주장 배열"
        size="sm"
        value={arrange}
        onChange={onArrange}
        options={[{ value: "claims", label: "답변 순서" }, { value: "incidents", label: "사건별" }]}
      />
      <div className="min-w-0">
        <p className="mb-1.5 text-xs font-medium text-ink-subtle" id="incident-focus-label">사건 강조 · 이 답변이 다룬 사건 {incidents.length}건</p>
        <div role="group" aria-labelledby="incident-focus-label" className="flex flex-wrap gap-1">
          {incidents.map((incident) => {
            const pressed = focusIncidentId === incident.id;
            return (
              <button
                key={incident.id}
                type="button"
                aria-pressed={pressed}
                onClick={() => onFocus(pressed ? null : incident.id)}
                title={incident.title}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-[0.8125rem] ring-1 ring-inset transition-colors",
                  pressed ? "bg-primary font-semibold text-white ring-primary" : "bg-surface text-ink-muted ring-line hover:text-ink hover:ring-line-strong",
                )}
              >
                <IncidentMarker incident={incident} decorative />
                <span className="max-w-[10rem] truncate">{incident.title}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function PathSection({ answer, onOpenEvidence }: { answer: RetrievalAnswer; onOpenEvidence: (citationId: string) => void }) {
  const [mode, setMode] = useState<"diagram" | "list">("diagram");
  return (
    <div className="mt-2 space-y-2">
      <div className="flex justify-end">
        <SegmentedControl
          legend="관계 경로 보기 방식"
          hideLegend
          size="sm"
          value={mode}
          onChange={setMode}
          options={[
            { value: "diagram", label: <span className="inline-flex items-center gap-1"><Network className="size-3.5" aria-hidden />그림</span> },
            { value: "list", label: <span className="inline-flex items-center gap-1"><List className="size-3.5" aria-hidden />목록</span> },
          ]}
        />
      </div>
      {mode === "diagram" ? <PathDiagram answer={answer} onOpenEvidence={onOpenEvidence} /> : <GraphPaths answer={answer} onOpenEvidence={(id) => id && onOpenEvidence(id)} />}
      <p className="text-xs text-ink-subtle">관계 이름의 번호를 누르면 그 관계를 뒷받침하는 원문이 열립니다.</p>
    </div>
  );
}

export function ResultView({
  result,
  snapshot,
  previous,
}: {
  result: AskResult;
  snapshot: CorpusSnapshot;
  previous: { snapshot: CorpusSnapshot; result: AskResult } | null;
}) {
  const [tab, setTab] = useState<"answer" | "compare">("answer");
  const [arrange, setArrange] = useState<AnswerContext["arrange"]>("claims");
  const [focusIncidentId, setFocusIncidentId] = useState<string | null>(null);
  const [showChanges, setShowChanges] = useState(true);
  const [selected, setSelected] = useState<{ retriever: RetrieverKind; citationId: string | null }>({ retriever: "graphrag", citationId: null });
  const [sheet, setSheet] = useState<{ retriever: RetrieverKind; citationId: string | null } | null>(null);
  const opener = useRef<HTMLElement | null>(null);

  const incidents = useMemo(() => new Map(result.incidents.map((incident) => [incident.id, incident])), [result.incidents]);
  const documents = useMemo(() => new Map([...result.documents, ...(previous?.result.documents ?? [])].map((document) => [document.id, document])), [result.documents, previous]);
  const diffs = useMemo(
    () => previous
      ? ({ baseline: diffAnswers(previous.result.answers.baseline, result.answers.baseline), graphrag: diffAnswers(previous.result.answers.graphrag, result.answers.graphrag) } satisfies Record<RetrieverKind, AnswerDiff>)
      : null,
    [previous, result],
  );
  const activeFocus = focusIncidentId && incidents.has(focusIncidentId) ? focusIncidentId : null;
  const answer = result.answers.graphrag;

  // 넓은 화면에서는 옆 패널의 근거로 이동하고, 좁은 화면에서는 시트를 연다.
  const openEvidence = useCallback((retriever: RetrieverKind, citationId: string | null) => {
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (retriever === "graphrag" && window.matchMedia(WIDE_SCREEN).matches && tab === "answer") {
      setSelected({ retriever, citationId });
      if (!citationId) return;
      requestAnimationFrame(() => {
        const target = document.getElementById(`evidence-${retriever}-${citationId}`);
        target?.scrollIntoView({ block: "nearest", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
        target?.focus({ preventScroll: true });
      });
      return;
    }
    setSheet({ retriever, citationId });
  }, [tab]);

  const contextFor = (retriever: RetrieverKind): AnswerContext => ({
    incidents,
    documents,
    focusIncidentId: activeFocus,
    arrange,
    showChanges,
    previousLabel: previous?.snapshot.label ?? null,
    onOpenEvidence: (citationId) => openEvidence(retriever, citationId),
  });

  const graphDiff = diffs?.graphrag ?? null;
  const newDocuments = previous ? newlyCitedDocuments(answer, previous.result.answers.graphrag, documents) : [];

  return (
    <Tabs.Root value={tab} onValueChange={(value) => setTab(value as typeof tab)}>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 border-b border-line">
        <div className="min-w-0 pb-4">
          <p className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
            <Badge tone="outline">{QUESTION_TYPE_LABEL[result.question.type]}</Badge>
            <span className="tabular">{snapshot.label === "최신" ? `최신 자료 기준 (${formatDate(snapshot.asOf)})` : snapshot.label} · 보고서 {snapshot.documentIds.length}건에서 검색</span>
          </p>
          <h1 id="result-question" tabIndex={-1} className="mt-2 text-balance text-xl font-bold tracking-[-0.03em] outline-none sm:text-2xl">{result.question.text}</h1>
        </div>
        <Tabs.List aria-label="답변 보기" className="-mb-px flex gap-4">
          <Tabs.Trigger value="answer" className="border-b-2 border-transparent pb-3 text-sm font-semibold text-ink-muted transition-colors hover:text-ink data-[state=active]:border-ink data-[state=active]:text-ink">
            답변
          </Tabs.Trigger>
          <Tabs.Trigger value="compare" className="inline-flex items-center gap-1.5 border-b-2 border-transparent pb-3 text-sm font-semibold text-ink-muted transition-colors hover:text-ink data-[state=active]:border-ink data-[state=active]:text-ink">
            <FlaskConical className="size-4" aria-hidden />
            기준선과 비교
          </Tabs.Trigger>
        </Tabs.List>
      </div>

      <Tabs.Content value="answer" className="pt-6 outline-none">
        <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_25rem]">
          <article aria-labelledby="result-question" className="min-w-0 space-y-6">
            <div className="summary-panel"><h2>답변 요약</h2><p className="answer-summary text-[1.125rem] font-medium leading-8 tracking-[-0.01em]">{answer.summary}</p></div>
            {result.incidents.length > 0 && <div className="flex flex-wrap gap-2">{result.incidents.filter(item => answer.claims.some(claim => claim.incidentIds.includes(item.id))).map(item => <Link key={item.id} className="graph-jump" href={`/graph?node=${encodeURIComponent(item.id)}&depth=1`}>{item.title} · 연결 보기 ↗</Link>)}</div>}

            {previous && graphDiff && (Object.values(graphDiff.counts).some(Boolean) || graphDiff.newlyUnresolved.size > 0 || newDocuments.length > 0) && (
              <section aria-labelledby="change-heading" className="rounded-xl bg-new-soft/50 px-4 py-3.5 ring-1 ring-inset ring-new/15">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 id="change-heading" className="flex items-center gap-2 text-sm font-semibold">
                    <GitCompareArrows className="size-4 text-new" aria-hidden />
                    {previous.snapshot.label} 답변과 달라진 점
                  </h2>
                  <ChangeToggle checked={showChanges} onChange={setShowChanges} />
                </div>
                <div className="mt-2"><DiffCounts diff={graphDiff} /></div>
                {newDocuments.length > 0 && (
                  <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
                    <span>이후 공개되어 새로 인용한 보고서</span>
                    {newDocuments.map((document) => (
                      <span key={document.id} className="inline-flex items-center gap-1 rounded-md bg-surface px-1.5 py-0.5 ring-1 ring-line">
                        <FilePlus2 className="size-3.5 text-new" aria-hidden />
                        <span className="font-medium text-ink">{document.title}</span>
                        <span className="tabular">{formatDate(document.publishedAt)}</span>
                      </span>
                    ))}
                  </p>
                )}
              </section>
            )}

            <IncidentControls result={result} answers={[answer]} arrange={arrange} onArrange={setArrange} focusIncidentId={activeFocus} onFocus={setFocusIncidentId} />

            <AnswerBody
              answer={answer}
              diff={graphDiff}
              context={contextFor("graphrag")}
              paths={answer.paths.length > 0 ? <PathSection answer={answer} onOpenEvidence={(id) => openEvidence("graphrag", id)} /> : null}
            />
          </article>

          <aside aria-labelledby="evidence-heading" className="hidden xl:sticky xl:top-6 xl:block">
            <div className="flex max-h-[calc(100dvh-3rem)] flex-col rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
              <div className="border-b border-line px-5 py-4">
                <SectionLabel count={answer.citations.length}>
                  <span id="evidence-heading">근거</span>
                </SectionLabel>
                <p className="mt-1 text-xs text-ink-subtle">답변 문장의 번호를 누르면 해당 근거로 이동합니다.</p>
              </div>
              <div className="min-h-0 overflow-y-auto px-5 py-4">
                <EvidenceList
                  answer={answer}
                  selectedCitationId={selected.retriever === "graphrag" ? selected.citationId : null}
                  documents={documents}
                  incidents={incidents}
                  onSelect={(citationId) => setSelected({ retriever: "graphrag", citationId })}
                />
              </div>
            </div>
          </aside>
        </div>
      </Tabs.Content>

      <Tabs.Content value="compare" className="space-y-5 pt-6 outline-none">
        <div className="flex flex-wrap items-start justify-between gap-4 rounded-xl bg-surface px-4 py-3.5 ring-1 ring-line">
          <p className="max-w-3xl text-[0.8125rem] leading-6 text-ink-muted">
            <span className="font-semibold text-ink">실험 화면 · </span>
            같은 질문을 원문 하이브리드 검색(기준선)과 GraphRAG로 같은 근거 분량에서 실행한 결과입니다. 각 답변의 채점은 평가 세트의 기대 답과 대조한 <span className="font-semibold text-ink">예시 채점</span>입니다.
          </p>
          {diffs && previous && (
            <div className="flex flex-col gap-1.5 text-xs">
              <span className="font-semibold text-ink">{previous.snapshot.label} 대비</span>
              {RETRIEVERS.map((retriever) => (
                <span key={retriever} className="flex flex-wrap items-center gap-2"><RetrieverBadge retriever={retriever} size="sm" /><DiffCounts diff={diffs[retriever]} /></span>
              ))}
            </div>
          )}
        </div>
        <IncidentControls result={result} answers={[result.answers.baseline, result.answers.graphrag]} arrange={arrange} onArrange={setArrange} focusIncidentId={activeFocus} onFocus={setFocusIncidentId} />
        <div className="grid items-start gap-5 lg:grid-cols-2">
          {RETRIEVERS.map((retriever) => (
            <AnswerPanel key={`${retriever}-${result.snapshotId}`} answer={result.answers[retriever]} diff={diffs?.[retriever] ?? null} context={contextFor(retriever)} />
          ))}
        </div>
      </Tabs.Content>

      <EvidenceDialog
        answer={sheet ? result.answers[sheet.retriever] : null}
        selectedCitationId={sheet?.citationId ?? null}
        documents={documents}
        incidents={incidents}
        returnFocusRef={opener}
        onClose={() => setSheet(null)}
      />
    </Tabs.Root>
  );
}
