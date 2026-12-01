"use client";

import { ArrowDownRight, ArrowRight, ArrowUpRight, ChevronDown, Equal } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { SegmentedControl } from "@/components/ui/segmented-control";
import { cn } from "@/components/ui/cn";
import { caseChange, type CaseChange } from "@/domain/evaluation-summary";
import { FAILURE_STAGE_LABEL, QUESTION_TYPE_LABEL, QUESTION_TYPE_ORDER, RETRIEVER_LABEL, formatCost, formatLatency } from "@/domain/labels";
import type { EvaluationCase, QuestionType, RetrieverKind } from "@/domain/types";

import { VerdictChip } from "./verdict-chip";

const CHANGE_META: Record<CaseChange, { label: string; icon: typeof ArrowUpRight; className: string }> = {
  improved: { label: "개선", icon: ArrowUpRight, className: "border-supported/30 bg-supported-soft text-supported" },
  regressed: { label: "퇴보", icon: ArrowDownRight, className: "border-danger/30 bg-danger-soft text-danger" },
  same: { label: "변화 없음", icon: Equal, className: "border-line bg-sunken/60 text-ink-muted" },
};

const RETRIEVERS: RetrieverKind[] = ["baseline", "graphrag"];

function CaseRow({ item, snapshotId }: { item: EvaluationCase; snapshotId: string }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const change = caseChange(item);
  const meta = CHANGE_META[change];
  const Icon = meta.icon;

  return (
    <li className="border-b border-line last:border-b-0">
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((value) => !value)}
          className="grid w-full grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-2 px-4 py-3 text-left hover:bg-paper/60 sm:px-5 md:grid-cols-[5.5rem_minmax(0,1fr)_10.5rem_10.5rem_1.25rem] md:items-center"
        >
          <span className={cn("inline-flex w-fit items-center gap-1 rounded border px-1.5 py-0.5 text-xs font-semibold max-md:col-start-2 max-md:row-start-1", meta.className)}>
            <Icon className="size-3.5" aria-hidden />
            {meta.label}
          </span>
          <span className="min-w-0 max-md:col-start-1 max-md:row-start-1">
            <span className="block text-[0.9375rem] font-medium leading-snug">{item.question}</span>
            <span className="mt-0.5 block text-xs text-ink-subtle">
              {QUESTION_TYPE_LABEL[item.type]}{!item.answerable && " · 자료로 답할 수 없는 질문"}
            </span>
          </span>
          {RETRIEVERS.map((retriever) => (
            <span key={retriever} className="flex items-center gap-1.5 max-md:col-span-2">
              <span className="w-[4.25rem] shrink-0 text-xs text-ink-subtle md:sr-only">{RETRIEVER_LABEL[retriever]}</span>
              <VerdictChip verdict={item.results[retriever].verdict} />
            </span>
          ))}
          <ChevronDown className={cn("size-4 text-ink-subtle transition-transform max-md:hidden motion-reduce:transition-none", open && "rotate-180")} aria-hidden />
        </button>
      </h3>
      <div id={panelId} hidden={!open} className="border-t border-dashed border-line bg-paper/40 px-4 py-4 sm:px-5">
        <div className="grid gap-3 md:grid-cols-2">
          {RETRIEVERS.map((retriever) => {
            const result = item.results[retriever];
            return (
              <div key={retriever} className="rounded-xl bg-surface px-4 py-3.5 shadow-[var(--shadow-card)] ring-1 ring-line">
                <p className="flex items-center gap-2 text-sm font-semibold">
                  <span className={cn("h-3.5 w-1 rounded-full", retriever === "baseline" ? "bg-baseline" : "bg-graph")} aria-hidden />
                  {RETRIEVER_LABEL[retriever]}
                </p>
                <div className="mt-1.5"><VerdictChip verdict={result.verdict} /></div>
                {result.failureStage && (
                  <p className="mt-1 text-xs text-ink-muted">실패 단계: <span className="font-semibold text-ink">{FAILURE_STAGE_LABEL[result.failureStage]}</span></p>
                )}
                <p className="mt-1.5 text-[0.8125rem] leading-5 text-ink-muted">{result.note}</p>
                <p className="mt-2 tabular text-xs text-ink-subtle">지연 {formatLatency(result.latencyMs)} · 비용 {formatCost(result.costUsd)}</p>
              </div>
            );
          })}
        </div>
        {item.exampleQuestionId ? (
          <Link
            href={`/?q=${encodeURIComponent(item.question)}&at=${snapshotId}`}
            className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-action underline underline-offset-2 hover:text-action-hover"
          >
            질문 화면에서 두 답변과 근거 보기
            <ArrowRight className="size-4" aria-hidden />
          </Link>
        ) : (
          <p className="mt-3 text-xs text-ink-subtle">이 사례는 예시 답변을 준비하지 않아 판정만 표시합니다.</p>
        )}
      </div>
    </li>
  );
}

