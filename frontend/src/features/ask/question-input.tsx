"use client";

import { ArrowUp, CalendarDays, ChevronDown, CornerDownLeft } from "lucide-react";
import { useId, useState, type FormEvent, type KeyboardEvent } from "react";


import { cn } from "@/components/ui/cn";
import { formatDate } from "@/domain/labels";
import type { CorpusSnapshot } from "@/domain/types";

/** 질문 입력과 자료 기준일 선택. 첫 화면에서는 크게, 답변 위에서는 한 줄로 보여준다. */
export function QuestionInput({
  initialText,
  snapshots,
  snapshotId,
  onAsk,
  onSnapshotChange,
  compact = false,
}: {
  initialText: string;
  snapshots: CorpusSnapshot[];
  snapshotId: string;
  onAsk: (text: string) => void;
  onSnapshotChange: (snapshotId: string) => void;
  compact?: boolean;
}) {
  const inputId = useId();
  const hintId = useId();
  const [draft, setDraft] = useState(initialText);
  const [synced, setSynced] = useState(initialText);
  const [showEmptyError, setShowEmptyError] = useState(false);
  if (synced !== initialText) {
    setSynced(initialText);
    setDraft(initialText);
  }

  function submit(event?: FormEvent) {
    event?.preventDefault();
    const text = draft.trim();
    if (!text) {
      setShowEmptyError(true);
      return;
    }
    setShowEmptyError(false);
    onAsk(text);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  // 최신을 먼저 보여준다.
  const options = [...snapshots].reverse().map((item) => ({
    value: item.id,
    label: item.label === "최신" ? `최신 (${formatDate(item.asOf)})` : item.label,
  }));

  return (
    <form onSubmit={submit} noValidate>
      <div
        className={cn(
          "overflow-hidden rounded-2xl border border-[#aeb8c9] bg-surface transition-shadow focus-within:ring-2",
          compact ? "shadow-[var(--shadow-card)]" : "shadow-[var(--shadow-lift)]",
          showEmptyError ? "border-danger focus-within:ring-danger" : "focus-within:border-action focus-within:ring-action/25",
        )}
      >
        <label htmlFor={inputId} className="sr-only">질문</label>
        <textarea
          id={inputId}
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value);
            if (showEmptyError && event.target.value.trim()) setShowEmptyError(false);
          }}
          onKeyDown={handleKeyDown}
          rows={compact ? 1 : 3}
          placeholder="예: 가람역 탈선 사고의 원인과 안전권고는?"
          aria-describedby={hintId}
          aria-invalid={showEmptyError || undefined}
          className={cn(
            "block w-full resize-none rounded-t-2xl bg-transparent px-4 text-ink outline-none placeholder:text-ink-subtle",
            compact ? "min-h-11 pt-3 text-[0.9375rem] leading-6" : "min-h-[6.5rem] pt-4 text-base leading-7",
          )}
        />
        <div className="flex flex-wrap items-end justify-between gap-3 px-4 pb-3 pt-2">
          <label className="date-choice"><CalendarDays size={15} aria-hidden />
            <span className="sr-only">자료 기준일</span>
            <select value={snapshotId} onChange={event => onSnapshotChange(event.target.value)}>
              {options.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select><ChevronDown size={13} aria-hidden /></label>
          <div className="ml-auto flex items-center gap-3">
            <p id={hintId} className={cn("hidden items-center gap-1 text-xs sm:flex", showEmptyError ? "text-danger" : "text-ink-subtle")}>
              {showEmptyError ? "질문을 입력하세요" : (<><CornerDownLeft className="size-3.5" aria-hidden />Enter로 질문</>)}
            </p>
            <button type="submit" className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-primary px-4 text-sm font-semibold text-white transition-colors hover:bg-primary-hover">
              질문하기
              <ArrowUp className="size-4" aria-hidden />
            </button>
          </div>
        </div>
      </div>
      {showEmptyError && <p className="mt-2 text-xs text-danger sm:hidden">질문을 입력하세요.</p>}
    </form>
  );
}
