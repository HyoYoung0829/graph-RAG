"use client";

import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { Badge } from "@/components/ui/badge";
import { DataTable, type SortableMeta } from "@/components/ui/data-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { useListQuery } from "@/components/use-list-query";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import type { IncidentFilters, IncidentRow, IncidentSort } from "@/domain/knowledge-types";
import { formatDate } from "@/domain/labels";

import { ListToolbar } from "./shared";

const FILTER_KEYS: (keyof IncidentFilters & string)[] = ["category", "operatorId", "year", "stage"];
const DEFAULT_SORT = { field: "occurredAt" as const, direction: "desc" as const };

export function IncidentList() {
  const router = useRouter();
  const facets = useResource("facets", (options) => dataSource.getFacets(options), { applyScenario: false });
  const list = useListQuery<IncidentFilters, IncidentSort, IncidentRow>({
    resourceKey: "incidents",
    filterKeys: FILTER_KEYS,
    defaultSort: DEFAULT_SORT,
    load: (query, options) => dataSource.listIncidents(query, options),
  });

  const columns = useMemo<ColumnDef<IncidentRow, unknown>[]>(() => [
    {
      id: "title",
      header: "사건",
      cell: ({ row }) => (
        <div className="min-w-0">
          <Link href={`/incidents/${row.original.id}`} onClick={(event) => event.stopPropagation()} className="font-semibold hover:underline">
            {row.original.title}
          </Link>
          <p className="mt-0.5 text-xs text-ink-subtle">{row.original.line} · {row.original.station}</p>
        </div>
      ),
    },
    {
      id: "code",
      header: "사건 번호",
      meta: { sortField: "code", className: "w-32" } satisfies SortableMeta<IncidentSort>,
      cell: ({ row }) => <span className="font-mono text-xs text-ink-muted">{row.original.code}</span>,
    },
    { id: "category", header: "유형", cell: ({ row }) => <Badge tone="outline">{row.original.category}</Badge> },
    {
      id: "occurredAt",
      header: "발생일",
      meta: { sortField: "occurredAt", className: "whitespace-nowrap" } satisfies SortableMeta<IncidentSort>,
      cell: ({ row }) => <span className="tabular">{formatDate(row.original.occurredAt)}</span>,
    },
    { id: "operator", header: "운영 기관", cell: ({ row }) => <span className="whitespace-nowrap">{row.original.operatorName}</span> },
    {
      id: "reports",
      header: "보고서",
      cell: ({ row }) => (
        <span className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="tabular">{row.original.reportCount}건</span>
          {row.original.reportStage === "interim" && <Badge tone="warning">중간 결과만</Badge>}
        </span>
      ),
    },
    {
      id: "recommendationCount",
      header: "안전권고",
      meta: { sortField: "recommendationCount", align: "right" } satisfies SortableMeta<IncidentSort>,
      cell: ({ row }) => <span className="tabular">{row.original.recommendationCount}</span>,
    },
  ], []);

  const facetData = facets.resource.status === "ready" ? facets.resource.data : null;
  const page = list.resource.status === "ready" ? list.resource.data : list.resource.status === "loading" ? list.resource.stale ?? null : null;
  const filters = list.query.filters ?? {};

  return (
    <div>
      <ListToolbar activeCount={list.activeFilterCount} onReset={list.reset}>
        <SearchInput label="사건 검색" value={list.query.search ?? ""} onChange={list.setSearch} placeholder="사건 번호, 노선, 역, 기관" className="w-full sm:w-72" />
        <FilterSelect label="유형" value={filters.category} options={(facetData?.categories ?? []).map((value) => ({ value, label: value }))} onChange={(value) => list.setFilter("category", value)} />
        <FilterSelect label="운영 기관" value={filters.operatorId} options={(facetData?.operators ?? []).map((agency) => ({ value: agency.id, label: agency.name }))} onChange={(value) => list.setFilter("operatorId", value)} />
        <FilterSelect label="발생 연도" value={filters.year} options={(facetData?.years ?? []).map((value) => ({ value, label: `${value}년` }))} onChange={(value) => list.setFilter("year", value)} />
        <FilterSelect label="보고서" value={filters.stage} options={[{ value: "final", label: "최종 보고서 있음" }, { value: "interim", label: "중간 결과만" }]} onChange={(value) => list.setFilter("stage", value)} />
      </ListToolbar>
      {list.resource.status === "error" ? (
        <StateMessage tone="error" title="사건 목록을 불러오지 못했습니다" onRetry={list.retry}>{list.resource.message}</StateMessage>
      ) : (
        <DataTable
          caption="사건 목록"
          columns={columns}
          page={page}
          loading={list.resource.status === "loading"}
          sort={list.query.sort}
          onSort={list.setSort}
          onPage={list.setPage}
          onRowClick={(row) => router.push(`/incidents/${row.id}`)}
          getRowId={(row) => row.id}
          empty={<>조건에 맞는 사건이 없습니다. <button type="button" onClick={list.reset} className="font-semibold text-action hover:underline">조건 초기화</button></>}
        />
      )}
    </div>
  );
}
