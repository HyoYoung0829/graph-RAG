"use client";

import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import type { ReactNode } from "react";

import type { Page, SortDirection } from "@/domain/types";

import { cn } from "./cn";

export type SortableMeta<S extends string> = { sortField?: S; align?: "left" | "right"; className?: string };

/**
 * 서버에서 정렬·페이지를 나눈 목록을 그리는 표. 행 수가 많아도 한 페이지만 그린다.
 * 열 머리의 정렬 버튼은 sortField가 있는 열에만 생긴다.
 */
export function DataTable<T, S extends string>({
  columns,
  page,
  sort,
  onSort,
  onPage,
  onRowClick,
  loading = false,
  caption,
  empty,
  getRowId,
}: {
  columns: ColumnDef<T, unknown>[];
  page: Page<T> | null;
  sort: { field: S; direction: SortDirection } | undefined;
  onSort: (field: S, direction: SortDirection) => void;
  onPage: (page: number) => void;
  onRowClick?: (row: T) => void;
  loading?: boolean;
  caption: string;
  empty: ReactNode;
  getRowId: (row: T) => string;
}) {
  // TanStack Table은 React Compiler의 자동 메모 대상이 아니다. 이 표는 매번 새로 그려도 한 페이지 분량이라 문제가 없다.
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: page?.items ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
    getRowId,
    manualSorting: true,
    manualPagination: true,
  });

  const total = page?.total ?? 0;
  const lastPage = page ? Math.max(1, Math.ceil(total / page.pageSize)) : 1;
  const from = page && total > 0 ? (page.page - 1) * page.pageSize + 1 : 0;
  const to = page ? Math.min(page.page * page.pageSize, total) : 0;

  return (
    <><h2 className="results-heading">{caption} {page && <span>{total.toLocaleString()}건</span>}</h2><div className="overflow-hidden rounded-xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className={cn("relative overflow-x-auto transition-opacity", loading && page && "opacity-60")} aria-busy={loading || undefined}>
        <table className="w-full min-w-[44rem] text-left text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead className="border-b border-line bg-paper/70">
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                {group.headers.map((header) => {
                  const meta = (header.column.columnDef.meta ?? {}) as SortableMeta<S>;
                  const active = meta.sortField && sort?.field === meta.sortField;
                  const ariaSort = active ? (sort?.direction === "asc" ? "ascending" : "descending") : undefined;
                  const label = flexRender(header.column.columnDef.header, header.getContext());
                  return (
                    <th
                      key={header.id}
                      scope="col"
                      aria-sort={ariaSort}
                      className={cn("whitespace-nowrap px-4 py-2.5 text-xs font-semibold text-ink-muted first:pl-5 last:pr-5", meta.align === "right" && "text-right", meta.className)}
                    >
                      {meta.sortField ? (
                        <button
                          type="button"
                          onClick={() => onSort(meta.sortField as S, active && sort?.direction === "desc" ? "asc" : "desc")}
                          className={cn("-mx-1 inline-flex items-center gap-1 rounded px-1 hover:text-ink", active && "text-ink")}
                        >
                          {label}
                          {active ? (
                            sort?.direction === "asc" ? <ArrowUp className="size-3.5" aria-hidden /> : <ArrowDown className="size-3.5" aria-hidden />
                          ) : (
                            <ArrowUpDown className="size-3.5 opacity-50" aria-hidden />
                          )}
                        </button>
                      ) : (
                        label
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-line">
            {!page &&
              Array.from({ length: 8 }, (_, index) => (
                <tr key={index} aria-hidden>
                  {columns.map((_, cellIndex) => (
                    <td key={cellIndex} className="px-4 py-3.5 first:pl-5"><div className="skeleton h-4 w-3/4" /></td>
                  ))}
                </tr>
              ))}
            {page && page.items.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-5 py-14 text-center text-sm text-ink-muted">{empty}</td>
              </tr>
            )}
            {table.getRowModel().rows.map((row) => (
              <tr
                key={row.id}
                onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                className={cn("align-top transition-colors", onRowClick && "cursor-pointer hover:bg-paper/80")}
              >
                {row.getVisibleCells().map((cell) => {
                  const meta = (cell.column.columnDef.meta ?? {}) as SortableMeta<S>;
                  return (
                    <td key={cell.id} className={cn("px-4 py-3 first:pl-5 last:pr-5", meta.align === "right" && "text-right tabular", meta.className)}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3 text-sm">
        <p className="tabular text-ink-muted" aria-live="polite">
          {page ? (total > 0 ? <>총 <strong className="font-semibold text-ink">{total.toLocaleString("ko-KR")}</strong>건 중 {from}–{to}</> : "0건") : "불러오는 중…"}
        </p>
        <nav aria-label="페이지 이동" className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onPage((page?.page ?? 1) - 1)}
            disabled={!page || page.page <= 1}
            className="inline-flex size-8 items-center justify-center rounded-lg text-ink-muted ring-1 ring-line hover:bg-sunken disabled:opacity-40"
            aria-label="이전 페이지"
          >
            <ChevronLeft className="size-4" aria-hidden />
          </button>
          <span className="min-w-16 text-center tabular text-ink-muted">{page?.page ?? 1} / {lastPage}</span>
          <button
            type="button"
            onClick={() => onPage((page?.page ?? 1) + 1)}
            disabled={!page || page.page >= lastPage}
            className="inline-flex size-8 items-center justify-center rounded-lg text-ink-muted ring-1 ring-line hover:bg-sunken disabled:opacity-40"
            aria-label="다음 페이지"
          >
            <ChevronRight className="size-4" aria-hidden />
          </button>
        </nav>
      </div>
    </div></>
  );
}
