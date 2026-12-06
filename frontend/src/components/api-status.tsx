"use client";

import { api, API_BASE_URL, unwrap } from "@/api/client";
import { useResource } from "@/components/use-resource";
import { formatDate } from "@/domain/labels";

function useStats() {
  return useResource("api-status", (signal) => unwrap(api.GET("/api/stats", { signal })));
}

function Dot({ tone }: { tone: "ok" | "error" | "wait" }) {
  const color = tone === "ok" ? "bg-supported" : tone === "error" ? "bg-danger" : "bg-ink-subtle";
  return <span className={`size-1.5 shrink-0 rounded-full ${color}`} aria-hidden />;
}

/** 넓은 화면 상단 막대의 연결 상태. 누르면 자료 수와 마지막 공개일을 보여 준다. 백엔드가 꺼져 있으면 여기서 먼저 알린다. */
export function ApiStatusPill() {
  const { resource, retry } = useStats();
  const tone = resource.status === "ready" ? "ok" : resource.status === "error" ? "error" : "wait";
  const label = resource.status === "ready" ? "API 연결됨" : resource.status === "error" ? "API 연결 안 됨" : "연결 확인 중";
  return (
    <section aria-label="API 연결 상태">
      <details className="demo-pop">
        <summary className={`flex cursor-pointer items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${tone === "error" ? "bg-danger-soft text-danger ring-danger/30" : "bg-paper text-ink-muted ring-line"}`}>
          <Dot tone={tone} />
          {label}
        </summary>
        <div className="mt-2 text-xs leading-5 text-ink-muted">
          {resource.status === "ready" && (
            <>
              <p>보고서 {resource.data.reports.toLocaleString("ko-KR")} · 사고 {resource.data.incidents.toLocaleString("ko-KR")} · 사내 문서 {resource.data.internal_docs.toLocaleString("ko-KR")}</p>
              <p>마지막 공개 보고서 {formatDate(resource.data.latest_published)}</p>
            </>
          )}
          {resource.status === "error" && (
            <>
              <p className="break-all">{API_BASE_URL}</p>
              <button type="button" onClick={retry} className="mt-1 font-semibold text-danger underline">다시 시도</button>
            </>
          )}
          {resource.status === "loading" && <p>API 서버에 연결하는 중입니다.</p>}
        </div>
      </details>
    </section>
  );
}

/** 좁은 화면 상단의 한 줄 연결 상태. 연결됐을 때는 보이지 않는다. */
export function ApiStatusStrip() {
  const { resource, retry } = useStats();
  if (resource.status !== "error") return null;
  return (
    <div role="alert" className="flex items-center justify-between gap-3 border-t border-line bg-danger-soft px-4 py-1.5 text-xs text-danger">
      <span className="flex min-w-0 items-center gap-2"><Dot tone="error" /><span className="truncate">API에 연결하지 못했습니다 · {API_BASE_URL}</span></span>
      <button type="button" onClick={retry} className="shrink-0 font-semibold underline">다시 시도</button>
    </div>
  );
}
