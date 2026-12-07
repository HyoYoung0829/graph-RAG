"use client";

import { ArrowUp, CalendarDays, History, Loader2, Settings2, UserRound } from "lucide-react";
import { Popover } from "radix-ui";
import { forwardRef, useId, type ReactNode } from "react";

import type { Method } from "@/api/client";
import { cn } from "@/components/ui/cn";
import { asOfLabel, isPastAsOf, today } from "@/domain/labels";

export type AskDraft = {
  question: string;
  as_of: string;
  context: string;
  method: Method;
  verify: boolean;
};

function Chip({ icon, label, active, warn, children }: { icon: ReactNode; label: ReactNode; active?: boolean; warn?: boolean; children: ReactNode }) {
  return (
    <Popover.Root>
      <Popover.Trigger
        type="button"
        className={cn(
          "inline-flex h-7 max-w-[14rem] items-center gap-1.5 rounded-full px-2.5 text-xs font-medium ring-1 ring-inset transition-colors",
          warn ? "bg-unresolved-soft font-semibold text-unresolved ring-unresolved-line" : active ? "bg-action-soft text-action ring-action/25" : "text-ink-muted ring-line hover:bg-sunken hover:text-ink",
        )}
      >
        {icon}
        <span className="truncate">{label}</span>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          side="top"
          align="start"
          sideOffset={8}
          collisionPadding={12}
          className="z-50 w-[min(22rem,calc(100vw-1.5rem))] rounded-xl bg-surface p-3.5 text-sm shadow-[var(--shadow-float)] ring-1 ring-line outline-none"
        >
          {children}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/**
 * 대화 입력창. 백엔드 AskRequest의 칸을 그대로 받는다: 질문, 기준일, 사용자 상황, 방식, 검증기.
 * 기준일·상황·방식은 입력창 안의 작은 버튼(팝오버)으로 바꾼다. 앞 질문과 답은 작업 공간이 history로 붙인다.
 */
export const AskForm = forwardRef<HTMLTextAreaElement, {
  draft: AskDraft;
  onChange: (draft: AskDraft) => void;
  onSubmit: () => void;
  pending: boolean;
  inConversation: boolean;
  placeholder?: string;
}>(function AskForm({ draft, onChange, onSubmit, pending, inConversation, placeholder }, ref) {
  const id = useId();
  const set = <K extends keyof AskDraft>(key: K, value: AskDraft[K]) => onChange({ ...draft, [key]: value });
  const canSubmit = draft.question.trim().length > 0 && /^\d{4}-\d{2}-\d{2}$/.test(draft.as_of) && !pending;
  const methodLabel = draft.method === "vector" ? "문서 검색만" : "그래프 자동";

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (canSubmit) onSubmit();
      }}
      className="rounded-2xl border border-[#aeb8c9] bg-surface shadow-[var(--shadow-lift)] transition-shadow focus-within:border-action focus-within:ring-2 focus-within:ring-action/25"
    >
      <label htmlFor={`${id}-q`} className="sr-only">질문</label>
      <textarea
        ref={ref}
        id={`${id}-q`}
        value={draft.question}
        onChange={(event) => set("question", event.target.value)}
        onKeyDown={(event) => {
          // 한글 조합 중의 Enter는 글자를 확정하는 키라 보내지 않는다.
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            if (canSubmit) onSubmit();
          }
        }}
        rows={2}
        placeholder={placeholder ?? (inConversation ? "이어서 물어보세요 (예: 그중 화물열차는?)" : "철도사고 원인, 안전권고, 사내 조치에 대해 물어보세요")}
        className="block max-h-48 min-h-14 w-full resize-none rounded-t-2xl bg-transparent px-4 pt-3 text-[0.9375rem] leading-6 text-ink outline-none [field-sizing:content] placeholder:text-ink-subtle"
      />
      <div className="flex items-center gap-1.5 px-3 pb-2.5 pt-1">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
          <Chip
            icon={isPastAsOf(draft.as_of) ? <History className="size-3.5 shrink-0" aria-hidden /> : <CalendarDays className="size-3.5 shrink-0" aria-hidden />}
            label={<span className="tabular">{asOfLabel(draft.as_of)}</span>}
            warn={isPastAsOf(draft.as_of)}
          >
            <label className="block">
              <span className="text-xs font-semibold text-ink-muted">기준일</span>
              <input
                type="date"
                required
                value={draft.as_of}
                onChange={(event) => set("as_of", event.target.value)}
                className="mt-1 block h-9 w-full rounded-lg bg-paper px-3 tabular outline-none ring-1 ring-line focus:ring-line-strong"
              />
            </label>
            <p className="mt-2 text-xs leading-5 text-ink-subtle">이날까지 공개된 보고서와 작성된 사내 문서만 씁니다. 과거 날짜를 고르면 그 시점에 알 수 있었던 것만으로 답합니다. 대화 중에 바꾸면 새 대화로 시작합니다.</p>
            {draft.as_of !== today() && (
              <button type="button" onClick={() => set("as_of", today())} className="mt-1.5 text-xs font-semibold text-action hover:underline">오늘로 되돌리기</button>
            )}
          </Chip>
          <Chip
            icon={<UserRound className="size-3.5 shrink-0" aria-hidden />}
            label={draft.context ? `상황: ${draft.context}` : "상황"}
            active={Boolean(draft.context)}
          >
            <label className="block">
              <span className="text-xs font-semibold text-ink-muted">사용자 상황</span>
              <span className="ml-1 text-xs text-ink-subtle">(검색어와 답에 함께 씁니다)</span>
              <textarea
                value={draft.context}
                onChange={(event) => set("context", event.target.value)}
                rows={3}
                placeholder="예: 나는 서울교통공사 안전관리처 직원이다."
                className="mt-1 block w-full resize-none rounded-lg bg-paper px-3 py-2 text-[0.8125rem] leading-6 outline-none ring-1 ring-line focus:ring-line-strong"
              />
            </label>
            {draft.context && (
              <button type="button" onClick={() => set("context", "")} className="mt-1.5 text-xs text-ink-subtle hover:text-ink">상황 지우기</button>
            )}
          </Chip>
          <Chip
            icon={<Settings2 className="size-3.5 shrink-0" aria-hidden />}
            label={`${methodLabel}${draft.verify ? " · 검증기" : ""}`}
            active={draft.method !== "graph_auto" || draft.verify}
          >
            <fieldset>
              <legend className="text-xs font-semibold text-ink-muted">방식</legend>
              <label className="mt-1 flex items-center gap-2 text-[0.8125rem]">
                <input type="radio" name={`${id}-m`} checked={draft.method === "graph_auto"} onChange={() => set("method", "graph_auto")} />
                그래프 자동 라우팅
              </label>
              <label className="flex items-center gap-2 text-[0.8125rem]">
                <input type="radio" name={`${id}-m`} checked={draft.method === "vector"} onChange={() => set("method", "vector")} />
                문서 검색만 (비교용)
              </label>
            </fieldset>
            <label className="mt-3 flex items-start gap-2 text-[0.8125rem]">
              <input type="checkbox" checked={draft.verify} onChange={(event) => set("verify", event.target.checked)} className="mt-1" />
              <span>검증기 붙이기 <span className="block text-xs text-ink-subtle">평가에서 점수를 올리지 못해 기본은 끔. 시간이 두 배쯤 걸립니다.</span></span>
            </label>
          </Chip>
        </div>
        <span className="hidden shrink-0 text-[0.6875rem] text-ink-subtle md:inline">Enter 보내기 · Shift+Enter 줄바꿈</span>
        <button
          type="submit"
          disabled={!canSubmit}
          aria-label={inConversation ? "이어서 묻기" : "질문하기"}
          className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-white transition-colors hover:bg-primary-hover disabled:opacity-40"
        >
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ArrowUp className="size-4" aria-hidden />}
        </button>
      </div>
    </form>
  );
});
