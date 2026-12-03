"use client";

import { ArrowUpRight, FileText, X } from "lucide-react";
import Link from "next/link";
import { Dialog } from "radix-ui";
import type { RefObject } from "react";

import { IncidentMarker } from "@/components/ui/incident-marker";
import { cn } from "@/components/ui/cn";
import { formatDate } from "@/domain/labels";
import type { Citation, Incident, RetrievalAnswer, SourceDocument } from "@/domain/types";

import { RetrieverBadge } from "./retriever-badge";

const FOUND_BY_LABEL: Record<Citation["foundBy"], string> = {
  text_search: "원문 검색",
  graph_path: "관계 경로",
  aggregation: "사건 집계",
};

export function reportHref(citation: Pick<Citation, "documentId" | "paragraphId">) {
  return `/reports/${citation.documentId}?p=${citation.paragraphId}`;
}

function groupByDocument(answer: RetrievalAnswer, documents: Map<string, SourceDocument>) {
  const groups: { document: SourceDocument | undefined; documentId: string; citations: { citation: Citation; number: number }[] }[] = [];
  answer.citations.forEach((citation, index) => {
    const group = groups.find((item) => item.documentId === citation.documentId);
    const entry = { citation, number: index + 1 };
    if (group) group.citations.push(entry);
    else groups.push({ documentId: citation.documentId, document: documents.get(citation.documentId), citations: [entry] });
  });
  return groups;
}

