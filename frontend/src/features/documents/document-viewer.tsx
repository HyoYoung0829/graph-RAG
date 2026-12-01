"use client";

import { ArrowLeft, ChevronLeft, ChevronRight, FileWarning, Quote } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { IncidentMarker } from "@/components/ui/incident-marker";
import { cn } from "@/components/ui/cn";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { formatDate } from "@/domain/labels";

export function DocumentViewer({ documentId }: { documentId: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const highlightedParagraphId = searchParams.get("p");
  const requestedPage = Number(searchParams.get("page") ?? "1");
  const { resource, retry } = useResource(`document-${documentId}`, (options) => dataSource.getDocument(documentId, options));
  const highlightRef = useRef<HTMLParagraphElement>(null);

  const pageCount = resource.status === "ready" && resource.data ? resource.data.pages.length : 0;
  const pageNumber = Number.isInteger(requestedPage) && requestedPage >= 1 && requestedPage <= pageCount ? requestedPage : 1;

  useEffect(() => {
    if (resource.status !== "ready" || !highlightRef.current) return;
    highlightRef.current.scrollIntoView({ block: "center", behavior: "auto" });
    highlightRef.current.focus({ preventScroll: true });
  }, [resource.status, pageNumber, highlightedParagraphId]);

  function goToPage(page: number) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("page", String(page));
    router.replace(`${pathname}?${params}`, { scroll: false });
  }

  if (resource.status === "loading") return <p role="status" className="text-sm text-ink-muted">문서를 불러오는 중입니다…</p>;
  if (resource.status === "error") {
    return <StateMessage tone="error" title="문서를 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;
  }
  if (!resource.data) {
    return (
      <StateMessage tone="empty" title="문서를 찾을 수 없습니다">
        <p>수집 자료에 없는 문서입니다. <Link href="/documents" className="font-medium text-action underline">수집 자료 목록</Link>에서 다시 선택하세요.</p>
      </StateMessage>
    );
  }

  const { document, pages, incidents } = resource.data;
  const page = pages.find((item) => item.page === pageNumber) ?? pages[0];

  return (
    <article aria-labelledby="document-title" className="mx-auto max-w-3xl">
      <button
        type="button"
        onClick={() => (window.history.length > 1 ? router.back() : router.push("/documents"))}
        className="inline-flex h-8 items-center gap-1 rounded-md pr-2 text-sm font-medium text-ink-muted hover:text-ink"
      >
        <ArrowLeft className="size-4" aria-hidden />
        이전 화면으로
      </button>

      <header className="mt-3 border-b border-line pb-5">
        <p className="text-xs font-medium text-ink-subtle">
          {document.reportNumber}
          <span className="mx-1.5" aria-hidden>·</span>
          {document.kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"}
          <span className="mx-1.5" aria-hidden>·</span>
          <span className="tabular">{formatDate(document.publishedAt)} 공개</span>
        </p>
        <h1 id="document-title" className="mt-1 text-xl font-semibold tracking-[-0.02em] sm:text-2xl">{document.title}</h1>
        <ul className="mt-3 space-y-1 text-sm">
          {incidents.map((incident) => (
            <li key={incident.id} className="flex flex-wrap items-center gap-1.5">
              <IncidentMarker incident={incident} decorative />
              {incident.title}
              <span className="tabular text-xs text-ink-subtle">{formatDate(incident.occurredAt)} 발생 · {incident.category}</span>
            </li>
          ))}
        </ul>
        {document.originUrl ? (
          <a href={document.originUrl} target="_blank" rel="noreferrer" className="mt-3 inline-block text-sm font-medium text-action underline">
            원문 PDF 열기
          </a>
        ) : (
          <p className="mt-3 flex items-center gap-1.5 text-xs text-ink-subtle">
            <FileWarning className="size-3.5" aria-hidden />
            예시 문서라 원문 PDF가 없습니다. 실제 자료를 연결하면 이 자리에 원문 링크와 쪽 위치가 표시됩니다.
          </p>
        )}
      </header>

      <nav aria-label="쪽 이동" className="mt-4 flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => goToPage(pageNumber - 1)}
          disabled={pageNumber <= 1}
          className="inline-flex size-9 items-center justify-center rounded-md border border-line bg-surface text-ink-muted hover:bg-sunken disabled:opacity-40"
          aria-label="이전 쪽"
        >
          <ChevronLeft className="size-4" aria-hidden />
        </button>
        {pages.map((item) => (
          <button
            key={item.page}
            type="button"
            onClick={() => goToPage(item.page)}
            aria-current={item.page === pageNumber ? "page" : undefined}
            className={cn(
              "inline-flex h-9 min-w-9 items-center justify-center rounded-md border px-2 text-sm tabular",
              item.page === pageNumber ? "border-action bg-action font-semibold text-white" : "border-line bg-surface hover:bg-sunken",
            )}
          >
            {item.page}
            <span className="sr-only">쪽 · {item.heading}</span>
          </button>
        ))}
        <button
          type="button"
          onClick={() => goToPage(pageNumber + 1)}
          disabled={pageNumber >= pages.length}
          className="inline-flex size-9 items-center justify-center rounded-md border border-line bg-surface text-ink-muted hover:bg-sunken disabled:opacity-40"
          aria-label="다음 쪽"
        >
          <ChevronRight className="size-4" aria-hidden />
        </button>
        <span className="ml-1 text-sm tabular text-ink-muted" aria-live="polite">{pageNumber} / {pages.length}쪽</span>
      </nav>

      <section aria-labelledby="page-heading" className="mt-4 rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line px-5 py-6 sm:px-8 sm:py-8">
        <h2 id="page-heading" className="text-base font-semibold">
          <span className="mr-2 tabular text-ink-subtle">{page.page}쪽</span>
          {page.heading}
        </h2>
        <div className="mt-4 space-y-4">
          {page.paragraphs.map((paragraph) => {
            const highlighted = paragraph.id === highlightedParagraphId;
            return (
              <div key={paragraph.id}>
                {highlighted && (
                  <p className="mb-1 flex items-center gap-1 text-xs font-semibold text-sample">
                    <Quote className="size-3.5" aria-hidden />
                    답변이 인용한 문단
                  </p>
                )}
                <p
                  ref={highlighted ? highlightRef : undefined}
                  tabIndex={highlighted ? -1 : undefined}
                  className={cn(
                    "text-[0.9375rem] leading-8",
                    highlighted && "highlight-flash -mx-2 rounded-md bg-sample-soft px-2 py-1 outline-none ring-1 ring-sample-line",
                  )}
                >
                  {paragraph.text}
                </p>
              </div>
            );
          })}
        </div>
      </section>
    </article>
  );
}
