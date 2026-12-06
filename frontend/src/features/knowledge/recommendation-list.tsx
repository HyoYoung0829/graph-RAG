"use client";

import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, unwrap, type RecommendationRow, type RecStatus } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { DataTable, type SortableMeta } from "@/components/ui/data-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { SearchInput } from "@/components/ui/search-input";
import { StateMessage } from "@/components/ui/state-message";
import { compact, useListQuery } from "@/components/use-list-query";
import { useResource } from "@/components/use-resource";
import { REC_STATUSES, formatDate, today } from "@/domain/labels";

import { RecStatusBadge } from "./shared";

type Filter = "organization" | "urgent" | "year" | "as_of" | "status";
type Sort = "published_date" | "rec_id";
const FILTERS: Filter[] = ["organization", "urgent", "year", "as_of", "status"];

function OrganizationSummary({ selected, onSelect }: { selected: string | undefined; onSelect: (name: string | null) => void }) {
  const [all, setAll] = useState(false);
  const { resource, retry } = useResource("organizations", (signal) => unwrap(api.GET("/api/organizations", { signal })));
  if (resource.status === "loading") return <div className="skeleton mb-6 h-28 w-full" aria-hidden />;
  if (resource.status === "error") return <StateMessage tone="error" title="기관별 권고 수를 불러오지 못했습니다" onRetry={retry} className="mb-6">{resource.message}</StateMessage>;
  const rows = [...resource.data].sort((a, b) => b.recommendation_count - a.recommendation_count);
  const shown = all ? rows : rows.slice(0, 12);
  const max = Math.max(1, ...rows.map((row) => row.recommendation_count));
  return (
    <section aria-labelledby="org-heading" className="mb-6 rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="org-heading" className="text-sm font-semibold">기관별 안전권고 수</h2>
        <p className="text-xs text-ink-subtle">기관 {rows.length}곳 · 누르면 그 기관이 받은 권고만 봅니다</p>
      </div>
      <ul className="mt-3 grid gap-x-6 gap-y-1 sm:grid-cols-2 xl:grid-cols-3">
        {shown.map((row) => {
          const active = selected === row.name;
          return (
            <li key={row.name}>
              <button
                type="button"
                aria-pressed={active}
                onClick={() => onSelect(active ? null : row.name)}
                className={cn("grid w-full grid-cols-[minmax(0,1fr)_5rem_2.5rem] items-center gap-2 rounded-lg px-2 py-1 text-left text-sm", active ? "bg-sunken font-semibold" : "hover:bg-paper")}
              >
                <span className="truncate" title={`${row.name} · 관련 사고 ${row.incident_count}건`}>{row.name}</span>
                <span className="h-1.5 rounded-full bg-sunken" aria-hidden><span className="block h-full rounded-full bg-[#eb6834]" style={{ width: `${(row.recommendation_count / max) * 100}%` }} /></span>
                <span className="tabular text-right text-ink-muted">{row.recommendation_count}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {rows.length > 12 && (
        <button type="button" onClick={() => setAll((value) => !value)} className="mt-2 text-xs font-semibold text-ink-muted hover:text-ink">
          {all ? "접기" : `나머지 ${rows.length - 12}곳 보기`}
        </button>
      )}
    </section>
  );
}

function columns(asOf: string | undefined): ColumnDef<RecommendationRow, unknown>[] {
  return [
    {
      id: "published_date",
      header: "권고일(보고서 공개)",
      meta: { sortField: "published_date", className: "whitespace-nowrap tabular" } satisfies SortableMeta<Sort>,
      cell: ({ row }) => formatDate(row.original.published_date),
    },
    {
      id: "text",
      header: "권고",
      cell: ({ row }) => (
        <div className="min-w-0 max-w-[36rem]">
          <p className="flex flex-wrap items-center gap-1.5 text-xs text-ink-subtle">
            {row.original.number && <span className="font-mono font-semibold text-ink-muted">{row.original.number}</span>}
            {row.original.urgent && <Badge tone="danger">긴급</Badge>}
            {row.original.incident_id && (
              <Link href={`/incidents/${row.original.incident_id}`} className="hover:underline" onClick={(event) => event.stopPropagation()}>
                {row.original.incident_title ?? row.original.incident_id}
              </Link>
            )}
          </p>
          <p className="mt-0.5 line-clamp-2 text-sm">{row.original.text}</p>
        </div>
      ),
    },
    { id: "recipients", header: "받은 기관", meta: { className: "min-w-[8rem]" }, cell: ({ row }) => row.original.recipients.map((r) => r.name).join(", ") || "-" },
    {
      id: "status",
      header: asOf ? `이행 상태 (${formatDate(asOf)})` : "이행 상태",
      meta: { className: "whitespace-nowrap" },
      cell: ({ row }) => (row.original.status ? <RecStatusBadge status={row.original.status.status} /> : <span className="text-xs text-ink-subtle">기준일을 정하면 보입니다</span>),
    },
  ];
}

export function RecommendationList() {
  const router = useRouter();
  const facets = useResource("facets", (signal) => unwrap(api.GET("/api/facets", { signal })));
  const list = useListQuery<Filter, Sort, RecommendationRow>({
    resourceKey: "recommendations",
    filterKeys: FILTERS,
    defaultSort: { field: "published_date", direction: "desc" },
    load: (query, signal) => {
      const { urgent, status, as_of, ...rest } = query.filters;
      return unwrap(
        api.GET("/api/recommendations", {
          params: {
            query: compact({
              q: query.q,
              ...rest,
              as_of,
              status: as_of ? (status as RecStatus | undefined) : undefined,
              urgent: urgent === undefined ? undefined : urgent === "true",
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
  const asOf = filters.as_of;

  return (
    <div>
      <OrganizationSummary selected={filters.organization} onSelect={(name) => list.setFilter("organization", name)} />
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-2">
          <SearchInput label="권고 검색" value={list.query.q} onChange={list.setSearch} placeholder="권고 내용, 번호, 사고, 기관" className="w-full sm:w-72" />
          <FilterSelect label="받은 기관" value={filters.organization} options={(f?.organizations ?? []).map((value) => ({ value, label: value }))} onChange={(v) => list.setFilter("organization", v)} />
          <FilterSelect label="긴급" value={filters.urgent} options={[{ value: "true", label: "긴급 권고" }, { value: "false", label: "긴급 아님" }]} onChange={(v) => list.setFilter("urgent", v)} />
          <FilterSelect label="공개 연도" value={filters.year} options={(f?.report_years ?? []).map((value) => ({ value, label: `${value}년` }))} onChange={(v) => list.setFilter("year", v)} />
          <label className="flex h-9 items-center gap-2 rounded-lg bg-surface px-2.5 text-sm ring-1 ring-line">
            <span className="text-ink-subtle">기준일</span>
            <input
              type="date"
              value={asOf ?? ""}
              onChange={(event) => list.setFilters({ as_of: event.target.value || null, ...(event.target.value ? {} : { status: null }) })}
              className="bg-transparent tabular outline-none"
            />
          </label>
          {!asOf && (
            <button type="button" onClick={() => list.setFilter("as_of", today())} className="h-9 rounded-lg px-3 text-sm font-medium text-action hover:bg-sunken">
              오늘 기준 이행 상태 보기
            </button>
          )}
          {asOf && (
            <FilterSelect label="이행 상태" value={filters.status} options={REC_STATUSES.map((value) => ({ value, label: value }))} onChange={(v) => list.setFilter("status", v)} />
          )}
          {list.activeFilterCount > 0 && (
            <button type="button" onClick={list.reset} className="h-9 rounded-lg px-3 text-sm font-medium text-ink-muted hover:bg-sunken hover:text-ink">조건 지우기</button>
          )}
        </div>
        {asOf && (
          <p className="text-xs leading-5 text-ink-subtle">
            기준일 {formatDate(asOf)}까지 공개된 권고만 보이고, 상태는 그날까지 작성된 사내 문서(합성 자료)로 정합니다. ‘점검 적합’은 점검표가 확인한 범위에 한한 것으로, 권고 전체의 이행 완료가 아닙니다.
          </p>
        )}
        {list.resource.status === "error" ? (
          <StateMessage tone="error" title="안전권고 목록을 불러오지 못했습니다" onRetry={list.retry}>{list.resource.message}</StateMessage>
        ) : (
          <DataTable<RecommendationRow, Sort>
            caption="안전권고 목록"
            columns={columns(asOf)}
            page={page}
            loading={list.resource.status === "loading"}
            sort={{ field: list.query.sort, direction: list.query.order }}
            onSort={list.setSort}
            onPage={list.setPage}
            onRowClick={(row) => router.push(`/recommendations/${encodeURIComponent(row.rec_id)}${asOf ? `?as_of=${asOf}` : ""}`)}
            getRowId={(row) => row.rec_id}
            empty="조건에 맞는 안전권고가 없습니다."
          />
        )}
      </div>
    </div>
  );
}