/** 답변이 인용한 근거를 보고서별로 묶어 보여준다. 선택한 근거는 강조한다. */
export function EvidenceList({
  answer,
  selectedCitationId,
  documents,
  incidents,
  onSelect,
}: {
  answer: RetrievalAnswer;
  selectedCitationId: string | null;
  documents: Map<string, SourceDocument>;
  incidents: Map<string, Incident>;
  onSelect?: (citationId: string) => void;
}) {
  return (
    <ul className="space-y-5">
      {groupByDocument(answer, documents).map((group) => (
        <li key={group.documentId}>
          <div className="flex items-start gap-2.5">
            <FileText className="mt-0.5 size-4 shrink-0 text-ink-subtle" aria-hidden />
            <div className="min-w-0">
              <h3 className="text-sm font-semibold leading-snug">{group.document?.title ?? group.documentId}</h3>
              {group.document && (
                <p className="mt-0.5 text-xs text-ink-subtle">
                  {group.document.reportNumber} · {group.document.kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"} ·{" "}
                  <span className="tabular">{formatDate(group.document.publishedAt)} 공개</span>
                </p>
              )}
            </div>
          </div>
          <ol className="mt-2.5 space-y-2">
            {group.citations.map(({ citation, number }) => {
              const incident = citation.incidentId ? incidents.get(citation.incidentId) : undefined;
              const selected = citation.id === selectedCitationId;
              return (
                <li
                  key={citation.id}
                  id={`evidence-${answer.retriever}-${citation.id}`}
                  tabIndex={-1}
                  aria-current={selected ? "true" : undefined}
                  onClick={onSelect ? () => onSelect(citation.id) : undefined}
                  className={cn(
                    "rounded-xl px-3.5 py-3 outline-none ring-1 transition-colors focus-visible:ring-2 focus-visible:ring-focus",
                    selected ? "bg-action-soft/60 ring-action/40" : "bg-surface ring-line",
                    onSelect && !selected && "cursor-pointer hover:ring-line-strong",
                  )}
                >
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-muted">
                    <span className={cn("inline-flex h-5 min-w-5 items-center justify-center rounded-md px-1 font-semibold tabular", selected ? "bg-action text-white" : "bg-sunken text-ink")}>
                      {number}
                    </span>
                    <span className="font-semibold text-ink">{citation.page}쪽</span>
                    {incident && (
                      <span className="inline-flex items-center gap-1">
                        <IncidentMarker incident={incident} decorative />
                        {incident.title}
                      </span>
                    )}
                    <span className="ml-auto text-ink-subtle">
                      {FOUND_BY_LABEL[citation.foundBy]}
                      {citation.rank !== undefined && ` · ${citation.rank}위`}
                    </span>
                  </div>
                  <blockquote className="mt-2 text-sm leading-6 text-ink">“{citation.excerpt}”</blockquote>
                  <Link
                    href={reportHref(citation)}
                    onClick={(event) => event.stopPropagation()}
                    className="mt-2 inline-flex items-center gap-0.5 text-xs font-semibold text-action hover:text-action-hover"
                  >
                    보고서에서 앞뒤 문맥 보기
                    <ArrowUpRight className="size-3.5" aria-hidden />
                  </Link>
                </li>
              );
            })}
          </ol>
        </li>
      ))}
    </ul>
  );
}

/**
 * 좁은 화면에서 근거를 여는 시트. Radix Dialog가 포커스 가두기와 Esc 닫기를 맡고,
 * 닫으면 근거를 연 버튼으로 포커스를 돌려준다.
 */
export function EvidenceDialog({
  answer,
  selectedCitationId,
  documents,
  incidents,
  returnFocusRef,
  onClose,
}: {
  answer: RetrievalAnswer | null;
  selectedCitationId: string | null;
  documents: Map<string, SourceDocument>;
  incidents: Map<string, Incident>;
  returnFocusRef: RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  return (
    <Dialog.Root open={answer !== null} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/30 data-[state=open]:animate-[overlay-in_180ms_ease-out] motion-reduce:animate-none" />
        <Dialog.Content
          onCloseAutoFocus={(event) => {
            const opener = returnFocusRef.current;
            if (!opener?.isConnected) return;
            event.preventDefault();
            // 바깥 영역의 비활성 처리가 풀린 다음 프레임에 포커스를 돌려준다.
            requestAnimationFrame(() => opener.focus());
          }}
          onOpenAutoFocus={(event) => {
            if (!answer || !selectedCitationId) return;
            const target = document.getElementById(`evidence-${answer.retriever}-${selectedCitationId}`);
            if (!target) return;
            event.preventDefault();
            const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            target.focus({ preventScroll: true });
            target.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" });
          }}
          className={cn(
            "fixed z-50 flex flex-col bg-surface shadow-[var(--shadow-float)] outline-none",
            "inset-x-0 bottom-0 h-[88dvh] rounded-t-3xl",
            "sm:inset-y-3 sm:left-auto sm:right-3 sm:h-auto sm:w-[34rem] sm:rounded-2xl sm:ring-1 sm:ring-line",
            "data-[state=open]:animate-[sheet-in-bottom_240ms_cubic-bezier(0.2,0.9,0.3,1)] sm:data-[state=open]:animate-[sheet-in-right_240ms_cubic-bezier(0.2,0.9,0.3,1)] motion-reduce:animate-none",
          )}
        >
          {answer && (
            <>
              <div className="mx-auto mt-2.5 h-1 w-10 rounded-full bg-line-strong sm:hidden" aria-hidden />
              <header className="flex items-start gap-3 border-b border-line px-5 pb-4 pt-4 sm:pt-5">
                <div className="min-w-0 flex-1">
                  <RetrieverBadge retriever={answer.retriever} size="sm" />
                  <Dialog.Title className="mt-2 text-lg font-bold tracking-[-0.02em]">
                    근거 <span className="tabular text-ink-subtle">{answer.citations.length}</span>
                  </Dialog.Title>
                  <Dialog.Description className="mt-0.5 text-xs text-ink-subtle">답변이 인용한 보고서 문단입니다.</Dialog.Description>
                </div>
                <Dialog.Close className="inline-flex size-9 shrink-0 items-center justify-center rounded-full text-ink-muted transition-colors hover:bg-sunken hover:text-ink" aria-label="근거 닫기">
                  <X className="size-5" aria-hidden />
                </Dialog.Close>
              </header>
              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-5">
                <EvidenceList answer={answer} selectedCitationId={selectedCitationId} documents={documents} incidents={incidents} />
              </div>
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
