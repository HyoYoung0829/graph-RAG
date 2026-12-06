import { ArrowUpRight, Network } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import type { Cause, Chunk, Recommendation, RecStatus } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { StateMessage } from "@/components/ui/state-message";
import type { Resource } from "@/components/use-resource";
import { REC_STATUS_DESCRIPTION, REC_STATUS_TONE, formatPages } from "@/domain/labels";

export function DetailSection({
  id,
  title,
  count,
  description,
  children,
}: {
  id: string;
  title: string;
  count?: number;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-heading`} className="scroll-mt-6">
      <h2 id={`${id}-heading`} className="flex items-baseline gap-2 text-lg font-bold tracking-[-0.02em]">
        {title}
        {count !== undefined && <span className="tabular text-sm font-semibold text-ink-subtle">{count}</span>}
      </h2>
      {description && <p className="mt-1 text-sm text-ink-muted">{description}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1.5 text-sm">
      <dt className="shrink-0 text-ink-subtle">{label}</dt>
      <dd className="min-w-0 text-right font-medium">{children}</dd>
    </div>
  );
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line ${className ?? ""}`}>{children}</div>;
}

export function ReportKindBadge({ kind }: { kind: string | null | undefined }) {
  if (!kind) return <Badge tone="outline">종류 없음</Badge>;
  return <Badge tone={kind === "중간" ? "warning" : "outline"}>{kind === "중간" ? "중간 보고서" : kind === "최종" ? "최종 보고서" : kind}</Badge>;
}

export function RecStatusBadge({ status }: { status: RecStatus }) {
  return (
    <span title={REC_STATUS_DESCRIPTION[status]}>
      <Badge tone={REC_STATUS_TONE[status]}>{status}</Badge>
    </span>
  );
}

/** 원문 청크로 가는 링크. 보고서 열람 화면에서 그 청크를 강조한다. */
export function chunkHref(reportId: string, chunkId: string) {
  return `/reports/${encodeURIComponent(reportId)}?chunk=${encodeURIComponent(chunkId)}#${encodeURIComponent(chunkId)}`;
}

export function graphHref(label: string, key: string) {
  return `/graph?node=${encodeURIComponent(`${label}:${key}`)}`;
}

export function GraphLink({ label, nodeKey, children = "그래프에서 보기" }: { label: string; nodeKey: string; children?: ReactNode }) {
  return (
    <Link href={graphHref(label, nodeKey)} className="inline-flex items-center gap-1 text-xs font-semibold text-action hover:underline">
      <Network className="size-3.5" aria-hidden />
      {children}
    </Link>
  );
}

export function SourceLink({ href, children = "원문" }: { href: string; children?: ReactNode }) {
  return (
    <Link href={href} className="inline-flex shrink-0 items-center gap-0.5 text-xs font-semibold text-action hover:underline">
      {children}
      <ArrowUpRight className="size-3.5" aria-hidden />
    </Link>
  );
}

/** 보고서가 밝힌 원인 목록. */
export function CauseList({ causes, showReport = false }: { causes: Cause[]; showReport?: boolean }) {
  if (causes.length === 0) return <p className="text-sm text-ink-muted">추출한 원인이 없습니다.</p>;
  return (
    <ul className="space-y-2">
      {causes.map((cause) => (
        <li key={cause.cause_id} className="rounded-xl bg-surface px-4 py-3 ring-1 ring-line">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={cause.kind === "주원인" ? "accent" : "outline"}>{cause.kind ?? "종류 없음"}</Badge>
            {cause.types.map((type) => <Badge key={type} tone="neutral">{type}</Badge>)}
            {showReport && <span className="text-xs text-ink-subtle">보고서 {cause.report_id}</span>}
          </div>
          <p className="mt-1.5 text-sm leading-6">{cause.text}</p>
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-subtle">
            <span>{cause.equipment.length > 0 ? `관련 설비: ${cause.equipment.join(", ")}` : ""}</span>
            <span className="flex items-center gap-3">
              {cause.page != null && <span className="tabular">{cause.page}쪽</span>}
              {cause.evidence_chunk_ids[0] && <SourceLink href={chunkHref(cause.report_id, cause.evidence_chunk_ids[0])} />}
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** 보고서의 안전권고 목록. 권고 상세에서 기준일 이행 상태를 본다. */
export function RecommendationCards({ recommendations, causes }: { recommendations: Recommendation[]; causes?: Cause[] }) {
  if (recommendations.length === 0) return <p className="text-sm text-ink-muted">안전권고가 없습니다.</p>;
  const causeText = new Map((causes ?? []).map((cause) => [cause.cause_id, cause.text]));
  return (
    <ul className="space-y-2">
      {recommendations.map((rec) => (
        <li key={rec.rec_id} className="rounded-xl bg-surface px-4 py-3 ring-1 ring-line">
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {rec.number && <span className="font-mono font-semibold text-ink-muted">{rec.number}</span>}
            {rec.urgent && <Badge tone="danger">긴급</Badge>}
            <span className="text-ink-subtle">받은 기관 · {rec.recipients.map((r) => r.name).join(", ") || "없음"}</span>
          </div>
          <p className="mt-1.5 text-sm leading-6">{rec.text}</p>
          {rec.addresses_cause_ids.length > 0 && causeText.size > 0 && (
            <p className="mt-1.5 text-xs leading-5 text-ink-muted">
              겨냥한 원인 · {rec.addresses_cause_ids.map((id) => causeText.get(id) ?? id).join(" / ")}
            </p>
          )}
          <div className="mt-1.5 flex flex-wrap items-center justify-end gap-3 text-xs text-ink-subtle">
            {rec.page != null && <span className="tabular">{rec.page}쪽</span>}
            {rec.evidence_chunk_ids[0] && <SourceLink href={chunkHref(rec.report_id, rec.evidence_chunk_ids[0])} />}
            <SourceLink href={`/recommendations/${encodeURIComponent(rec.rec_id)}`}>이행 상태</SourceLink>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function ChunkCard({ chunk, reportId, highlight = false }: { chunk: Chunk; reportId?: string; highlight?: boolean }) {
  return (
    <div className={`rounded-xl px-4 py-3 ring-1 ${highlight ? "bg-new-soft/60 ring-new/30" : "bg-surface ring-line"}`}>
      <p className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-subtle">
        <span>{chunk.section_path ?? "절 정보 없음"} · <span className="tabular">{formatPages(chunk.page_start, chunk.page_end)}</span></span>
        {reportId && <SourceLink href={chunkHref(reportId, chunk.chunk_id)}>보고서에서 보기</SourceLink>}
      </p>
      <p className="mt-1.5 whitespace-pre-wrap text-sm leading-6">{chunk.text}</p>
    </div>
  );
}

/** 상세 화면의 로딩·오류·없음 처리. */
export function DetailState<T>({ resource, retry, what, children }: { resource: Resource<T>; retry: () => void; what: string; children: (data: T) => ReactNode }) {
  if (resource.status === "loading") return <p role="status" className="text-sm text-ink-muted">{what} 불러오는 중…</p>;
  if (resource.status === "error") {
    if (resource.status_code === 404) return <StateMessage tone="empty" title={`${what}: 찾을 수 없습니다`}>{resource.message}</StateMessage>;
    return <StateMessage tone="error" title={`${what}: 불러오지 못했습니다`} onRetry={retry}>{resource.message}</StateMessage>;
  }
  return <>{children(resource.data)}</>;
}
