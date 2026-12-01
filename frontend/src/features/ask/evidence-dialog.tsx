"use client";

import { ArrowUpRight, FileText, X } from "lucide-react";
import Link from "next/link";
import { Dialog } from "radix-ui";
import type { RefObject } from "react";

import { IncidentMarker } from "@/components/ui/incident-marker";
import { cn } from "@/components/ui/cn";
import { RETRIEVER_LABEL, formatDate } from "@/domain/labels";
import type { Citation, Incident, RetrievalAnswer, SourceDocument } from "@/domain/types";

import { RetrieverBadge } from "./retriever-badge";

const FOUND_BY_LABEL: Record<Citation["foundBy"], string> = {
  text_search: "원문 검색",
  graph_path: "관계 경로",
  aggregation: "사건 집계",
};

export function documentHref(citation: Pick<Citation, "documentId" | "page" | "paragraphId">) {
  return `/documents/${citation.documentId}?page=${citation.page}&p=${citation.paragraphId}`;
}

/**
 * 한 답변의 근거 원문 목록. 특정 근거를 선택해 열면 그 항목으로 스크롤하고 강조한다.
 * Radix Dialog가 포커스 가두기, Esc 닫기, 닫은 뒤 원래 버튼으로 포커스 복귀를 맡는다.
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
  /** 닫은 뒤 포커스를 돌려줄 요소(근거를 연 버튼) */
  returnFocusRef: RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  // 같은 문서의 근거를 묶되, 답변에 처음 등장한 순서를 유지한다.
  const groups: { document: SourceDocument | undefined; documentId: string; citations: { citation: Citation; number: number }[] }[] = [];
  answer?.citations.forEach((citation, index) => {
    const group = groups.find((item) => item.documentId === citation.documentId);
    const entry = { citation, number: index + 1 };
    if (group) group.citations.push(entry);
    else groups.push({ documentId: citation.documentId, document: documents.get(citation.documentId), citations: [entry] });
  });

  return (
    <Dialog.Root open={answer !== null} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/30 backdrop-blur-[2px] data-[state=open]:animate-[overlay-in_180ms_ease-out] motion-reduce:animate-none" />
        <Dialog.Content
          onCloseAutoFocus={(event) => {
            const opener = returnFocusRef.current;
            if (!opener?.isConnected) return;
            event.preventDefault();
            // 바깥 영역의 비활성 처리가 풀린 다음 프레임에 포커스를 돌려준다.
            requestAnimationFrame(() => opener.focus());
          }}
          onOpenAutoFocus={(event) => {
            const target = selectedCitationId ? document.getElementById(`evidence-${selectedCitationId}`) : null;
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
                    근거 원문 <span className="tabular text-ink-subtle">{answer.citations.length}</span>
                  </Dialog.Title>
                  <Dialog.Description className="mt-0.5 text-xs text-ink-subtle">
                    {RETRIEVER_LABEL[answer.retriever]} 답변이 인용한 문서 {groups.length}건 · 발췌문은 예시 문서의 해당 문단입니다.
                  </Dialog.Description>
                </div>
                <Dialog.Close
                  className="inline-flex size-9 shrink-0 items-center justify-center rounded-full text-ink-muted transition-colors hover:bg-sunken hover:text-ink"
                  aria-label="근거 닫기"
                >
                  <X className="size-5" aria-hidden />
                </Dialog.Close>
              </header>

              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-5">
                <ul className="space-y-6">
                  {groups.map((group) => (
                    <li key={group.documentId}>
                      <div className="flex items-start gap-3">
                        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-sunken text-ink-muted ring-1 ring-inset ring-line">
                          <FileText className="size-4" aria-hidden />
                        </span>
                        <div className="min-w-0">
                          <h3 className="text-sm font-semibold leading-snug">{group.document?.title ?? group.documentId}</h3>
                          {group.document && (
                            <p className="mt-0.5 text-xs text-ink-subtle">
                              {group.document.reportNumber}
                              <span className="mx-1" aria-hidden>·</span>
                              {group.document.kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"}
                              <span className="mx-1" aria-hidden>·</span>
                              <span className="tabular">{formatDate(group.document.publishedAt)} 공개</span>
                            </p>
                          )}
                        </div>
                      </div>
                      <ol className="mt-3 space-y-2.5 border-l border-line pl-4 sm:ml-[1.125rem]">
                        {group.citations.map(({ citation, number }) => {
                          const incident = citation.incidentId ? incidents.get(citation.incidentId) : undefined;
                          const selected = citation.id === selectedCitationId;
                          return (
                            <li
                              key={citation.id}
                              id={`evidence-${citation.id}`}
                              tabIndex={-1}
                              aria-current={selected ? "true" : undefined}
                              className={cn(
                                "rounded-xl border px-4 py-3 outline-none transition-colors focus-visible:ring-2 focus-visible:ring-focus",
                                selected ? "border-action/40 bg-action-soft/60 ring-1 ring-action/30" : "border-line bg-surface",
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
                                href={documentHref(citation)}
                                className="mt-2 inline-flex items-center gap-0.5 text-xs font-semibold text-action hover:text-action-hover"
                              >
                                문서에서 앞뒤 문맥 보기
                                <ArrowUpRight className="size-3.5" aria-hidden />
                              </Link>
                            </li>
                          );
                        })}
                      </ol>
                    </li>
                  ))}
                </ul>
              </div>
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
