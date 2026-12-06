"use client";

import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { api, unwrap, type IncidentRow } from "@/api/client";
import { DataTable, type SortableMeta } from "@/components/ui/data-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { compact, useListQuery } from "@/components/use-list-query";
import { useResource } from "@/components/use-resource";
import { Badge } from "@/components/ui/badge";
import { formatDate } from "@/domain/labels";

type Filter = "accident_type" | "line" | "operator" | "year" | "has_final" | "freight";
type Sort = "accident_date" | "first_published" | "recommendation_count" | "title";
const FILTERS: Filter[] = ["accident_type", "line", "operator", "year", "has_final", "freight"];

const COLUMNS: ColumnDef<IncidentRow, unknown>[] = [
  {
    id: "title",
    header: "사고",
    meta: { sortField: "title" } satisfies SortableMeta<Sort>,
    cell: ({ row }) => (
      <div className="min-w-0">
        <Link href={`/incidents/${row.original.incident_id}`} className="font-medium hover:underline" onClick={(event) => event.stopPropagation()}>
          {row.original.title}
        </Link>
        <p className="mt-0.5 text-xs text-ink-subtle">{[...new Set([row.original.line, ...row.original.places].filter(Boolean))].join(" · ") || "장소 정보 없음"}</p>
      </div>
    ),
  },
  {
    id: "accident_date",
    header: "발생일",
    meta: { sortField: "accident_date", className: "whitespace-nowrap tabular" } satisfies SortableMeta<Sort>,
    cell: ({ row }) => formatDate(row.original.accident_date),
  },
  {
    id: "accident_type",
    header: "종류",
    cell: ({ row }) => (
      <span className="flex flex-wrap gap-1">
        {row.original.accident_type ? <Badge tone="outline">{row.original.accident_type}</Badge> : <span className="text-ink-subtle">-</span>}
        {row.original.freight && <Badge tone="neutral">화물</Badge>}
      </span>
    ),
  },
  { id: "operator", header: "운영 기관", meta: { className: "whitespace-nowrap" }, cell: ({ row }) => row.original.operator ?? "-" },
  {
    id: "report_count",
    header: "보고서",
    meta: { align: "right" },
    cell: ({ row }) => (
      <span className="whitespace-nowrap">
        {row.original.report_count}
        {!row.original.has_final && <span className="ml-1 text-xs text-unresolved">최종 전</span>}
      </span>
    ),
  },
  {
    id: "recommendation_count",
    header: "권고",
    meta: { align: "right", sortField: "recommendation_count" } satisfies SortableMeta<Sort>,
    cell: ({ row }) => row.original.recommendation_count,
  },
];

export function IncidentList() {
  const router = useRouter();
  const facets = useResource("facets", (signal) => unwrap(api.GET("/api/facets", { signal })));
  const list = useListQuery<Filter, Sort, IncidentRow>({
    resourceKey: "incidents",
    filterKeys: FILTERS,
    defaultSort: { field: "accident_date", direction: "desc" },
    load: (query, signal) => {
      const { has_final, freight, ...rest } = query.filters;
      return unwrap(
        api.GET("/api/incidents", {
          params: {
            query: compact({
              q: query.q,
              ...rest,
              has_final: has_final === undefined ? undefined : has_final === "true",
              freight: freight === undefined ? undefined : freight === "true",
              sort: query.sort,
              order: query.order,
              page: query.page,
              page_size: query.page_size,
            }),
          },
          signal,
        }),
      );
    },
  });
  const f = facets.resource.status === "ready" ? facets.resource.data : null;
  const filters = list.query.filters;
  const page = list.resource.status === "ready" ? list.resource.data : list.resource.status === "loading" ? list.resource.stale ?? null : null;
  const options = (values: string[] | undefined) => (values ?? []).map((value) => ({ value, label: value }));

  return (
    <div className="space-y-4">
      <div className="list-toolbar flex flex-wrap items-end gap-3">
        <SearchInput label="사고 검색" value={list.query.q} onChange={list.setSearch} placeholder="사고 이름, ID, 노선, 장소" className="w-full sm:w-72" />
        <FilterSelect label="종류" value={filters.accident_type} options={options(f?.accident_types)} onChange={(v) => list.setFilter("accident_type", v)} />
        <FilterSelect label="노선" value={filters.line} options={options(f?.lines)} onChange={(v) => list.setFilter("line", v)} />
        <FilterSelect label="운영 기관" value={filters.operator} options={options(f?.operators)} onChange={(v) => list.setFilter("operator", v)} />
        <FilterSelect label="발생 연도" value={filters.year} options={(f?.incident_years ?? []).map((value) => ({ value, label: `${value}년` }))} onChange={(v) => list.setFilter("year", v)} />
        <FilterSelect label="최종 보고서" value={filters.has_final} options={[{ value: "true", label: "최종 보고서 있음" }, { value: "false", label: "최종 보고서 전" }]} onChange={(v) => list.setFilter("has_final", v)} />
        <FilterSelect label="화물" value={filters.freight} options={[{ value: "true", label: "화물 사고" }, { value: "false", label: "화물 아님" }]} onChange={(v) => list.setFilter("freight", v)} />
        {list.activeFilterCount > 0 && (
          <button type="button" onClick={list.reset} className="h-9 rounded-lg px-3 text-sm font-medium text-ink-muted hover:bg-sunken hover:text-ink">조건 지우기</button>
        )}
      </div>
      {list.resource.status === "error" ? (
        <StateMessage tone="error" title="사고 목록을 불러오지 못했습니다" onRetry={list.retry}>{list.resource.message}</StateMessage>
      ) : (
        <DataTable<IncidentRow, Sort>
          caption="사고 목록"
          columns={COLUMNS}
          page={page}
          loading={list.resource.status === "loading"}
          sort={{ field: list.query.sort, direction: list.query.order }}
          onSort={list.setSort}
          onPage={list.setPage}
          onRowClick={(row) => router.push(`/incidents/${row.incident_id}`)}
          getRowId={(row) => row.incident_id}
          empty="조건에 맞는 사고가 없습니다."
        />
      )}
    </div>
  );
}
