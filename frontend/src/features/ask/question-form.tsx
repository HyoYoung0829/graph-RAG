"use client";

import { ArrowUp, ChevronDown, CornerDownLeft, Library, Sparkles } from "lucide-react";
import Link from "next/link";
import { useId, useState, type FormEvent, type KeyboardEvent } from "react";

import { SegmentedControl } from "@/components/ui/segmented-control";
import { cn } from "@/components/ui/cn";
import { isSampleData } from "@/data-access";
import { QUESTION_TYPE_LABEL, formatDate } from "@/domain/labels";
import type { CorpusSnapshot, ExampleQuestion } from "@/domain/types";

export function QuestionForm({
  initialText,
  activeQuestionId,
  questions,
  snapshots,
  snapshotId,
  onAsk,
  onSnapshotChange,
}: {
  initialText: string;
  activeQuestionId: string | null;
  questions: ExampleQuestion[];
  snapshots: CorpusSnapshot[];
  snapshotId: string;
  onAsk: (text: string) => void;
  onSnapshotChange: (snapshotId: string) => void;
}) {
  const textareaId = useId();
  const hintId = useId();
  const examplesListId = useId();
  const [draft, setDraft] = useState(initialText);
  const [syncedText, setSyncedText] = useState(initialText);
  const [showEmptyError, setShowEmptyError] = useState(false);
  // 좁은 화면에서 답변을 보고 있을 때는 예시 목록을 접어 답변까지의 거리를 줄인다.
  const [examplesExpanded, setExamplesExpanded] = useState(false);
  const hasQuestion = initialText !== "";
  const snapshot = snapshots.find((item) => item.id === snapshotId) ?? snapshots[0];

  // 주소의 질문이 바뀌면(예시 선택, 뒤로 가기) 입력창도 따라간다.
  if (syncedText !== initialText) {
    setSyncedText(initialText);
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

  return (
    <section aria-labelledby="ask-heading" className="relative isolate -mx-4 -mt-6 overflow-hidden px-4 pb-10 pt-8 sm:-mx-6 sm:px-6 lg:-mx-10 lg:-mt-10 lg:px-10 lg:pb-12 lg:pt-14">
      <div className="hero-backdrop absolute inset-0 -z-10" aria-hidden />
      <div className="grid-lines absolute inset-0 -z-10" aria-hidden />

      <div className="mx-auto max-w-3xl text-center">
        <p className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface/80 px-3 py-1 text-xs font-medium text-ink-muted shadow-[var(--shadow-card)] backdrop-blur">
          <Sparkles className="size-3.5 text-graph" aria-hidden />
          하이브리드 검색 vs GraphRAG · 같은 자료, 같은 근거 분량
        </p>
        <h1 id="ask-heading" className="mt-4 text-balance text-[1.75rem] font-bold leading-[1.2] tracking-[-0.035em] sm:text-4xl">
          조사보고서에 묻고,{" "}
          <span className="bg-gradient-to-r from-baseline to-graph bg-clip-text text-transparent">두 검색의 근거</span>를 나란히 봅니다
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-pretty text-[0.9375rem] leading-7 text-ink-muted">
          철도사고의 원인·안전권고·반복 유형을 한국어로 묻고, 각 주장이 어느 보고서 몇 쪽에서 왔는지 확인하세요.
        </p>
      </div>

      <form onSubmit={submit} noValidate className="mx-auto mt-7 max-w-3xl">
        <div
          className={cn(
            "rounded-2xl bg-surface shadow-[var(--shadow-float)] ring-1 transition-shadow focus-within:ring-2",
            showEmptyError ? "ring-danger focus-within:ring-danger" : "ring-line focus-within:ring-action/60",
          )}
        >
          <label htmlFor={textareaId} className="sr-only">질문</label>
          <textarea
            id={textareaId}
            value={draft}
            onChange={(event) => {
              setDraft(event.target.value);
              if (showEmptyError && event.target.value.trim()) setShowEmptyError(false);
            }}
            onKeyDown={handleKeyDown}
            rows={2}
            placeholder="예: 가람역 탈선 사고의 원인과 안전권고는?"
            aria-describedby={hintId}
            aria-invalid={showEmptyError || undefined}
            className="block min-h-[4.5rem] w-full resize-none rounded-t-2xl bg-transparent px-5 pb-2 pt-4 text-base leading-7 outline-none placeholder:text-ink-subtle/80"
          />
          <div className="flex flex-wrap items-end justify-between gap-3 border-t border-line/70 px-3 py-2.5 sm:px-4">
            <SegmentedControl
              legend="자료 기준 시점"
              size="sm"
              value={snapshotId}
              onChange={onSnapshotChange}
              options={snapshots.map((item, index) => ({ value: item.id, label: `${index + 1}. ${item.label}` }))}
            />
            <div className="ml-auto flex items-center gap-3">
              <p id={hintId} className={cn("hidden items-center gap-1 text-xs sm:flex", showEmptyError ? "text-danger" : "text-ink-subtle")}>
                {showEmptyError ? "질문을 입력하거나 예시를 고르세요" : (<><CornerDownLeft className="size-3.5" aria-hidden />Enter로 검색</>)}
              </p>
              <button
                type="submit"
                className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-primary px-4 text-sm font-semibold text-white shadow-[0_1px_2px_rgb(0_0_0/0.2)] transition-colors hover:bg-primary-hover"
              >
                검색
                <ArrowUp className="size-4" aria-hidden />
              </button>
            </div>
          </div>
        </div>
        {showEmptyError && <p className="mt-2 text-center text-xs text-danger sm:hidden">질문을 입력하거나 예시를 고르세요.</p>}
        {snapshot && (
          <p className="mt-2.5 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-xs text-ink-subtle">
            <span className="tabular">{formatDate(snapshot.asOf)} 기준 · {snapshot.description}</span>
            <Link href={`/documents?at=${snapshotId}`} className="inline-flex items-center gap-1 font-medium text-action hover:text-action-hover">
              <Library className="size-3.5" aria-hidden />
              수집 문서 보기
            </Link>
          </p>
        )}
      </form>

      <div className="mx-auto mt-8 max-w-4xl">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-xs font-semibold uppercase tracking-[0.08em] text-ink-subtle">예시 질문</h2>
          {hasQuestion && (
            <button
              type="button"
              onClick={() => setExamplesExpanded((value) => !value)}
              aria-expanded={examplesExpanded}
              aria-controls={examplesListId}
              className="inline-flex h-8 items-center gap-1 rounded-lg px-2 text-[0.8125rem] font-medium text-ink-muted hover:bg-surface hover:text-ink lg:hidden"
            >
              {examplesExpanded ? "접기" : `${questions.length}개 펼치기`}
              <ChevronDown className={cn("size-4 transition-transform motion-reduce:transition-none", examplesExpanded && "rotate-180")} aria-hidden />
            </button>
          )}
        </div>
        <div id={examplesListId} className={cn(hasQuestion && !examplesExpanded && "max-lg:hidden")}>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {questions.map((question) => {
              const active = question.id === activeQuestionId;
              return (
                <li key={question.id}>
                  <button
                    type="button"
                    onClick={() => onAsk(question.text)}
                    aria-pressed={active}
                    className={cn(
                      "group flex h-full w-full flex-col items-start gap-1.5 rounded-xl border bg-surface/90 px-3.5 py-3 text-left shadow-[var(--shadow-card)] backdrop-blur transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:shadow-[var(--shadow-lift)] motion-reduce:hover:translate-y-0",
                      active ? "border-action ring-1 ring-action" : "border-line hover:border-line-strong",
                    )}
                  >
                    <span className={cn("rounded-md px-1.5 py-0.5 text-[0.6875rem] font-semibold", active ? "bg-action text-white" : "bg-sunken text-ink-muted")}>
                      {QUESTION_TYPE_LABEL[question.type]}
                    </span>
                    <span className="text-sm font-medium leading-snug text-ink">{question.text}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          {isSampleData && (
            <p className="mt-3 text-center text-xs leading-5 text-ink-subtle">
              예시 데이터 모드에서는 답변을 생성하지 않고, 위 {questions.length}개 질문(같은 핵심어를 담은 입력 포함)에만 준비한 답변을 보여줍니다.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
