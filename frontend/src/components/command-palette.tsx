"use client";

import { Command } from "cmdk";
import { FileText, Gavel, Loader2, Siren } from "lucide-react";
import { useRouter } from "next/navigation";
import { Dialog } from "radix-ui";
import { useCallback, useEffect, useState } from "react";

import { dataSource } from "@/data-access";
import type { IncidentRow, RecommendationRow, ReportRow } from "@/domain/knowledge-types";

type Results = { incidents: IncidentRow[]; reports: ReportRow[]; recommendations: RecommendationRow[] };
const EMPTY: Results = { incidents: [], reports: [], recommendations: [] };

export function useCommandPalette({ listenShortcut = true }: { listenShortcut?: boolean } = {}) {
  const [isOpen, setOpen] = useState(false);
  useEffect(() => {
    if (!listenShortcut) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [listenShortcut]);
  const open = useCallback(() => setOpen(true), []);
  return { isOpen, setOpen, open };
}

/** 사건·보고서·안전권고를 이름이나 번호로 찾아 이동한다. 검색은 서버 목록 조회를 그대로 쓴다. */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<Results>(EMPTY);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setLoading(true);
      const query = { search, page: 1, pageSize: 5 };
      Promise.all([
        dataSource.listIncidents({ ...query, sort: { field: "occurredAt", direction: "desc" } }, { signal: controller.signal }),
        dataSource.listReports({ ...query, sort: { field: "publishedAt", direction: "desc" } }, { signal: controller.signal }),
        dataSource.listRecommendations({ ...query, sort: { field: "issuedAt", direction: "desc" } }, { signal: controller.signal }),
      ])
        .then(([incidents, reports, recommendations]) => setResults({ incidents: incidents.items, reports: reports.items, recommendations: recommendations.items }))
        .catch(() => undefined)
        .finally(() => !controller.signal.aborted && setLoading(false));
    }, 150);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, search]);

  function go(href: string) {
    onOpenChange(false);
    setSearch("");
    router.push(href);
  }

  const empty = !loading && results.incidents.length + results.reports.length + results.recommendations.length === 0;

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-ink/30 data-[state=open]:animate-[overlay-in_150ms_ease-out]" />
        <Dialog.Content className="fixed left-1/2 top-[12vh] z-50 w-[min(40rem,calc(100vw-2rem))] -translate-x-1/2 overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-float)] ring-1 ring-line outline-none">
          <Dialog.Title className="sr-only">사건·보고서·권고 찾기</Dialog.Title>
          <Dialog.Description className="sr-only">이름, 번호, 역, 기관으로 찾고 Enter로 이동합니다.</Dialog.Description>
          <Command shouldFilter={false} label="사건·보고서·권고 찾기" className="flex max-h-[70vh] flex-col">
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Command.Input
                value={search}
                onValueChange={setSearch}
                placeholder="사건 번호, 역 이름, 보고서 번호, 기관…"
                className="h-12 flex-1 bg-transparent text-[0.9375rem] outline-none placeholder:text-ink-subtle"
              />
              {loading && <Loader2 className="size-4 animate-spin text-ink-subtle" aria-hidden />}
            </div>
            <Command.List className="overflow-y-auto p-2">
              {empty && <Command.Empty className="px-3 py-8 text-center text-sm text-ink-muted">찾은 항목이 없습니다.</Command.Empty>}
              {results.incidents.length > 0 && (
                <Command.Group heading="사건" className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-ink-subtle">
                  {results.incidents.map((row) => (
                    <Command.Item key={row.id} value={`incident-${row.id}`} onSelect={() => go(`/incidents/${row.id}`)} className="flex cursor-pointer items-center gap-3 rounded-lg px-2.5 py-2 text-sm data-[selected=true]:bg-sunken">
                      <Siren className="size-4 shrink-0 text-ink-subtle" aria-hidden />
                      <span className="min-w-0 flex-1 truncate font-medium">{row.title}</span>
                      <span className="shrink-0 font-mono text-xs text-ink-subtle">{row.code}</span>
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
              {results.reports.length > 0 && (
                <Command.Group heading="보고서" className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-ink-subtle">
                  {results.reports.map((row) => (
                    <Command.Item key={row.id} value={`report-${row.id}`} onSelect={() => go(`/reports/${row.id}`)} className="flex cursor-pointer items-center gap-3 rounded-lg px-2.5 py-2 text-sm data-[selected=true]:bg-sunken">
                      <FileText className="size-4 shrink-0 text-ink-subtle" aria-hidden />
                      <span className="min-w-0 flex-1 truncate font-medium">{row.title}</span>
                      <span className="shrink-0 font-mono text-xs text-ink-subtle">{row.reportNumber}</span>
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
              {results.recommendations.length > 0 && (
                <Command.Group heading="안전권고" className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-ink-subtle">
                  {results.recommendations.map((row) => (
                    <Command.Item key={row.id} value={`rec-${row.id}`} onSelect={() => go(`/incidents/${row.incidentId}#recommendations`)} className="flex cursor-pointer items-center gap-3 rounded-lg px-2.5 py-2 text-sm data-[selected=true]:bg-sunken">
                      <Gavel className="size-4 shrink-0 text-ink-subtle" aria-hidden />
                      <span className="min-w-0 flex-1 truncate">{row.text}</span>
                      <span className="shrink-0 text-xs text-ink-subtle">{row.agencyName}</span>
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
            </Command.List>
            <div className="flex items-center gap-3 border-t border-line px-4 py-2 text-xs text-ink-subtle">
              <span><kbd className="font-sans font-semibold">↑↓</kbd> 이동</span>
              <span><kbd className="font-sans font-semibold">Enter</kbd> 열기</span>
              <span><kbd className="font-sans font-semibold">Esc</kbd> 닫기</span>
            </div>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
