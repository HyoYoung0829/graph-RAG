"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { IncidentMarker } from "@/components/ui/incident-marker";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { formatDate } from "@/domain/labels";
import type { CorpusSnapshot, Incident, SourceDocument } from "@/domain/types";

import { CorpusTimeline } from "./corpus-timeline";

const ALL = "all";

function snapshotLabels(document: SourceDocument, snapshots: CorpusSnapshot[]) {
  const first = snapshots.findIndex((snapshot) => snapshot.documentIds.includes(document.id));
  return first < 0 ? "미포함" : `${first + 1}. ${snapshots[first].label}부터`;
}

function DocumentIncidents({ document, incidents }: { document: SourceDocument; incidents: Map<string, Incident> }) {
  return (
    <ul className="space-y-1">
      {document.incidentIds.map((id) => {
        const incident = incidents.get(id);
        if (!incident) return null;
        return (
          <li key={id} className="flex items-center gap-1.5">
            <IncidentMarker incident={incident} decorative />
            <span className="min-w-0">
              {incident.title}
              <span className="ml-1 tabular text-xs text-ink-subtle">{formatDate(incident.occurredAt)} 발생</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function DocumentList() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const selected = searchParams.get("at") ?? ALL;
  const { resource, retry } = useResource("corpus", (options) => dataSource.getCorpusOverview(options));

  if (resource.status === "loading") return <p role="status" className="text-sm text-ink-muted">수집 자료를 불러오는 중입니다…</p>;
  if (resource.status === "error") {
    return <StateMessage tone="error" title="수집 자료를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;
  }

  const { snapshots, documents, incidents } = resource.data;
  const incidentMap = new Map(incidents.map((incident) => [incident.id, incident]));
  const snapshot = snapshots.find((item) => item.id === selected) ?? null;
  const visible = [...documents]
    .filter((document) => !snapshot || snapshot.documentIds.includes(document.id))
    .sort((a, b) => a.publishedAt.localeCompare(b.publishedAt));
  const incidentCount = new Set(visible.flatMap((document) => document.incidentIds)).size;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <SegmentedControl
          legend="자료 기준 시점"
          value={snapshot?.id ?? ALL}
          onChange={(value) => {
            const params = new URLSearchParams(searchParams.toString());
            if (value === ALL) params.delete("at");
            else params.set("at", value);
            router.replace(`${pathname}${params.size ? `?${params}` : ""}`, { scroll: false });
          }}
          options={[
            { value: ALL, label: "전체" },
            ...snapshots.map((item, index) => ({ value: item.id, label: `${index + 1}. ${item.label}`, description: `${formatDate(item.asOf)} 기준` })),
          ]}
        />
        <p className="tabular text-sm text-ink-muted" role="status">
          보고서 <strong className="font-semibold text-ink">{visible.length}</strong>건 · 사건 <strong className="font-semibold text-ink">{incidentCount}</strong>건
          {incidentCount < visible.length && <span className="text-ink-subtle"> (한 사건에 보고서가 여러 건)</span>}
        </p>
      </div>

      <CorpusTimeline incidents={incidents} documents={documents} snapshots={snapshots} selectedSnapshotId={snapshot?.id ?? null} />

      <div className="hidden overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line md:block">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">수집 문서 목록 (공개일 순)</caption>
          <thead className="border-b border-line bg-sunken/50 text-xs text-ink-muted">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium">공개일</th>
              <th scope="col" className="px-4 py-2.5 font-medium">보고서</th>
              <th scope="col" className="px-4 py-2.5 font-medium">종류</th>
              <th scope="col" className="px-4 py-2.5 font-medium">관련 사건</th>
              <th scope="col" className="px-4 py-2.5 font-medium">포함 시점</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {visible.map((document) => (
              <tr key={document.id} className="align-top hover:bg-paper/60">
                <td className="whitespace-nowrap px-4 py-3 tabular">{formatDate(document.publishedAt)}</td>
                <td className="px-4 py-3">
                  <Link href={`/documents/${document.id}`} className="font-medium text-ink underline decoration-line-strong underline-offset-2 hover:decoration-action">
                    {document.title}
                  </Link>
                  <span className="mt-0.5 block text-xs text-ink-subtle">{document.reportNumber} · {document.pageCount}쪽</span>
                </td>
                <td className="whitespace-nowrap px-4 py-3">{document.kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"}</td>
                <td className="px-4 py-3"><DocumentIncidents document={document} incidents={incidentMap} /></td>
                <td className="whitespace-nowrap px-4 py-3 text-ink-muted">{snapshotLabels(document, snapshots)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="space-y-2 md:hidden">
        {visible.map((document) => (
          <li key={document.id} className="rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line px-4 py-3 text-sm">
            <Link href={`/documents/${document.id}`} className="font-medium underline decoration-line-strong underline-offset-2">
              {document.title}
            </Link>
            <p className="mt-0.5 text-xs text-ink-subtle">
              {document.reportNumber} · {document.kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"} · <span className="tabular">{formatDate(document.publishedAt)} 공개</span>
            </p>
            <div className="mt-2"><DocumentIncidents document={document} incidents={incidentMap} /></div>
            <p className="mt-2 text-xs text-ink-muted">{snapshotLabels(document, snapshots)}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