type ChangeFilter = "all" | CaseChange;

export function CaseList({ cases, snapshotId }: { cases: EvaluationCase[]; snapshotId: string }) {
  const [changeFilter, setChangeFilter] = useState<ChangeFilter>("all");
  const [typeFilter, setTypeFilter] = useState<QuestionType | "all">("all");
  const typeSelectId = useId();

  const counts = { improved: 0, regressed: 0, same: 0 };
  cases.forEach((item) => { counts[caseChange(item)] += 1; });

  const filtered = cases.filter(
    (item) => (changeFilter === "all" || caseChange(item) === changeFilter) && (typeFilter === "all" || item.type === typeFilter),
  );

  return (
    <section aria-labelledby="cases-heading" className="rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="border-b border-line px-4 py-3 sm:px-5">
        <h2 id="cases-heading" className="text-base font-semibold">질문별 개선·퇴보 사례</h2>
        <p className="mt-0.5 text-[0.8125rem] text-ink-muted">기준선 대비 GraphRAG의 성공 여부가 바뀐 질문만 개선·퇴보로 셉니다. 행을 열면 실패 단계와 판정 이유를 볼 수 있습니다.</p>
        <div className="mt-3 flex flex-wrap items-end gap-x-5 gap-y-3">
          <SegmentedControl
            legend="변화"
            size="sm"
            value={changeFilter}
            onChange={setChangeFilter}
            options={[
              { value: "all", label: `전체 ${cases.length}` },
              { value: "improved", label: `개선 ${counts.improved}` },
              { value: "regressed", label: `퇴보 ${counts.regressed}` },
              { value: "same", label: `변화 없음 ${counts.same}` },
            ]}
          />
          <div>
            <label htmlFor={typeSelectId} className="mb-1.5 block text-xs font-medium text-ink-muted">질문 유형</label>
            <select
              id={typeSelectId}
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value as QuestionType | "all")}
              className="h-10 rounded-md border border-line-strong bg-surface px-2.5 text-sm"
            >
              <option value="all">전체 유형</option>
              {QUESTION_TYPE_ORDER.map((type) => <option key={type} value={type}>{QUESTION_TYPE_LABEL[type]}</option>)}
            </select>
          </div>
        </div>
      </div>

      <div className="hidden grid-cols-[5.5rem_minmax(0,1fr)_10.5rem_10.5rem_1.25rem] gap-x-3 border-b border-line bg-sunken/40 px-5 py-2 text-xs font-medium text-ink-muted md:grid" aria-hidden>
        <span>변화</span>
        <span>질문</span>
        <span>{RETRIEVER_LABEL.baseline}</span>
        <span>{RETRIEVER_LABEL.graphrag}</span>
        <span />
      </div>

      <p role="status" className="sr-only">{filtered.length}개 사례</p>
      {filtered.length === 0 ? (
        <div className="px-5 py-8 text-center text-sm text-ink-muted">
          조건에 맞는 사례가 없습니다.
          <button
            type="button"
            onClick={() => { setChangeFilter("all"); setTypeFilter("all"); }}
            className="ml-2 font-medium text-action underline underline-offset-2"
          >
            필터 초기화
          </button>
        </div>
      ) : (
        <ul>
          {filtered.map((item) => <CaseRow key={item.id} item={item} snapshotId={snapshotId} />)}
        </ul>
      )}
    </section>
  );
}
