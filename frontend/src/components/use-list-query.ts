"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import type { Page } from "@/api/client";
import type { SortDirection } from "@/components/ui/data-table";

import { useResource } from "./use-resource";

/** 목록 조회 조건. 이름은 백엔드 쿼리 매개변수와 같다(q, sort, order, page, page_size, 필터). */
export type ListParams<F extends string, S extends string> = {
  q: string;
  filters: Partial<Record<F, string>>;
  sort: S;
  order: SortDirection;
  page: number;
  page_size: number;
};

/**
 * 목록 화면의 검색·필터·정렬·페이지 상태를 주소(쿼리 문자열)와 맞춘다. 주소의 이름은 백엔드 매개변수와 같다.
 * 새로고침·공유·뒤로 가기에도 같은 목록이 보이고, 상태가 바뀌면 서버 조회를 다시 한다.
 */
export function useListQuery<F extends string, S extends string, T>({
  filterKeys,
  defaultSort,
  pageSize = 20,
  load,
  resourceKey,
}: {
  filterKeys: F[];
  defaultSort: { field: S; direction: SortDirection };
  pageSize?: number;
  load: (params: ListParams<F, S>, signal: AbortSignal) => Promise<Page<T>>;
  resourceKey: string;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const defaultField = defaultSort.field;
  const defaultDirection = defaultSort.direction;

  const query = useMemo<ListParams<F, S>>(() => {
    const filters: Partial<Record<F, string>> = {};
    for (const key of filterKeys) {
      const value = params.get(key);
      if (value) filters[key] = value;
    }
    return {
      q: params.get("q") ?? "",
      filters,
      sort: (params.get("sort") as S | null) ?? defaultField,
      order: (params.get("order") as SortDirection | null) ?? defaultDirection,
      page: Math.max(1, Number(params.get("page") ?? "1") || 1),
      page_size: pageSize,
    };
  }, [params, filterKeys, defaultField, defaultDirection, pageSize]);

  const update = useCallback(
    (changes: Record<string, string | null>, resetPage = true) => {
      const next = new URLSearchParams(params.toString());
      for (const [key, value] of Object.entries(changes)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      if (resetPage && !("page" in changes)) next.delete("page");
      const text = next.toString();
      router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const key = `${resourceKey}|${params.toString()}`;
  const { resource, retry } = useResource(key, (signal) => load(query, signal));

  const activeFilterCount = Object.values(query.filters).filter(Boolean).length + (query.q ? 1 : 0);

  return {
    query,
    resource,
    retry,
    activeFilterCount,
    setSearch: (value: string) => update({ q: value || null }),
    setFilter: (key: F, value: string | null) => update({ [key]: value }),
    setFilters: (changes: Partial<Record<F, string | null>>) => update(changes as Record<string, string | null>),
    setSort: (field: S, direction: SortDirection) => update({ sort: field, order: direction }),
    setPage: (page: number) => update({ page: page > 1 ? String(page) : null }, false),
    reset: () => router.replace(pathname, { scroll: false }),
  };
}

/** 빈 값은 빼고 백엔드 쿼리로 넘긴다. */
export function compact<T extends Record<string, unknown>>(value: T) {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined && v !== null && v !== "")) as Partial<T>;
}
