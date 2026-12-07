"use client";

import { Copy, ExternalLink, RotateCw } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { ApiError, api, unwrap, type Chunk, type ReportDetail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { useResource } from "@/components/use-resource";
import { formatDate, formatPages } from "@/domain/labels";

import { isExpiredSignature, pdfPageSrc } from "./report-pdf";
import { Card, DetailState, Fact, GraphLink, ReportKindBadge } from "./shared";

type Extracted = { kind: "원인" | "권고"; id: string; label: string; text: string };
type Tab = "pdf" | "text";
type PdfState =
  | { status: "loading" }
  | { status: "ready"; url: string; pageCount: number | null }
  | { status: "error"; message: string };

/** 절 경로의 첫 단계(예: "1. 개요")로 묶는다. */
function topSection(chunk: Chunk) {
  return (chunk.section_path ?? "절 정보 없음").split(" > ")[0];
}

function groupSections(chunks: Chunk[]) {
  const out: { title: string; chunks: Chunk[] }[] = [];
  for (const chunk of chunks) {
    const title = topSection(chunk);
    if (out.at(-1)?.title === title) out.at(-1)!.chunks.push(chunk);
    else out.push({ title, chunks: [chunk] });
  }
  return out;
}

/**
 * 원문 PDF. 서명 URL을 받아 PDF를 한 번 내려받고 blob 주소로 보여 준다.
 * 쪽 이동은 메모리에서 다시 열어 빠르고, 내장 뷰어가 첫 로드 중 #page를 놓치는 일이 없다.
 * 내려받을 때 서명이 만료돼 거절되면 서명 URL을 한 번 새로 받아 다시 받는다.
 */
async function loadPdf(reportId: string, signal: AbortSignal) {
  const sign = () => unwrap(api.GET("/api/reports/{report_id}/pdf", { params: { path: { report_id: reportId } }, signal }));
  let meta = await sign();
  let res = await fetch(meta.url, { signal });
  if (isExpiredSignature(res.status)) {
    meta = await sign();
    res = await fetch(meta.url, { signal });
  }
  if (!res.ok) throw new ApiError(res.status, `Storage에서 원문 PDF를 받지 못했습니다 (HTTP ${res.status})`);
  const blob = await res.blob();
  return { blobUrl: URL.createObjectURL(new Blob([blob], { type: "application/pdf" })), pageCount: meta.page_count ?? null };
}

function useReportPdf(reportId: string): { state: PdfState; retry: () => void } {
  const { resource, retry } = useResource(`report-pdf|${reportId}`, (signal) => loadPdf(reportId, signal));
  const blobUrl = resource.status === "ready" ? resource.data.blobUrl : null;
  // 쓰지 않게 된 blob은 풀어 준다. 개발 모드(StrictMode)가 효과를 껐다 바로 켜면 해제를 취소한다.
  const revokes = useRef(new Map<string, number>());
  useEffect(() => {
    if (!blobUrl) return;
    const timers = revokes.current;
    window.clearTimeout(timers.get(blobUrl));
    return () => {
      timers.set(blobUrl, window.setTimeout(() => {
        URL.revokeObjectURL(blobUrl);
        timers.delete(blobUrl);
      }, 0));
    };
  }, [blobUrl]);
  const state: PdfState =
    resource.status === "ready"
      ? { status: "ready", url: resource.data.blobUrl, pageCount: resource.data.pageCount }
      : resource.status === "error"
        ? { status: "error", message: resource.message }
        : { status: "loading" };
  return { state, retry };
}

function Body({ data, focusChunkId }: { data: ReportDetail; focusChunkId: string | null }) {
  const { report, incident, chunks, causes, recommendations } = data;
  const pdf = useReportPdf(report.report_id);
  const [tab, setTab] = useState<Tab>("pdf");
  // PDF를 못 받으면 본문 텍스트로 자동 전환한다(다시 받으면 고른 탭으로 돌아간다).
  const shown: Tab = pdf.state.status === "error" ? "text" : tab;
  const [active, setActive] = useState<string | null>(focusChunkId);
  // 색인에서 고른 항목(원인·권고 ID 또는 청크 ID). 같은 청크를 근거로 둔 다른 항목까지 강조하지 않는다.
  const [picked, setPicked] = useState<string | null>(focusChunkId);
  const byId = useMemo(() => new Map(chunks.map((chunk) => [chunk.chunk_id, chunk])), [chunks]);
  // 같은 쪽을 다시 눌러도 이동하도록 이동 횟수를 함께 둔다.
  const [nav, setNav] = useState({ page: (focusChunkId && byId.get(focusChunkId)?.page_start) || 1, n: 0 });

  // 원인·권고가 근거로 삼은 청크에 표시를 단다.
  const extracted = useMemo(() => {
    const map = new Map<string, Extracted[]>();
    const add = (chunkId: string, item: Extracted) => map.set(chunkId, [...(map.get(chunkId) ?? []), item]);
    causes.forEach((c) => c.evidence_chunk_ids.forEach((id) => add(id, { kind: "원인", id: c.cause_id, label: c.kind ?? "원인", text: c.text })));
    recommendations.forEach((r) => r.evidence_chunk_ids.forEach((id) => add(id, { kind: "권고", id: r.rec_id, label: r.number ?? "권고", text: r.text })));
    return map;
  }, [causes, recommendations]);

  const sections = useMemo(() => groupSections(chunks), [chunks]);

  const [copyStatus, setCopyStatus] = useState("");
  const [visibleSection, setVisibleSection] = useState(0);
  const selected = active ? byId.get(active) ?? null : null;

  // 지금 읽고 있는 절을 목차에 표시한다(본문 텍스트 탭).
  useEffect(() => {
    if (shown !== "text") return;
    const nodes = Array.from(document.querySelectorAll<HTMLElement>(".report-sheet section[data-index]"));
    let frame = 0;
    const update = () => {
      const current = nodes.filter((node) => node.getBoundingClientRect().top <= 160).at(-1) ?? nodes[0];
      if (current) setVisibleSection(Number(current.dataset.index));
    };
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(update);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
    };
  }, [sections, shown]);

  async function copySource() {
    if (!selected) return;
    const url = new URL(window.location.href);
    url.searchParams.set("chunk", selected.chunk_id);
    url.hash = selected.chunk_id;
    const where = [report.title, report.report_no ?? report.report_id, formatPages(selected.page_start, selected.page_end)].join(" · ");
    try {
      await navigator.clipboard.writeText(`“${selected.text}”\n${where}\n${url.href}`);
      setCopyStatus("원문과 출처 링크를 복사했습니다.");
    } catch {
      setCopyStatus("복사 권한을 확인해 주세요.");
    }
  }

  /** 청크를 고른다: 색인에서 강조하고, PDF는 그 쪽으로, 본문 텍스트는 그 청크로 옮긴다. */
  const go = (chunkId: string, item: string = chunkId) => {
    setCopyStatus("");
    setActive(chunkId);
    setPicked(item);
    const chunk = byId.get(chunkId);
    if (chunk?.page_start) setNav((prev) => ({ page: chunk.page_start!, n: prev.n + 1 }));
    if (shown === "text") document.getElementById(chunkId)?.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  /** 탭을 바꾼다. 본문 텍스트로 가면 고른 청크를 보인다. */
  const switchTab = (next: Tab) => {
    setTab(next);
    if (next === "text" && active) {
      requestAnimationFrame(() => requestAnimationFrame(() => document.getElementById(active)?.scrollIntoView({ block: "center" })));
    }
  };

  // PDF를 못 받아 본문 텍스트로 넘어왔으면 ?chunk=(답 화면의 "보고서에서 보기")의 청크를 보인다.
  const fellBack = pdf.state.status === "error";
  useEffect(() => {
    if (!focusChunkId || !fellBack) return;
    const frame = requestAnimationFrame(() => document.getElementById(focusChunkId)?.scrollIntoView({ block: "center" }));
    return () => cancelAnimationFrame(frame);
  }, [focusChunkId, fellBack]);

  const pdfSrc = pdf.state.status === "ready" ? pdfPageSrc(pdf.state.url, nav.page, pdf.state.pageCount ?? report.page_count) : null;

  const info = (
    <Card className="px-5 py-4">
      <dl className="divide-y divide-line">
        <Fact label="공개일"><span className="tabular" title={report.published_basis ?? undefined}>{formatDate(report.published_date)}</span></Fact>
        <Fact label="공개일 근거">{report.published_basis ?? "-"}</Fact>
        <Fact label="사고 발생일"><span className="tabular">{formatDate(report.accident_date)}</span></Fact>
        <Fact label="쪽 수">{report.page_count ?? "-"}</Fact>
        <Fact label="청크">{report.chunk_count}</Fact>
        {incident && <Fact label="사고"><Link href={`/incidents/${incident.incident_id}`} className="hover:underline">{incident.title}</Link></Fact>}
      </dl>
      <div className="mt-3 border-t border-line pt-3"><GraphLink label="Report" nodeKey={report.report_id}>이 보고서 주변 그래프</GraphLink></div>
    </Card>
  );

  const pageOf = (chunkId: string | undefined) => {
    const chunk = chunkId ? byId.get(chunkId) : undefined;
    return chunk?.page_start ? <span className="tabular text-ink-subtle"> · {chunk.page_start}쪽</span> : null;
  };
  // 원인·권고는 직접 골랐거나, 청크를 골랐는데 그 청크가 근거일 때 강조한다.
  const isActive = (item: string, ids: string[]) => picked === item || (!!active && picked === active && ids.includes(active));

  const sourceIndex = (
    <Card className="source-index px-5 py-4">
      {selected && (
        <div className="source-action">
          <button type="button" onClick={copySource}><Copy size={14} aria-hidden />선택 청크 인용 복사</button>
          <span role="status">{copyStatus}</span>
        </div>
      )}
      <h2 className="text-sm font-semibold">원문 근거 색인</h2>
      <p className="mt-1 text-xs text-ink-subtle">
        {shown === "pdf" ? "원인·권고·청크를 고르면 PDF가 근거 쪽으로 이동합니다." : "원인이나 권고를 고르면 근거 청크로 이동합니다. 본문의 청크를 눌러도 고를 수 있습니다."}
      </p>
      <h3 className="mt-3 text-xs font-semibold text-ink-subtle">원인 {causes.length}</h3>
      <ul className="mt-1.5 space-y-1.5">
        {causes.map((cause) => (
          <li key={cause.cause_id}>
            <button type="button" disabled={!cause.evidence_chunk_ids[0]} onClick={() => go(cause.evidence_chunk_ids[0], cause.cause_id)} className={cn("w-full rounded-lg px-3 py-2 text-left ring-1 ring-line hover:bg-paper disabled:cursor-default", isActive(cause.cause_id, cause.evidence_chunk_ids) && "bg-action-soft")}>
              <Badge tone={cause.kind === "주원인" ? "accent" : "outline"}>{cause.kind ?? "원인"}</Badge>
              {pageOf(cause.evidence_chunk_ids[0])}
              <span className="mt-1 block text-[0.8125rem] leading-5">{cause.text}</span>
            </button>
          </li>
        ))}
      </ul>
      <h3 className="mt-4 text-xs font-semibold text-ink-subtle">안전권고 {recommendations.length}</h3>
      <ul className="mt-1.5 space-y-1.5">
        {recommendations.map((rec) => (
          <li key={rec.rec_id} className="rounded-lg ring-1 ring-line">
            <button type="button" disabled={!rec.evidence_chunk_ids[0]} onClick={() => go(rec.evidence_chunk_ids[0], rec.rec_id)} className={cn("w-full px-3 py-2 text-left hover:bg-paper disabled:cursor-default", isActive(rec.rec_id, rec.evidence_chunk_ids) && "bg-action-soft")}>
              <span className="flex flex-wrap items-center gap-1.5 text-xs">
                {rec.number && <span className="font-mono font-semibold">{rec.number}</span>}
                {rec.urgent && <Badge tone="danger">긴급</Badge>}
                {pageOf(rec.evidence_chunk_ids[0])}
              </span>
              <span className="mt-1 block text-[0.8125rem] leading-5">{rec.text}</span>
              <span className="mt-0.5 block text-xs text-ink-subtle">받은 기관 · {rec.recipients.map((r) => r.name).join(", ") || "없음"}</span>
            </button>
            <Link href={`/recommendations/${encodeURIComponent(rec.rec_id)}`} className="block border-t border-line px-3 py-1.5 text-xs font-semibold text-action hover:underline">이행 상태 보기</Link>
          </li>
        ))}
      </ul>
    </Card>
  );

  return (
    <div className="space-y-6">
      <header className="case-heading">
        <p className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
          <Link href="/reports" className="hover:underline">보고서</Link>
          <span aria-hidden>/</span>
          <span className="font-mono">{report.report_no ?? report.report_id}</span>
          <ReportKindBadge kind={report.report_kind} />
        </p>
        <h1 className="mt-2 text-[1.625rem] font-bold tracking-[-0.035em] sm:text-[1.875rem]">{report.title}</h1>
        {focusChunkId && !byId.has(focusChunkId) && (
          <p className="mt-2 text-sm text-danger">요청한 원문 위치({focusChunkId})가 이 보고서에 없습니다.</p>
        )}
      </header>

      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="보기 방식" className="inline-flex rounded-xl bg-sunken p-1 text-sm">
          {([["pdf", "원문 PDF"], ["text", "본문 텍스트"]] as const).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={shown === value}
              disabled={value === "pdf" && pdf.state.status === "error"}
              onClick={() => switchTab(value)}
              className={cn("rounded-lg px-3.5 py-1.5 font-semibold disabled:cursor-not-allowed disabled:opacity-50", shown === value ? "bg-surface text-ink shadow-[var(--shadow-card)]" : "text-ink-muted hover:text-ink")}
            >
              {label}
            </button>
          ))}
        </div>
        {pdf.state.status === "error" && (
          <p role="alert" className="flex flex-wrap items-center gap-2 text-sm text-danger">
            원문 PDF를 열지 못해 본문 텍스트를 보여 줍니다. 이유: {pdf.state.message}
            <button type="button" onClick={pdf.retry} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-action ring-1 ring-line hover:bg-sunken">
              <RotateCw size={12} aria-hidden />다시 시도
            </button>
          </p>
        )}
        {shown === "pdf" && pdfSrc && (
          <p className="flex items-center gap-3 text-xs text-ink-subtle">
            <span className="tabular" role="status">{nav.page}쪽{selected ? ` · ${selected.section_path ?? ""}` : ""}</span>
            <a href={pdfSrc} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-action hover:underline">
              <ExternalLink size={12} aria-hidden />새 창에서 열기
            </a>
          </p>
        )}
      </div>

      {shown === "pdf" ? (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="min-w-0 lg:sticky lg:top-6">
            {pdfSrc ? (
              <iframe
                // 내장 뷰어는 열린 뒤 주소의 #page만 바꾸면 움직이지 않아, 이동마다 새로 연다(blob이라 메모리에서 바로 열린다).
                key={`${pdfSrc}|${nav.n}`}
                src={pdfSrc}
                title={`${report.title} 원문 PDF`}
                className="h-[calc(100dvh-3rem)] min-h-[52rem] w-full rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line"
              />
            ) : (
              <div className="grid h-[calc(100dvh-3rem)] min-h-[52rem] place-items-center rounded-2xl bg-surface text-sm text-ink-muted ring-1 ring-line">원문 PDF를 내려받는 중…</div>
            )}
          </div>
          <aside aria-label="원문 근거 색인" className="space-y-4">
            {sourceIndex}
            <ChunkList sections={sections} active={active} extracted={extracted} onPick={go} />
            {info}
          </aside>
        </div>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[13rem_minmax(0,1fr)] xl:grid-cols-[13rem_minmax(0,1fr)_20rem]">
          <nav aria-label="절 목차" className="hidden lg:sticky lg:top-6 lg:block">
            <ul className="space-y-0.5 text-sm">
              {sections.map((section, index) => (
                <li key={`${section.title}-${index}`}>
                  <button type="button" aria-current={visibleSection === index ? "location" : undefined} onClick={() => go(section.chunks[0].chunk_id)} className={cn("w-full truncate rounded-lg px-2.5 py-1.5 text-left hover:bg-sunken hover:text-ink", visibleSection === index ? "font-semibold text-action" : "text-ink-muted")} title={section.title}>
                    {section.title}
                  </button>
                </li>
              ))}
            </ul>
          </nav>

          <article aria-label="보고서 본문" className="report-sheet min-w-0 space-y-8 rounded-2xl bg-surface px-5 py-6 shadow-[var(--shadow-card)] ring-1 ring-line sm:px-8">
            {chunks.length === 0 && <p className="text-sm text-ink-muted">본문 청크가 없습니다.</p>}
            {sections.map((section, index) => (
              <section key={`${section.title}-${index}`} data-index={index} aria-label={section.title} className="space-y-3">
                <h2 className="text-base font-bold">{section.title}</h2>
                {section.chunks.map((chunk) => {
                  const marks = extracted.get(chunk.chunk_id) ?? [];
                  const highlighted = chunk.chunk_id === active;
                  return (
                    <div
                      key={chunk.chunk_id}
                      id={chunk.chunk_id}
                      onClick={() => go(chunk.chunk_id)}
                      className={cn("scroll-mt-24 cursor-pointer rounded-lg px-3 py-2", highlighted && "bg-action-soft ring-1 ring-action/30", marks.length > 0 && !highlighted && "border-l-2 border-action/40")}
                    >
                      <p className="flex flex-wrap items-center gap-1.5 text-[0.6875rem] text-ink-subtle">
                        <span>{chunk.section_path}</span>
                        <span className="tabular">· {formatPages(chunk.page_start, chunk.page_end)}</span>
                        {chunk.kind === "table" && <Badge tone="neutral">표</Badge>}
                        {marks.map((mark) => <Badge key={`${mark.kind}-${mark.id}`} tone={mark.kind === "원인" ? "accent" : "warning"}>추출: {mark.kind} {mark.label}</Badge>)}
                      </p>
                      <p className="mt-1 whitespace-pre-wrap text-base leading-8">{chunk.text}</p>
                    </div>
                  );
                })}
              </section>
            ))}
          </article>

          <aside aria-label="보고서 정보와 추출 항목" className="space-y-4 lg:col-span-2 xl:col-span-1 xl:sticky xl:top-6">
            {info}
            {sourceIndex}
          </aside>
        </div>
      )}
    </div>
  );
}

