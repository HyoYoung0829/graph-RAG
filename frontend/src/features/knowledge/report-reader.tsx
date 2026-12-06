"use client";

import { Copy } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { api, unwrap, type Chunk, type ReportDetail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { useResource } from "@/components/use-resource";
import { formatDate, formatPages } from "@/domain/labels";

import { Card, DetailState, Fact, GraphLink, ReportKindBadge } from "./shared";

type Extracted = { kind: "원인" | "권고"; id: string; label: string; text: string };

/** 절 경로의 첫 단계(예: "1. 개요")로 묶는다. */
function topSection(chunk: Chunk) {
  return (chunk.section_path ?? "절 정보 없음").split(" > ")[0];
}

function Body({ data, focusChunkId }: { data: ReportDetail; focusChunkId: string | null }) {
  const { report, incident, chunks, causes, recommendations } = data;
  const [active, setActive] = useState<string | null>(focusChunkId);

  // 원인·권고가 근거로 삼은 청크에 표시를 단다.
  const extracted = useMemo(() => {
    const map = new Map<string, Extracted[]>();
    const add = (chunkId: string, item: Extracted) => map.set(chunkId, [...(map.get(chunkId) ?? []), item]);
    causes.forEach((c) => c.evidence_chunk_ids.forEach((id) => add(id, { kind: "원인", id: c.cause_id, label: c.kind ?? "원인", text: c.text })));
    recommendations.forEach((r) => r.evidence_chunk_ids.forEach((id) => add(id, { kind: "권고", id: r.rec_id, label: r.number ?? "권고", text: r.text })));
    return map;
  }, [causes, recommendations]);

  const sections = useMemo(() => {
    const out: { title: string; chunks: Chunk[] }[] = [];
    for (const chunk of chunks) {
      const title = topSection(chunk);
      if (out.at(-1)?.title === title) out.at(-1)!.chunks.push(chunk);
      else out.push({ title, chunks: [chunk] });
    }
    return out;
  }, [chunks]);

  const [copyStatus, setCopyStatus] = useState("");
  const [visibleSection, setVisibleSection] = useState(0);
  const selected = chunks.find((chunk) => chunk.chunk_id === active) ?? null;

  // 지금 읽고 있는 절을 목차에 표시한다.
  useEffect(() => {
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
  }, [sections]);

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

  const go = (chunkId: string) => {
    setCopyStatus("");
    setActive(chunkId);
    document.getElementById(chunkId)?.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  useEffect(() => {
    if (!focusChunkId) return;
    const frame = requestAnimationFrame(() => document.getElementById(focusChunkId)?.scrollIntoView({ block: "center" }));
    return () => cancelAnimationFrame(frame);
  }, [focusChunkId]);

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
        {focusChunkId && !chunks.some((chunk) => chunk.chunk_id === focusChunkId) && (
          <p className="mt-2 text-sm text-danger">요청한 원문 위치({focusChunkId})가 이 보고서에 없습니다.</p>
        )}
      </header>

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
                const highlighted = chunk.chunk_id === active || chunk.chunk_id === focusChunkId;
                return (
                  <div
                    key={chunk.chunk_id}
                    id={chunk.chunk_id}
                    onClick={() => {
                      setCopyStatus("");
                      setActive(chunk.chunk_id);
                    }}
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
          <Card className="source-index px-5 py-4">
            {selected && (
              <div className="source-action">
                <button type="button" onClick={copySource}><Copy size={14} aria-hidden />선택 청크 인용 복사</button>
                <span role="status">{copyStatus}</span>
              </div>
            )}
            <h2 className="text-sm font-semibold">원문 근거 색인</h2>
            <p className="mt-1 text-xs text-ink-subtle">원인이나 권고를 고르면 근거 청크로 이동합니다. 본문의 청크를 눌러도 고를 수 있습니다.</p>
            <h3 className="mt-3 text-xs font-semibold text-ink-subtle">원인 {causes.length}</h3>
            <ul className="mt-1.5 space-y-1.5">
              {causes.map((cause) => (
                <li key={cause.cause_id}>
                  <button type="button" disabled={!cause.evidence_chunk_ids[0]} onClick={() => go(cause.evidence_chunk_ids[0])} className="w-full rounded-lg px-3 py-2 text-left ring-1 ring-line hover:bg-paper disabled:cursor-default">
                    <Badge tone={cause.kind === "주원인" ? "accent" : "outline"}>{cause.kind ?? "원인"}</Badge>
                    <span className="mt-1 block text-[0.8125rem] leading-5">{cause.text}</span>
                  </button>
                </li>
              ))}
            </ul>
            <h3 className="mt-4 text-xs font-semibold text-ink-subtle">안전권고 {recommendations.length}</h3>
            <ul className="mt-1.5 space-y-1.5">
              {recommendations.map((rec) => (
                <li key={rec.rec_id} className="rounded-lg ring-1 ring-line">
                  <button type="button" disabled={!rec.evidence_chunk_ids[0]} onClick={() => go(rec.evidence_chunk_ids[0])} className="w-full px-3 py-2 text-left hover:bg-paper disabled:cursor-default">
                    <span className="flex flex-wrap items-center gap-1.5 text-xs">
                      {rec.number && <span className="font-mono font-semibold">{rec.number}</span>}
                      {rec.urgent && <Badge tone="danger">긴급</Badge>}
                    </span>
                    <span className="mt-1 block text-[0.8125rem] leading-5">{rec.text}</span>
                    <span className="mt-0.5 block text-xs text-ink-subtle">받은 기관 · {rec.recipients.map((r) => r.name).join(", ") || "없음"}</span>
                  </button>
                  <Link href={`/recommendations/${encodeURIComponent(rec.rec_id)}`} className="block border-t border-line px-3 py-1.5 text-xs font-semibold text-action hover:underline">이행 상태 보기</Link>
                </li>
              ))}
            </ul>
          </Card>
        </aside>
      </div>
    </div>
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
