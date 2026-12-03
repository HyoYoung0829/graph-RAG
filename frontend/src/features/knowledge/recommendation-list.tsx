"use client";

import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { useMemo } from "react";

import { cn } from "@/components/ui/cn";
import { DataTable, type SortableMeta } from "@/components/ui/data-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { useListQuery } from "@/components/use-list-query";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import type { RecommendationFilters, RecommendationRow, RecommendationSort } from "@/domain/knowledge-types";
import { AGENCY_KIND_LABEL, IMPLEMENTATION_LABEL, formatDate } from "@/domain/labels";

import { ImplementationBadge, ListToolbar } from "./shared";

const FILTER_KEYS: (keyof RecommendationFilters & string)[] = ["agencyId", "implementation", "category"];
const DEFAULT_SORT = { field: "issuedAt" as const, direction: "desc" as const };

/** 기관별 권고 수. 막대를 누르면 그 기관으로 목록을 좁힌다. */
function AgencySummary({ selectedId, onSelect }: { selectedId: string | undefined; onSelect: (id: string | null) => void }) {
  const { resource } = useResource("recommendation-counts", (options) => dataSource.getRecommendationCountsByAgency(options), { applyScenario: false });
  if (resource.status !== "ready") return <div className="skeleton mb-5 h-40" aria-hidden />;
  const max = Math.max(...resource.data.map((item) => item.count));
  return (
    <section aria-labelledby="agency-summary-heading" className="mb-6 rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="agency-summary-heading" className="text-sm font-semibold">기관별 안전권고 수</h2>
        <p className="text-xs text-ink-subtle">막대를 누르면 그 기관의 권고만 봅니다.</p>
      </div>
      <ul className="mt-3 grid gap-x-8 gap-y-1 md:grid-cols-2">
        {resource.data.map(({ agency, count }) => {
          const active = selectedId === agency.id;
          return (
            <li key={agency.id}>
              <button
                type="button"
                aria-pressed={active}
                onClick={() => onSelect(active ? null : agency.id)}
                className={cn("grid w-full grid-cols-[9rem_minmax(0,1fr)_2.5rem] items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm transition-colors", active ? "bg-sunken" : "hover:bg-paper")}
              >
                <span className="min-w-0">
                  <span className={cn("block truncate", active ? "font-semibold" : "font-medium")}>{agency.name}</span>
                  <span className="block text-[0.6875rem] text-ink-subtle">{AGENCY_KIND_LABEL[agency.kind]}</span>
                </span>
                <span className="h-2 rounded-full bg-sunken" aria-hidden>
                  <span className="block h-full rounded-full bg-[#eb6834]" style={{ width: `${(count / max) * 100}%` }} />
                </span>
                <span className="tabular text-right font-semibold">{count}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function RecommendationList() {
  const facets = useResource("facets", (options) => dataSource.getFacets(options), { applyScenario: false });
  const list = useListQuery<RecommendationFilters, RecommendationSort, RecommendationRow>({
    resourceKey: "recommendations",
    filterKeys: FILTER_KEYS,
    defaultSort: DEFAULT_SORT,
    load: (query, options) => dataSource.listRecommendations(query, options),
  });

  const columns = useMemo<ColumnDef<RecommendationRow, unknown>[]>(() => [
    { id: "code", header: "권고 번호", cell: ({ row }) => <span className="whitespace-nowrap font-mono text-xs text-ink-muted">{row.original.code}</span> },
    { id: "text", header: "권고 내용", cell: ({ row }) => <span className="font-medium">{row.original.text}</span> },
    {
      id: "agencyName",
      header: "대상 기관",
      meta: { sortField: "agencyName", className: "whitespace-nowrap" } satisfies SortableMeta<RecommendationSort>,
      cell: ({ row }) => row.original.agencyName,
    },
    {
      id: "incident",
      header: "사건",
      cell: ({ row }) => (
        <Link href={`/incidents/${row.original.incidentId}#recommendations`} className="block min-w-[10rem] hover:underline">
          <span className="block text-sm">{row.original.incidentTitle}</span>
          <span className="block font-mono text-[0.6875rem] text-ink-subtle">{row.original.incidentCode}</span>
        </Link>
      ),
    },
    {
      id: "issuedAt",
      header: "발행일",
      meta: { sortField: "issuedAt", className: "whitespace-nowrap" } satisfies SortableMeta<RecommendationSort>,
      cell: ({ row }) => <span className="tabular">{formatDate(row.original.issuedAt)}</span>,
    },
    { id: "implementation", header: "이행 기록", cell: ({ row }) => <ImplementationBadge value={row.original.implementation} /> },
  ], []);

  const facetData = facets.resource.status === "ready" ? facets.resource.data : null;
  const page = list.resource.status === "ready" ? list.resource.data : list.resource.status === "loading" ? list.resource.stale ?? null : null;
  const filters = list.query.filters ?? {};

  return (
    <div>
      <AgencySummary selectedId={filters.agencyId} onSelect={(id) => list.setFilter("agencyId", id)} />
      <ListToolbar activeCount={list.activeFilterCount} onReset={list.reset}>
        <SearchInput label="안전권고 검색" value={list.query.search ?? ""} onChange={list.setSearch} placeholder="권고 내용, 번호, 기관, 사건" className="w-full sm:w-72" />
        <FilterSelect label="대상 기관" value={filters.agencyId} options={(facetData?.agencies ?? []).map((agency) => ({ value: agency.id, label: agency.name }))} onChange={(value) => list.setFilter("agencyId", value)} />
        <FilterSelect label="이행 기록" value={filters.implementation} options={Object.entries(IMPLEMENTATION_LABEL).map(([value, label]) => ({ value, label }))} onChange={(value) => list.setFilter("implementation", value)} />
        <FilterSelect label="사고 유형" value={filters.category} options={(facetData?.categories ?? []).map((value) => ({ value, label: value }))} onChange={(value) => list.setFilter("category", value)} />
      </ListToolbar>
      {list.resource.status === "error" ? (
        <StateMessage tone="error" title="안전권고 목록을 불러오지 못했습니다" onRetry={list.retry}>{list.resource.message}</StateMessage>
      ) : (
        <DataTable
          caption="안전권고 목록"
          columns={columns}
          page={page}
          loading={list.resource.status === "loading"}
          sort={list.query.sort}
          onSort={list.setSort}
          onPage={list.setPage}
          getRowId={(row) => row.id}
          empty={<>조건에 맞는 안전권고가 없습니다. <button type="button" onClick={list.reset} className="font-semibold text-action hover:underline">조건 초기화</button></>}
        />
      )}
    </div>
  );
}