/** PDF 보기 옆의 청크 목록. 고른 청크를 목록 안에서 보이게 둔다. */
function ChunkList({ sections, active, extracted, onPick }: {
  sections: { title: string; chunks: Chunk[] }[];
  active: string | null;
  extracted: Map<string, Extracted[]>;
  onPick: (chunkId: string) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = box.current;
    const item = active ? container?.querySelector<HTMLElement>(`[data-chunk="${CSS.escape(active)}"]`) : null;
    if (!container || !item) return;
    const top = item.offsetTop; // 목록 상자가 relative라 상자 기준 위치다
    if (top < container.scrollTop || top > container.scrollTop + container.clientHeight - item.offsetHeight) {
      container.scrollTo({ top: Math.max(0, top - 48) });
    }
  }, [active]);
  const total = sections.reduce((n, s) => n + s.chunks.length, 0);
  return (
    <Card className="px-5 py-4">
      <h2 className="text-sm font-semibold">본문 청크 <span className="tabular text-ink-subtle">{total}</span></h2>
      <div ref={box} className="relative mt-2 max-h-[26rem] space-y-3 overflow-y-auto pr-1">
        {sections.map((section, index) => (
          <section key={`${section.title}-${index}`} aria-label={section.title}>
            <h3 className="sticky top-0 bg-surface py-1 text-xs font-semibold text-ink-subtle">{section.title}</h3>
            <ul className="space-y-0.5">
              {section.chunks.map((chunk) => {
                const marks = extracted.get(chunk.chunk_id) ?? [];
                return (
                  <li key={chunk.chunk_id}>
                    <button
                      type="button"
                      data-chunk={chunk.chunk_id}
                      aria-current={chunk.chunk_id === active ? "location" : undefined}
                      onClick={() => onPick(chunk.chunk_id)}
                      className={cn("w-full rounded-lg px-2.5 py-1.5 text-left text-[0.8125rem] leading-5 hover:bg-sunken", chunk.chunk_id === active && "bg-action-soft ring-1 ring-action/30")}
                    >
                      <span className="flex flex-wrap items-center gap-1 text-[0.6875rem] text-ink-subtle">
                        <span className="tabular">{formatPages(chunk.page_start, chunk.page_end)}</span>
                        {chunk.kind === "table" && <Badge tone="neutral">표</Badge>}
                        {marks.map((mark) => <Badge key={`${mark.kind}-${mark.id}`} tone={mark.kind === "원인" ? "accent" : "warning"}>{mark.kind} {mark.label}</Badge>)}
                      </span>
                      <span className="line-clamp-2">{chunk.text}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
    </Card>
  );
}

export function ReportReader({ id }: { id: string }) {
  const params = useSearchParams();
  const focusChunkId = params.get("chunk");
  const { resource, retry } = useResource(`report|${id}`, (signal) =>
    unwrap(api.GET("/api/reports/{report_id}", { params: { path: { report_id: id } }, signal })),
  );
  return <DetailState resource={resource} retry={retry} what="보고서">{(data) => <Body data={data} focusChunkId={focusChunkId} />}</DetailState>;
}
