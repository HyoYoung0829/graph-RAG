"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, CheckCircle2, Clock3, Files } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { cn } from "@/components/ui/cn";
import { DataTable, type SortableMeta } from "@/components/ui/data-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { useListQuery } from "@/components/use-list-query";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import type { ReportFilters, ReportRow, ReportSort } from "@/domain/knowledge-types";
import { PROCESSING_LABEL, formatDate } from "@/domain/labels";
import type { ProcessingStatus } from "@/domain/types";

import { DocumentKindBadge, ListToolbar, ProcessingBadge } from "./shared";

const FILTER_KEYS: (keyof ReportFilters & string)[] = ["kind", "status", "year"];
const DEFAULT_SORT = { field: "publishedAt" as const, direction: "desc" as const };

const STATUS_TILES: { status: ProcessingStatus | null; label: string; hint: string; icon: typeof Files }[] = [
  { status: null, label: "전체 보고서", hint: "수집한 조사보고서", icon: Files },
  { status: "indexed", label: PROCESSING_LABEL.indexed, hint: "답변·그래프에 사용", icon: CheckCircle2 },
  { status: "graph_pending", label: PROCESSING_LABEL.graph_pending, hint: "원문 검색만 가능", icon: Clock3 },
  { status: "failed", label: PROCESSING_LABEL.failed, hint: "답변에 쓰이지 않음", icon: AlertTriangle },
];

function StatusTiles({ selected, onSelect }: { selected: string | undefined; onSelect: (status: string | null) => void }) {
  const { resource } = useResource("corpus-stats", (options) => dataSource.getCorpusStats(options), { applyScenario: false });
  const stats = resource.status === "ready" ? resource.data : null;
  return (
    <div className="report-status grid sm:grid-cols-2 lg:grid-cols-4">
      {STATUS_TILES.map(({ status, label, hint, icon: Icon }) => {
        const count = stats ? (status ? stats.processing[status] : stats.reports) : null;
        const active = (selected ?? null) === status;
        return (
          <button
            key={label}
            type="button"
            aria-pressed={active}
            onClick={() => onSelect(status)}
            className={cn(
              "rounded-2xl bg-surface px-4 py-3.5 text-left shadow-[var(--shadow-card)] ring-1 transition-colors",
              active ? "ring-2 ring-ink" : "ring-line hover:ring-line-strong",
            )}
          >
            <p className="flex items-center gap-1.5 text-xs font-semibold text-ink-muted">
              <Icon className={cn("size-4", status === "failed" ? "text-danger" : status === "indexed" ? "text-supported" : status === "graph_pending" ? "text-new" : "text-ink-subtle")} aria-hidden />
              {label}
            </p>
            <p className="mt-1.5 text-2xl font-bold tabular tracking-[-0.03em]">{count ?? "–"}</p>
            <p className="text-xs text-ink-subtle">{hint}</p>
          </button>
        );
      })}
    </div>
  );
}

export function ReportList() {
  const router = useRouter();
  const facets = useResource("facets", (options) => dataSource.getFacets(options), { applyScenario: false });
  const list = useListQuery<ReportFilters, ReportSort, ReportRow>({
    resourceKey: "reports",
    filterKeys: FILTER_KEYS,
    defaultSort: DEFAULT_SORT,
    load: (query, options) => dataSource.listReports(query, options),
  });

  const columns = useMemo<ColumnDef<ReportRow, unknown>[]>(() => [
    {
      id: "reportNumber",
      header: "보고서 번호",
      meta: { sortField: "reportNumber", className: "whitespace-nowrap" } satisfies SortableMeta<ReportSort>,
      cell: ({ row }) => <span className="font-mono text-xs text-ink-muted">{row.original.reportNumber}</span>,
    },
    {
      id: "title",
      header: "제목",
      cell: ({ row }) => (
        <div className="min-w-[14rem]">
          <Link href={`/reports/${row.original.id}`} onClick={(event) => event.stopPropagation()} className="font-semibold hover:underline">{row.original.title}</Link>
          <p className="mt-0.5 font-mono text-[0.6875rem] text-ink-subtle">{row.original.incidentCodes.join(", ")}</p>
        </div>
      ),
    },
    { id: "kind", header: "종류", cell: ({ row }) => <DocumentKindBadge kind={row.original.kind} /> },
    {
      id: "publishedAt",
      header: "공개일",
      meta: { sortField: "publishedAt", className: "whitespace-nowrap" } satisfies SortableMeta<ReportSort>,
      cell: ({ row }) => <span className="tabular">{formatDate(row.original.publishedAt)}</span>,
    },
    { id: "chunks", header: "검색 문단", meta: { align: "right" }, cell: ({ row }) => row.original.processing.chunkCount },
    { id: "entities", header: "추출 항목", meta: { align: "right" }, cell: ({ row }) => row.original.processing.entityCount },
    {
      id: "status",
      header: "처리 상태",
      cell: ({ row }) => (
        <div>
          <ProcessingBadge status={row.original.processing.status} />
          {row.original.processing.error && <p className="mt-1 max-w-[14rem] text-xs text-danger">{row.original.processing.error}</p>}
        </div>
      ),
    },
  ], []);

  const facetData = facets.resource.status === "ready" ? facets.resource.data : null;
  const page = list.resource.status === "ready" ? list.resource.data : list.resource.status === "loading" ? list.resource.stale ?? null : null;
  const filters = list.query.filters ?? {};

  return (
    <div>
      <StatusTiles selected={filters.status} onSelect={(status) => list.setFilter("status", status)} />
      <ListToolbar activeCount={list.activeFilterCount} onReset={list.reset}>
        <SearchInput label="보고서 검색" value={list.query.search ?? ""} onChange={list.setSearch} placeholder="보고서 번호, 제목, 사건 번호" className="w-full sm:w-72" />
        <FilterSelect label="종류" value={filters.kind} options={[{ value: "final_report", label: "최종 보고서" }, { value: "interim_report", label: "중간 조사 결과" }]} onChange={(value) => list.setFilter("kind", value)} />
        <FilterSelect label="처리 상태" value={filters.status} options={Object.entries(PROCESSING_LABEL).map(([value, label]) => ({ value, label }))} onChange={(value) => list.setFilter("status", value)} />
        <FilterSelect label="공개 연도" value={filters.year} options={(facetData?.reportYears ?? []).map((value) => ({ value, label: `${value}년` }))} onChange={(value) => list.setFilter("year", value)} />
      </ListToolbar>
      {list.resource.status === "error" ? (
        <StateMessage tone="error" title="보고서 목록을 불러오지 못했습니다" onRetry={list.retry}>{list.resource.message}</StateMessage>
      ) : (
        <DataTable
          caption="보고서 목록"
          columns={columns}
          page={page}
          loading={list.resource.status === "loading"}
          sort={list.query.sort}
          onSort={list.setSort}
          onPage={list.setPage}
          onRowClick={(row) => router.push(`/reports/${row.id}`)}
          getRowId={(row) => row.id}
          empty={<>조건에 맞는 보고서가 없습니다. <button type="button" onClick={list.reset} className="font-semibold text-action hover:underline">조건 초기화</button></>}
        />
      )}
    </div>
  );
}
