import type { ListQuery, Page } from "./types.ts";

export type ListSpec<T, F extends Record<string, string | undefined>, S extends string> = {
  /** 검색어와 비교할 텍스트 */
  searchText: (item: T) => string;
  /** 필터 하나라도 맞지 않으면 false */
  matches: (item: T, filters: Partial<F>) => boolean;
  sortValue: (item: T, field: S) => string | number;
};

export function normalizeSearch(text: string) {
  return text.toLowerCase().replace(/\s+/g, "");
}

/**
 * 검색·필터·정렬·페이지 나누기. 예시 데이터에서 서버 동작을 흉내 낼 때 쓴다.
 * 페이지 번호는 1부터이며, 범위를 넘으면 마지막 페이지로 맞춘다.
 */
export function applyListQuery<T, F extends Record<string, string | undefined>, S extends string>(
  items: T[],
  query: ListQuery<F, S>,
  spec: ListSpec<T, F, S>,
): Page<T> {
  const search = normalizeSearch(query.search ?? "");
  const filters = query.filters ?? {};
  let result = items.filter((item) => (!search || normalizeSearch(spec.searchText(item)).includes(search)) && spec.matches(item, filters));

  if (query.sort) {
    const { field, direction } = query.sort;
    const factor = direction === "asc" ? 1 : -1;
    result = [...result].sort((a, b) => {
      const left = spec.sortValue(a, field);
      const right = spec.sortValue(b, field);
      if (left === right) return 0;
      return (left < right ? -1 : 1) * factor;
    });
  }

  const pageSize = Math.max(1, query.pageSize);
  const lastPage = Math.max(1, Math.ceil(result.length / pageSize));
  const page = Math.min(Math.max(1, query.page), lastPage);
  return { items: result.slice((page - 1) * pageSize, page * pageSize), total: result.length, page, pageSize };
}
