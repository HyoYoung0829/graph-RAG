"use client";

import { ArrowUp, Loader2 } from "lucide-react";
import { useId, useState } from "react";

import type { Method } from "@/api/client";
import { cn } from "@/components/ui/cn";

export type AskDraft = {
  question: string;
  as_of: string;
  context: string;
  method: Method;
  verify: boolean;
};

/**
 * 질문 입력. 백엔드 AskRequest의 칸을 그대로 받는다: 질문, 기준일, 사용자 상황, 방식, 검증기.
 * 대화 중에는 앞 질문과 답이 history로 함께 간다(작업 공간이 붙인다).
 */
export function AskForm({
  draft,
  onChange,
  onSubmit,
  pending,
  inConversation,
  compact = false,
}: {
  draft: AskDraft;
  onChange: (draft: AskDraft) => void;
  onSubmit: () => void;
  pending: boolean;
  inConversation: boolean;
  compact?: boolean;
}) {
  const id = useId();
  const [showOptions, setShowOptions] = useState(false);
  const set = <K extends keyof AskDraft>(key: K, value: AskDraft[K]) => onChange({ ...draft, [key]: value });
  const canSubmit = draft.question.trim().length > 0 && /^\d{4}-\d{2}-\d{2}$/.test(draft.as_of) && !pending;

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (canSubmit) onSubmit();
      }}
      className="rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line focus-within:ring-line-strong"
    >
      <label htmlFor={`${id}-q`} className="sr-only">질문</label>
      <textarea
        id={`${id}-q`}
        value={draft.question}
        onChange={(event) => set("question", event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            if (canSubmit) onSubmit();
          }
        }}
        rows={compact ? 2 : 3}
        placeholder={inConversation ? "이어서 묻거나, 되물은 내용에 답하세요" : "예: 2024년에 우리 회사가 받은 안전권고 중 아직 점검 전인 것은?"}
        className="block w-full resize-none rounded-t-2xl bg-transparent px-4 pt-3.5 text-[0.9375rem] leading-7 outline-none placeholder:text-ink-subtle"
      />
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-3 py-2">
        <label className="flex h-8 items-center gap-1.5 rounded-lg px-2 text-[0.8125rem] ring-1 ring-line" title="이날까지 공개된 보고서와 작성된 사내 문서만 씁니다">
          <span className="text-ink-subtle">기준일</span>
          <input type="date" required value={draft.as_of} onChange={(event) => set("as_of", event.target.value)} className="bg-transparent tabular outline-none" />
        </label>
        <button
          type="button"
          onClick={() => setShowOptions((value) => !value)}
          aria-expanded={showOptions}
          className={cn("h-8 rounded-lg px-2.5 text-[0.8125rem] font-medium ring-1 ring-line hover:bg-sunken", (draft.context || draft.method !== "graph_auto" || draft.verify) && "text-action")}
        >
          상황·방식{draft.context || draft.method !== "graph_auto" || draft.verify ? " (설정됨)" : ""}
        </button>
        <span className="ml-auto text-xs text-ink-subtle">{pending ? "답을 만드는 중" : "Enter로 보내기 · Shift+Enter 줄바꿈"}</span>
        <button
          type="submit"
          disabled={!canSubmit}
          aria-label="질문 보내기"
          className="inline-flex size-9 items-center justify-center rounded-full bg-primary text-white transition-opacity disabled:opacity-35"
        >
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ArrowUp className="size-4" aria-hidden />}
        </button>
      </div>
      {showOptions && (
        <div className="grid gap-3 border-t border-line px-4 py-3 text-sm sm:grid-cols-[minmax(0,1fr)_14rem]">
          <label className="block">
            <span className="text-xs font-semibold text-ink-muted">사용자 상황</span>
            <span className="ml-1 text-xs text-ink-subtle">(검색어와 답에 함께 씁니다)</span>
            <textarea
              value={draft.context}
              onChange={(event) => set("context", event.target.value)}
              rows={2}
              placeholder="예: 나는 서울교통공사 안전관리처 직원이다."
              className="mt-1 block w-full resize-none rounded-lg bg-paper px-3 py-2 text-[0.8125rem] leading-6 outline-none ring-1 ring-line focus:ring-line-strong"
            />
          </label>
          <div className="space-y-2">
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
            <label className="flex items-start gap-2 text-[0.8125rem]">
              <input type="checkbox" checked={draft.verify} onChange={(event) => set("verify", event.target.checked)} className="mt-1" />
              <span>검증기 붙이기 <span className="block text-xs text-ink-subtle">평가에서 점수를 올리지 못해 기본은 끔. 시간이 두 배쯤 걸립니다.</span></span>
            </label>
          </div>
        </div>
      )}
    </form>
  );
}
