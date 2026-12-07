"use client";

import { CheckCircle2, CircleDashed, HelpCircle } from "lucide-react";
import { useId } from "react";

import type { Claim, ClaimTag, Pending } from "@/api/client";
import { cn } from "@/components/ui/cn";

const TAG_TONE: Record<ClaimTag["kind"], string> = {
  updated: "bg-updated-soft text-updated ring-updated/20",
  interim: "bg-unresolved-soft text-unresolved ring-unresolved/25",
  followup: "bg-new-soft text-new ring-new/20",
};

/** 문장 표시. 마우스를 올리거나 키보드로 가면 뜻 설명이 보인다. */
export function TagBadge({ tag }: { tag: ClaimTag }) {
  const id = useId();
  return (
    <span className="group/tag relative inline-flex">
      <span
        tabIndex={0}
        aria-describedby={id}
        className={cn("inline-flex cursor-help items-center gap-1 rounded-full px-2 py-0.5 text-[0.6875rem] font-semibold ring-1 ring-inset outline-none focus-visible:ring-2", TAG_TONE[tag.kind])}
      >
        {tag.label}
        <HelpCircle className="size-3" aria-hidden />
      </span>
      <span
        id={id}
        role="tooltip"
        className="pointer-events-none invisible absolute left-0 top-full z-20 mt-1.5 w-72 rounded-lg bg-ink px-3 py-2 text-xs font-normal leading-5 text-white opacity-0 shadow-lg transition-opacity group-hover/tag:visible group-hover/tag:opacity-100 group-focus-within/tag:visible group-focus-within/tag:opacity-100 motion-reduce:transition-none"
      >
        {tag.detail}
      </span>
    </span>
  );
}

function CiteButton({ n, onCite }: { n: number; onCite: (n: number) => void }) {
  return (
    <button
      type="button"
      onClick={() => onCite(n)}
      className="ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded bg-action-soft px-1 align-text-top text-[0.6875rem] font-semibold text-action ring-1 ring-inset ring-action/20 hover:bg-action hover:text-white"
      aria-label={`근거 ${n} 보기`}
    >
      {n}
    </button>
  );
}

/** 답을 문장 단위로. 문장마다 근거 번호와 표시(갱신, 중간보고서 기준, 새로 확인)를 붙인다. */
export function ClaimList({ claims, onCite }: { claims: Claim[]; onCite: (n: number) => void }) {
  return (
    <ol className="space-y-1.5" aria-label="답 문장">
      {claims.map((claim, i) => {
        const backed = claim.citations.length > 0;
        return (
          <li key={i} className={cn("flex gap-2.5 rounded-xl px-3 py-2", i === 0 ? "bg-paper ring-1 ring-line" : "")}>
            {backed ? (
              <CheckCircle2 className="mt-1.5 size-4 shrink-0 text-supported" aria-label="근거 있음" />
            ) : (
              <CircleDashed className="mt-1.5 size-4 shrink-0 text-ink-subtle" aria-label="근거 번호 없음" />
            )}
            <div className="min-w-0 flex-1">
              <p className={cn("leading-7", i === 0 ? "text-[1.0625rem] font-medium tracking-[-0.01em]" : "text-[0.9375rem]")}>
                {claim.text}
                <span className="whitespace-nowrap">
                  {claim.citations.map((n) => <CiteButton key={n} n={n} onCite={onCite} />)}
                </span>
                {!backed && <span className="ml-1.5 text-xs text-ink-subtle">(근거 번호 없음)</span>}
              </p>
              {claim.tags.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {claim.tags.map((tag) => <TagBadge key={tag.kind} tag={tag} />)}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** 근거로 단정할 수 없어 답에서 뗀 내용. 왜 안 되는지와 확인하려면 무엇이 필요한지를 함께 보인다. */
export function PendingList({ items }: { items: Pending[] }) {
  // 대화에 답이 여러 개라 제목 id가 겹치지 않게 한다.
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="rounded-xl bg-unresolved-soft/70 px-4 py-3.5 ring-1 ring-inset ring-unresolved-line">
      <h3 id={titleId} className="flex items-center gap-1.5 text-sm font-semibold text-unresolved">
        <CircleDashed className="size-4" aria-hidden />
        확인할 수 없는 것 <span className="tabular font-normal">{items.length}</span>
      </h3>
      <p className="mt-0.5 text-xs text-ink-muted">받은 근거만으로는 단정할 수 없어 답에서 따로 뗐습니다. 그렇다/아니다 어느 쪽도 아닙니다.</p>
      <ul className="mt-3 space-y-3">
        {items.map((item, i) => (
          <li key={i} className="rounded-lg bg-surface px-3.5 py-2.5 ring-1 ring-line">
            <p className="text-[0.9375rem] font-medium leading-7">{item.item}</p>
            <dl className="mt-1 grid gap-x-3 gap-y-1 text-[0.8125rem] leading-6 sm:grid-cols-[7.5rem_minmax(0,1fr)]">
              {item.reason && (
                <>
                  <dt className="font-semibold text-ink-muted">왜 단정할 수 없나요</dt>
                  <dd>{item.reason}</dd>
                </>
              )}
              {item.needed && (
                <>
                  <dt className="font-semibold text-ink-muted">확인하려면</dt>
                  <dd>{item.needed}</dd>
                </>
              )}
            </dl>
          </li>
        ))}
      </ul>
    </section>
  );
}
