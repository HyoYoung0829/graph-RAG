"use client";

import { AlertTriangle, Clock3, Copy, FileWarning, Quote } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { FINDING_KIND_LABEL, formatDate } from "@/domain/labels";
import type { Finding, Recommendation } from "@/domain/types";

import { BackLink, DocumentKindBadge, FindingKindBadge, ImplementationBadge, ProcessingBadge } from "./shared";

type Extracted = { kind: "finding"; item: Finding } | { kind: "recommendation"; item: Recommendation };

function scrollToParagraph(id: string) {
  const target = document.getElementById(id);
  if (!target) return;
  target.scrollIntoView({ block: "center", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  target.focus({ preventScroll: true });
}

export function ReportReader({ id }: { id: string }) {
  const params = useSearchParams();
  const [copyStatus, setCopyStatus] = useState("");
  const citedParagraphId = params.get("p");
  const [activeParagraphId, setActiveParagraphId] = useState<string | null>(citedParagraphId);
  const { resource, retry } = useResource(`report-${id}`, (options) => dataSource.getReport(id, options));

  const extractedByParagraph = useMemo(() => {
    const map = new Map<string, Extracted[]>();
    if (resource.status !== "ready" || !resource.data) return map;
    const add = (paragraphId: string, entry: Extracted) => map.set(paragraphId, [...(map.get(paragraphId) ?? []), entry]);
    resource.data.findings.forEach((item) => add(item.paragraphId, { kind: "finding", item }));
    resource.data.recommendations.forEach((item) => add(item.paragraphId, { kind: "recommendation", item }));
    return map;
  }, [resource]);

  useEffect(() => {
    if (resource.status === "ready" && citedParagraphId) requestAnimationFrame(() => scrollToParagraph(citedParagraphId));
  }, [resource.status, citedParagraphId]);

  const [visiblePage, setVisiblePage] = useState<string>("");
  useEffect(() => {
    if (resource.status !== "ready") return;
    const headings = Array.from(window.document.querySelectorAll<HTMLElement>(".report-sheet section[id]"));
    let frame = 0;
    function updatePage() {
      const current = headings.filter(section => section.getBoundingClientRect().top <= 160).at(-1) ?? headings[0];
      if (current) setVisiblePage(current.id);
    }
    function onScroll() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(updatePage);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, {passive:true});
    return () => { cancelAnimationFrame(frame); window.removeEventListener("scroll", onScroll); };
  }, [resource.status,id]);

  if (resource.status === "loading") {
    return (
      <div aria-busy="true" className="space-y-4">
        <p role="status" className="sr-only">보고서를 불러오는 중입니다…</p>
        <div className="skeleton h-8 w-1/2" />
        <div className="skeleton h-96 w-full" />
      </div>
    );
  }
  if (resource.status === "error") return <StateMessage tone="error" title="보고서를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;
  if (!resource.data) return <StateMessage tone="empty" title="보고서를 찾을 수 없습니다"><Link href="/reports" className="font-semibold text-action hover:underline">보고서 목록으로 돌아가기</Link></StateMessage>;

  const { document, pages, incidents, findings, recommendations, agencies } = resource.data;
  const agencyName = (agencyId: string) => agencies.find((agency) => agency.id === agencyId)?.name ?? agencyId;
  const select = (paragraphId: string) => {
    setCopyStatus("");
    setActiveParagraphId(paragraphId);
    scrollToParagraph(paragraphId);
  };

  const selectedPage = pages.find(page => page.paragraphs.some(p => p.id === activeParagraphId));
  const selectedParagraph = selectedPage?.paragraphs.find(p => p.id === activeParagraphId);
  async function copySource() {
    if (!selectedPage || !selectedParagraph) return;
    const url = new URL(window.location.href);
    url.searchParams.set("p", selectedParagraph.id);
    url.hash = "";
    try {
      await navigator.clipboard.writeText(`“${selectedParagraph.text}”\n${document.title} · ${document.reportNumber} · ${selectedPage.page}쪽\n${url.href}`);
      setCopyStatus("원문과 출처 링크를 복사했습니다.");
    } catch { setCopyStatus("복사 권한을 확인해 주세요."); }
  }

  return (
    <div>
      <BackLink href="/reports">보고서 목록</BackLink>
      <header className="mt-3 border-b border-line pb-6">
        <p className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
          <span className="font-mono">{document.reportNumber}</span>
          <DocumentKindBadge kind={document.kind} />
          <ProcessingBadge status={document.processing.status} />
          <span className="tabular">{formatDate(document.publishedAt)} 공개 · {document.pageCount}쪽</span>
        </p>
        <h1 className="mt-2 text-[1.625rem] font-bold tracking-[-0.035em] sm:text-[1.875rem]">{document.title}</h1>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-ink-muted">
          다룬 사건
          {incidents.map((incident) => (
            <Link key={incident.id} href={`/incidents/${incident.id}`} className="inline-flex items-center gap-1.5 rounded-lg bg-surface px-2 py-1 font-medium text-ink ring-1 ring-line hover:ring-line-strong">
              <span className="font-mono text-xs text-ink-subtle">{incident.code}</span>
              {incident.title}
            </Link>
          ))}
        </p>
        {document.processing.status === "failed" && (
          <p role="alert" className="mt-4 flex items-start gap-2 rounded-xl bg-danger-soft px-4 py-3 text-sm text-ink ring-1 ring-inset ring-danger/20">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden />
            처리에 실패해 답변과 지식 그래프에 쓰이지 않는 보고서입니다. {document.processing.error}
          </p>
        )}
        {document.processing.status === "graph_pending" && (
          <p className="mt-4 flex items-start gap-2 rounded-xl bg-new-soft px-4 py-3 text-sm text-ink ring-1 ring-inset ring-new/20">
            <Clock3 className="mt-0.5 size-4 shrink-0 text-new" aria-hidden />
            원문 검색에는 반영되었지만 아직 지식 그래프에 반영되지 않았습니다. 추출 결과가 나오면 오른쪽에 표시됩니다.
          </p>
        )}
      </header>

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-[11rem_minmax(0,1fr)] xl:grid-cols-[11rem_minmax(0,1fr)_21rem]">
        <nav aria-label="쪽 목차" className="hidden lg:sticky lg:top-6 lg:block">
          <p className="text-xs font-semibold text-ink-subtle">목차</p>
          <ol className="mt-2 space-y-0.5 text-sm">
            {pages.map((page) => (
              <li key={page.page}>
                <a aria-current={visiblePage === `page-${page.page}` ? "location" : undefined} href={`#page-${page.page}`} className="flex gap-2 rounded-lg px-2 py-1.5 text-ink-muted hover:bg-surface hover:text-ink">
                  <span className="tabular text-ink-subtle">{page.page}</span>
                  {page.heading}
                </a>
              </li>
            ))}
          </ol>
          <p className="mt-4 flex items-start gap-1.5 text-xs leading-5 text-ink-subtle">
            <FileWarning className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            예시 문서라 원문 PDF가 없습니다.
          </p>
        </nav>

        <article aria-label="보고서 본문" className="report-sheet min-w-0 rounded-2xl bg-surface px-5 py-6 shadow-[var(--shadow-card)] ring-1 ring-line sm:px-10 sm:py-8">
          {pages.map((page) => (
            <section key={page.page} id={`page-${page.page}`} aria-labelledby={`page-${page.page}-heading`} className="scroll-mt-6 border-b border-dashed border-line pb-6 pt-6 first:pt-0 last:border-0 last:pb-0">
              <h2 id={`page-${page.page}-heading`} className="flex items-baseline gap-2 text-base font-bold">
                <span className="tabular text-xs font-semibold text-ink-subtle">{page.page}쪽</span>
                {page.heading}
              </h2>
              <div className="mt-3 space-y-3">
                {page.paragraphs.map((paragraph) => {
                  const extracted = extractedByParagraph.get(paragraph.id) ?? [];
                  const cited = paragraph.id === citedParagraphId;
                  const active = paragraph.id === activeParagraphId;
                  return (
                    <div key={paragraph.id} className={extracted.length || cited ? "annotated-passage" : undefined}>
                      {(cited || extracted.length > 0) && (
                        <p className="mb-1 flex flex-wrap items-center gap-1.5 text-[0.6875rem] font-semibold text-ink-subtle">
                          {cited && <span className="inline-flex items-center gap-1 text-action"><Quote className="size-3" aria-hidden />답변이 인용한 문단</span>}
                          {extracted.map((entry) => (
                            <span key={entry.item.id} className="text-ink-subtle">{entry.kind === "finding" ? `${FINDING_KIND_LABEL[entry.item.kind]}` : "안전권고"}</span>
                          ))}
                        </p>
                      )}
                      <p
                        id={paragraph.id}
                        tabIndex={-1}
                        className={cn(
                          "rounded-md text-[0.9375rem] leading-8 outline-none transition-colors",
                          (cited || active) && "highlight-flash -mx-2 bg-action-soft px-2 py-1 ring-1 ring-action/30",
                        )}
                      >
                        {paragraph.text}
                      </p>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </article>

        <aside aria-labelledby="extracted-heading" className="source-index rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line lg:col-span-2 xl:sticky xl:top-6 xl:col-span-1">
          <div className="border-b border-line px-5 py-4">
            {selectedParagraph && <div className="source-action"><button type="button" onClick={copySource}><Copy size={14} />선택 문단 인용 복사</button><span role="status">{copyStatus}</span></div>}
            <h2 id="extracted-heading" className="text-sm font-semibold">원문 근거 색인</h2>
            <p className="mt-1 text-xs leading-5 text-ink-subtle">조사 결과나 권고를 선택하면 해당 문단이 표시됩니다.</p>
          </div>
          <div className="space-y-5 px-5 py-4">
            <section aria-label="조사 결과">
              <h3 className="text-xs font-semibold text-ink-subtle">조사 결과 {findings.length}</h3>
              {findings.length === 0 && <p className="mt-1.5 text-sm text-ink-muted">없음</p>}
              <ul className="mt-1.5 space-y-1.5">
                {findings.map((finding) => (
                  <li key={finding.id}>
                    <button type="button" onClick={() => select(finding.paragraphId)} className={cn("w-full rounded-lg px-3 py-2 text-left ring-1 transition-colors", activeParagraphId === finding.paragraphId ? "bg-action-soft ring-action/30" : "ring-line hover:bg-paper")}>
                      <span className="flex flex-wrap items-center gap-1.5"><FindingKindBadge kind={finding.kind} />{finding.superseded && <Badge tone="info">후속 보고서에서 바뀜</Badge>}</span>
                      <span className="mt-1 block text-[0.8125rem] font-medium leading-5">{finding.text}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
            <section aria-label="안전권고">
              <h3 className="text-xs font-semibold text-ink-subtle">안전권고 {recommendations.length}</h3>
              {recommendations.length === 0 && <p className="mt-1.5 text-sm text-ink-muted">없음</p>}
              <ul className="mt-1.5 space-y-1.5">
                {recommendations.map((recommendation) => (
                  <li key={recommendation.id}>
                    <button type="button" onClick={() => select(recommendation.paragraphId)} className={cn("w-full rounded-lg px-3 py-2 text-left ring-1 transition-colors", activeParagraphId === recommendation.paragraphId ? "bg-action-soft ring-action/30" : "ring-line hover:bg-paper")}>
                      <span className="flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
                        <span className="font-mono">{recommendation.code}</span>
                        <ImplementationBadge value={recommendation.implementation} />
                      </span>
                      <span className="mt-1 block text-[0.8125rem] font-medium leading-5">{recommendation.text}</span>
                      <span className="mt-0.5 block text-xs text-ink-subtle">대상 기관 · {agencyName(recommendation.agencyId)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </aside>
      </div>
    </div>
  );
}
