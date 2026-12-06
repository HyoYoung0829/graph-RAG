"use client";

import { api, API_BASE_URL, unwrap } from "@/api/client";
import { useResource } from "@/components/use-resource";
import { formatDate } from "@/domain/labels";

/** 사이드바 아래의 연결 상태. 백엔드가 꺼져 있으면 여기서 먼저 알린다. */
export function ApiStatus() {
  const { resource, retry } = useResource("api-status", (signal) => unwrap(api.GET("/api/stats", { signal })));
  if (resource.status === "loading") return <p className="px-2 text-xs text-ink-subtle">API 연결 확인 중…</p>;
  if (resource.status === "error") {
    return (
      <div className="rounded-xl border border-danger/30 bg-danger-soft p-3 text-xs leading-5 text-danger">
        <p className="font-semibold">API에 연결하지 못했습니다</p>
        <p className="mt-0.5 break-all text-ink-muted">{API_BASE_URL}</p>
        <button type="button" onClick={retry} className="mt-1.5 font-semibold underline">다시 시도</button>
      </div>
    );
  }
  const stats = resource.data;
  return (
    <div className="rounded-xl border border-line bg-paper/70 p-3 text-xs leading-5 text-ink-muted">
      <p className="flex items-center gap-1.5 font-semibold text-ink">
        <span className="size-1.5 rounded-full bg-supported" aria-hidden />
        API 연결됨
      </p>
      <p className="mt-0.5">보고서 {stats.reports.toLocaleString("ko-KR")} · 사고 {stats.incidents.toLocaleString("ko-KR")} · 사내 문서 {stats.internal_docs.toLocaleString("ko-KR")}</p>
      <p>마지막 공개 보고서 {formatDate(stats.latest_published)}</p>
    </div>
  );
}
