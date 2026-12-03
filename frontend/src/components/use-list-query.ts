"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import type { RequestOptions } from "@/data-access";
import type { ListQuery, Page, SortDirection } from "@/domain/types";

import { useResource } from "./use-resource";

/**
 * 목록 화면의 검색·필터·정렬·페이지 상태를 주소(쿼리 문자열)와 맞춘다.
 * 새로고침·공유·뒤로 가기에도 같은 목록이 보이고, 상태가 바뀌면 서버 조회를 다시 한다.
 */
export function useListQuery<F extends Record<string, string | undefined>, S extends string, T>({
  filterKeys,
  defaultSort,
  pageSize = 20,
  load,
  resourceKey,
}: {
  filterKeys: (keyof F & string)[];
  defaultSort: { field: S; direction: SortDirection };
  pageSize?: number;
  load: (query: ListQuery<F, S>, options: RequestOptions) => Promise<Page<T>>;
  resourceKey: string;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const defaultField = defaultSort.field;
  const defaultDirection = defaultSort.direction;

  const query = useMemo<ListQuery<F, S>>(() => {
    const filters = {} as Partial<F>;
    for (const key of filterKeys) {
      const value = params.get(key);
      if (value) (filters as Record<string, string>)[key] = value;
    }
    const sortParam = params.get("sort");
    const [field, direction] = sortParam ? sortParam.split(":") : [defaultField, defaultDirection];
    return {
      search: params.get("q") ?? "",
      filters,
      sort: { field: field as S, direction: direction === "asc" ? "asc" : "desc" },
      page: Math.max(1, Number(params.get("page") ?? "1") || 1),
      pageSize,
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
  const { resource, retry } = useResource(key, (options) => load(query, options));

  const activeFilterCount = Object.values(query.filters ?? {}).filter(Boolean).length + (query.search ? 1 : 0);

  return {
    query,
    resource,
    retry,
    activeFilterCount,
    setSearch: (value: string) => update({ q: value || null }),
    setFilter: (key: keyof F & string, value: string | null) => update({ [key]: value }),
    setSort: (field: S, direction: SortDirection) => update({ sort: `${field}:${direction}` }),
    setPage: (page: number) => update({ page: page > 1 ? String(page) : null }, false),
    reset: () => router.replace(pathname, { scroll: false }),
  };
}
