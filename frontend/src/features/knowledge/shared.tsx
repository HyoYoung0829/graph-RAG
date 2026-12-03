"use client";

import { ArrowLeft, RotateCcw } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { FINDING_KIND_LABEL, IMPLEMENTATION_LABEL, PROCESSING_LABEL } from "@/domain/labels";
import type { DocumentKind, FindingKind, ImplementationRecord, ProcessingStatus } from "@/domain/types";

/** 목록 위의 검색·필터 줄 */
export function ListToolbar({ children, activeCount, onReset }: { children: ReactNode; activeCount: number; onReset: () => void }) {
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border border-line bg-surface p-3.5">
      {children}
      {activeCount > 0 && (
        <button type="button" onClick={onReset} className="inline-flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-sm font-medium text-ink-muted hover:bg-sunken hover:text-ink">
          <RotateCcw className="size-3.5" aria-hidden />
          조건 초기화
        </button>
      )}
    </div>
  );
}

export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="inline-flex h-8 items-center gap-1 rounded-md pr-2 text-sm font-medium text-ink-muted hover:text-ink">
      <ArrowLeft className="size-4" aria-hidden />
      {children}
    </Link>
  );
}

const STATUS_TONE: Record<ProcessingStatus, BadgeTone> = { indexed: "success", graph_pending: "info", failed: "danger" };
export function ProcessingBadge({ status }: { status: ProcessingStatus }) {
  return <Badge tone={STATUS_TONE[status]}>{PROCESSING_LABEL[status]}</Badge>;
}

export function DocumentKindBadge({ kind }: { kind: DocumentKind }) {
  return <Badge tone={kind === "interim_report" ? "warning" : "outline"}>{kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"}</Badge>;
}

const FINDING_TONE: Record<FindingKind, BadgeTone> = { direct_cause: "danger", contributing: "warning", observation: "neutral" };
export function FindingKindBadge({ kind }: { kind: FindingKind }) {
  return <Badge tone={FINDING_TONE[kind]}>{FINDING_KIND_LABEL[kind]}</Badge>;
}

export function ImplementationBadge({ value }: { value: ImplementationRecord }) {
  return <Badge tone={value === "plan_submitted" ? "info" : "neutral"}>{IMPLEMENTATION_LABEL[value]}</Badge>;
}

/** 상세 화면의 구역 */
export function DetailSection({ id, title, count, description, children }: { id: string; title: string; count?: number; description?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-heading`} className="scroll-mt-24">
      <h2 id={`${id}-heading`} className="flex items-baseline gap-2 border-b border-line pb-2 text-lg font-bold tracking-[-0.02em]">
        {title}
        {count !== undefined && <span className="tabular text-sm font-semibold text-ink-subtle">{count}</span>}
      </h2>
      {description && <p className="mt-1 text-sm text-ink-muted">{description}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}
