"use client";

import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { api, unwrap, type ReportRow } from "@/api/client";
import { DataTable, type SortableMeta } from "@/components/ui/data-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { compact, useListQuery } from "@/components/use-list-query";
import { useResource } from "@/components/use-resource";
import { formatDate } from "@/domain/labels";

import { ReportKindBadge } from "./shared";

type Filter = "report_kind" | "year";
type Sort = "published_date" | "report_no" | "accident_date";
const FILTERS: Filter[] = ["report_kind", "year"];

const COLUMNS: ColumnDef<ReportRow, unknown>[] = [
  {
    id: "title",
    header: "제목",
    cell: ({ row }) => (
      <div className="min-w-0">
        <Link href={`/reports/${row.original.report_id}`} className="font-medium hover:underline" onClick={(event) => event.stopPropagation()}>
          {row.original.title}
        </Link>
        {row.original.incident_id && (
          <p className="mt-0.5 text-xs text-ink-subtle">
            사고 <Link href={`/incidents/${row.original.incident_id}`} className="font-mono hover:underline" onClick={(event) => event.stopPropagation()}>{row.original.incident_id}</Link>
            {" · "}발생 {formatDate(row.original.accident_date)}
          </p>
        )}
      </div>
    ),
  },
  {
    id: "published_date",
    header: "공개일",
    meta: { sortField: "published_date", className: "whitespace-nowrap tabular" } satisfies SortableMeta<Sort>,
    cell: ({ row }) => (
      <span title={row.original.published_basis ?? undefined}>{formatDate(row.original.published_date)}</span>
    ),
  },
  {
    id: "report_no",
    header: "보고서 번호",
    meta: { sortField: "report_no", className: "whitespace-nowrap font-mono text-xs" } satisfies SortableMeta<Sort>,
    cell: ({ row }) => row.original.report_no ?? row.original.report_id,
  },
  { id: "report_kind", header: "종류", cell: ({ row }) => <ReportKindBadge kind={row.original.report_kind} /> },
  { id: "page_count", header: "쪽", meta: { align: "right" }, cell: ({ row }) => row.original.page_count ?? "-" },
  { id: "chunk_count", header: "청크", meta: { align: "right" }, cell: ({ row }) => row.original.chunk_count },
];

export function ReportList() {
  const router = useRouter();
  const facets = useResource("facets", (signal) => unwrap(api.GET("/api/facets", { signal })));
  const list = useListQuery<Filter, Sort, ReportRow>({
    resourceKey: "reports",
    filterKeys: FILTERS,
    defaultSort: { field: "published_date", direction: "desc" },
    load: (query, signal) =>
      unwrap(
        api.GET("/api/reports", {
          params: { query: compact({ q: query.q, ...query.filters, sort: query.sort, order: query.order, page: query.page, page_size: query.page_size }) },
          signal,
        }),
      ),
  });
  const f = facets.resource.status === "ready" ? facets.resource.data : null;
  const filters = list.query.filters;
  const page = list.resource.status === "ready" ? list.resource.data : list.resource.status === "loading" ? list.resource.stale ?? null : null;

  return (
    <div className="space-y-4">
      <div className="list-toolbar flex flex-wrap items-end gap-3">
        <SearchInput label="보고서 검색" value={list.query.q} onChange={list.setSearch} placeholder="제목, 보고서 번호, 게시판 번호" className="w-full sm:w-72" />
        <FilterSelect label="종류" value={filters.report_kind} options={(f?.report_kinds ?? []).map((value) => ({ value, label: value }))} onChange={(v) => list.setFilter("report_kind", v)} />
        <FilterSelect label="공개 연도" value={filters.year} options={(f?.report_years ?? []).map((value) => ({ value, label: `${value}년` }))} onChange={(v) => list.setFilter("year", v)} />
        {list.activeFilterCount > 0 && (
          <button type="button" onClick={list.reset} className="h-9 rounded-lg px-3 text-sm font-medium text-ink-muted hover:bg-sunken hover:text-ink">조건 지우기</button>
        )}
      </div>
      {list.resource.status === "error" ? (
        <StateMessage tone="error" title="보고서 목록을 불러오지 못했습니다" onRetry={list.retry}>{list.resource.message}</StateMessage>
      ) : (
        <DataTable<ReportRow, Sort>
          caption="보고서 목록"
          columns={COLUMNS}
          page={page}
          loading={list.resource.status === "loading"}
          sort={{ field: list.query.sort, direction: list.query.order }}
          onSort={list.setSort}
          onPage={list.setPage}
          onRowClick={(row) => router.push(`/reports/${row.report_id}`)}
          getRowId={(row) => row.report_id}
          empty="조건에 맞는 보고서가 없습니다."
        />
      )}
    </div>
  );
}
