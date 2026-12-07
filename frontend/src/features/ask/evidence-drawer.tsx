"use client";

import { X } from "lucide-react";
import { useEffect, useState } from "react";

import type { AskResponse, Evidence } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { formatDate } from "@/domain/labels";
import { SourceLink, chunkHref } from "@/features/knowledge/shared";

const KIND_NAME: Record<Evidence["kind"], string> = { report: "보고서", internal: "사내 문서", graph: "그래프" };
const KIND_TONE = { report: "outline", internal: "warning", graph: "accent" } as const;

/** 서랍에 띄울 근거: 어느 답(turn)의 몇 번 근거인지. selected가 바뀔 때마다 nonce를 올려 같은 번호도 다시 강조한다. */
export type EvidenceTarget = { turnId: number; question: string; response: AskResponse; selected: number | null; nonce: number };

function EvidenceList({ target }: { target: EvidenceTarget }) {
  const { response, turnId } = target;
  const cited = new Set(response.citations);
  const [onlyCited, setOnlyCited] = useState(cited.size > 0);
  // 서랍 안에서 고른 번호. 답에서 번호를 새로 누르면(nonce가 바뀌면) 그 번호가 이긴다.
  const [picked, setPicked] = useState<{ nonce: number; index: number } | null>(null);
  const selected = picked && picked.nonce === target.nonce ? picked.index : target.selected;
  const setSelected = (index: number) => setPicked({ nonce: target.nonce, index });
  // 인용하지 않은 번호를 골랐다면 전체를 보여야 그 근거가 보인다.
  const showAll = !onlyCited || (selected !== null && !cited.has(selected));
  const items = showAll ? response.evidence : response.evidence.filter((item) => cited.has(item.index));

  useEffect(() => {
    if (target.selected === null) return;
    const frame = requestAnimationFrame(() => {
      const element = document.getElementById(`ev-${turnId}-${target.selected}`);
      // scrollIntoView는 뒤 페이지까지 움직여서, 서랍의 스크롤 칸만 직접 옮긴다.
      const scroller = element?.closest<HTMLElement>("[data-evidence-scroll]");
      if (element && scroller) {
        const offset = element.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
        scroller.scrollTo({ top: scroller.scrollTop + offset - 12, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      }
      element?.focus({ preventScroll: true });
      element?.classList.remove("highlight-flash");
      void element?.offsetWidth;
      element?.classList.add("highlight-flash");
    });
    return () => cancelAnimationFrame(frame);
  }, [target.selected, target.nonce, turnId]);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 pt-3 text-xs text-ink-muted">
        <span className="tabular">인용 {cited.size} / 받은 근거 {response.evidence.length}</span>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={!showAll} disabled={selected !== null && !cited.has(selected)} onChange={(event) => setOnlyCited(event.target.checked)} />
          인용한 근거만
        </label>
      </div>
      <ol className="space-y-2 px-4 pb-6 pt-3">
        {items.length === 0 && <li className="text-sm text-ink-muted">{showAll ? "근거가 없습니다." : "인용한 근거가 없습니다."}</li>}
        {items.map((item) => {
          const active = selected === item.index;
          return (
            <li
              key={item.index}
              id={`ev-${turnId}-${item.index}`}
              tabIndex={-1}
              className={cn("scroll-mt-4 rounded-xl px-3.5 py-2.5 outline-none ring-1", active ? "bg-action-soft ring-action/40" : "bg-paper/50 ring-line")}
            >
              <button type="button" onClick={() => setSelected(item.index)} className="w-full text-left" aria-expanded={active}>
                <p className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className={cn("inline-flex h-5 min-w-5 items-center justify-center rounded px-1 font-semibold", cited.has(item.index) ? "bg-action text-white" : "bg-sunken text-ink-muted")}>{item.index}</span>
                  <Badge tone={KIND_TONE[item.kind]}>{KIND_NAME[item.kind]}</Badge>
                  <span className="min-w-0 flex-1 truncate font-medium text-ink">{item.title}</span>
                </p>
                <p className="mt-1 text-[0.6875rem] text-ink-subtle">
                  {item.kind === "internal" ? "작성" : item.kind === "report" ? "공개" : ""} {item.date ? formatDate(item.date) : ""}
                  {item.pages && ` · ${item.pages}`}
                  {item.section && ` · ${item.section}`}
                  {item.kind !== "graph" && ` · ${item.source_id}`}
                </p>
                <p className={cn("mt-1.5 whitespace-pre-wrap text-[0.8125rem] leading-6", !active && "line-clamp-3")}>{item.text}</p>
              </button>
              {item.kind === "report" && (
                <div className="mt-1 flex justify-end"><SourceLink href={chunkHref(item.source_id, item.chunk_id)}>보고서에서 보기</SourceLink></div>
              )}
            </li>
          );
        })}
      </ol>
    </>
  );
}

/**
 * 근거 서랍. 넓은 화면(xl)에서는 대화 오른쪽 칸, 중간 폭에서는 오른쪽에서 덮는 패널,
 * 좁은 화면(md 미만)에서는 아래에서 올라오는 시트.
 */
export function EvidenceDrawer({ target, onClose }: { target: EvidenceTarget; onClose: () => void }) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <>
      <div className="fixed inset-0 z-40 bg-ink/25 motion-safe:animate-[overlay-in_150ms_ease-out] xl:hidden" onClick={onClose} aria-hidden />
      <aside
        aria-label="근거"
        className={cn(
          "fixed inset-x-0 bottom-0 z-50 flex max-h-[78dvh] flex-col rounded-t-2xl bg-surface shadow-[var(--shadow-float)] ring-1 ring-line motion-safe:animate-[sheet-in-bottom_200ms_ease-out]",
          "md:inset-y-0 md:left-auto md:right-0 md:max-h-none md:w-[26rem] md:rounded-none md:motion-safe:animate-[sheet-in-right_200ms_ease-out]",
          "xl:sticky xl:inset-auto xl:top-6 xl:z-0 xl:max-h-[calc(100dvh-7rem)] xl:w-auto xl:rounded-2xl xl:shadow-[var(--shadow-card)]",
        )}
      >
        <div className="mx-auto mt-2 h-1 w-10 rounded-full bg-line-strong md:hidden" aria-hidden />
        <header className="flex items-start gap-3 border-b border-line px-4 py-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-base font-bold">근거</h2>
            <p className="truncate text-xs text-ink-subtle" title={target.question}>{target.question}</p>
          </div>
          <button type="button" onClick={onClose} className="inline-flex size-8 items-center justify-center rounded-lg text-ink-muted hover:bg-sunken hover:text-ink" aria-label="근거 닫기">
            <X className="size-4" aria-hidden />
          </button>
        </header>
        <div data-evidence-scroll className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
          <EvidenceList key={target.turnId} target={target} />
        </div>
      </aside>
    </>
  );
}
