"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { api, unwrap, type RecommendationDetail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { REC_STATUS_DESCRIPTION, TIMELINE_KIND_NAME, formatDate, today } from "@/domain/labels";

import { Card, CauseList, ChunkCard, DetailSection, DetailState, Fact, GraphLink, RecStatusBadge } from "./shared";

function Body({ data, asOf, onAsOf }: { data: RecommendationDetail; asOf: string; onAsOf: (value: string) => void }) {
  const { recommendation: rec, causes, evidence_chunks } = data;
  const status = rec.status;
  const notes = status?.notes.filter((note) => note !== "권고를 다룬 사내 문서가 없다" && !/^\d{4}-\d{2}-\d{2}까지 작성된 사내 문서만 썼다$/.test(note)) ?? [];
  return (
    <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-10">
        <header>
          <p className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
            <Link href="/recommendations" className="hover:underline">안전권고</Link>
            <span aria-hidden>/</span>
            <span className="font-mono">{rec.number ?? rec.rec_id}</span>
            {rec.urgent && <Badge tone="danger">긴급</Badge>}
          </p>
          <h1 className="mt-2 text-xl font-bold leading-8 tracking-[-0.03em] sm:text-2xl sm:leading-9">{rec.text}</h1>
          <p className="mt-2 text-sm text-ink-muted">받은 기관 · {rec.recipients.map((r) => (r.raw_name && r.raw_name !== r.name ? `${r.name}(보고서: ${r.raw_name})` : r.name)).join(", ") || "없음"}</p>
        </header>

        <DetailSection
          id="status"
          title="권고 이행 현황"
          description="선택한 날짜까지의 사내 문서(합성 자료)를 기준으로 보여줍니다."
        >
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex h-9 items-center gap-2 rounded-lg bg-surface px-2.5 text-sm ring-1 ring-line">
              <span className="text-ink-subtle">기준일</span>
              <input type="date" value={asOf} onChange={(event) => event.target.value && onAsOf(event.target.value)} className="bg-transparent tabular outline-none" />
            </label>
            {status && <RecStatusBadge status={status.status} />}
          </div>
          {status && (
            <>
              <p className="mt-3 text-sm text-ink-muted">{status.status === "기록 없음" ? "관련 사내 문서가 없어 이행 여부를 확인할 수 없습니다." : REC_STATUS_DESCRIPTION[status.status]}</p>
              {notes.length > 0 && (
                <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs text-ink-subtle">{notes.map((note) => <li key={note}>{note}</li>)}</ul>
              )}
              {status.timeline.length > 0 && (
                <ol className="mt-4 space-y-0 border-l-2 border-line pl-5">
                  {status.timeline.map((doc, index) => (
                    <li key={`${doc.doc_no}-${index}`} className="relative pb-4 last:pb-0">
                      <span className="absolute -left-[1.6rem] top-1.5 size-2.5 rounded-full bg-ink-subtle ring-4 ring-paper" aria-hidden />
                      <p className="flex flex-wrap items-center gap-1.5 text-xs text-ink-subtle">
                        <span className="tabular font-semibold text-ink">{formatDate(doc.date)}</span>
                        <Badge tone="outline">{TIMELINE_KIND_NAME[doc.kind ?? ""] ?? doc.kind ?? "문서"}</Badge>
                        {doc.verdict && <Badge tone={doc.verdict === "적합" ? "success" : "danger"}>{doc.verdict}</Badge>}
                        {doc.doc_no && <span className="font-mono">{doc.doc_no}</span>}
                        {doc.uncertain && <Badge tone="outline">권고별 범위 미확인</Badge>}
                      </p>
                      <p className="mt-0.5 text-sm">{doc.title ?? "제목 없음"}</p>
                      {doc.scope && <p className="mt-0.5 text-xs text-ink-muted">점검 범위 · {doc.scope}</p>}
                    </li>
                  ))}
                </ol>
              )}
            </>
          )}
        </DetailSection>

        <DetailSection id="causes" title="겨냥한 원인" count={causes.length} description="보고서에서 이 권고가 해결하려는 원인입니다.">
          <CauseList causes={causes} />
        </DetailSection>

        <DetailSection id="evidence" title="원문 근거" count={evidence_chunks.length}>
          <div className="space-y-2">
            {evidence_chunks.length === 0 && <p className="text-sm text-ink-muted">연결된 원문 청크가 없습니다.</p>}
            {evidence_chunks.map((chunk) => <ChunkCard key={chunk.chunk_id} chunk={chunk} reportId={rec.report_id} />)}
          </div>
        </DetailSection>
      </div>

      <aside aria-label="권고 정보" className="xl:sticky xl:top-6">
        <Card className="px-5 py-4">
          <dl className="divide-y divide-line">
            <Fact label="권고 ID"><span className="font-mono text-xs">{rec.rec_id}</span></Fact>
            <Fact label="보고서"><Link href={`/reports/${rec.report_id}`} className="hover:underline">{rec.report_no ?? rec.report_id}</Link></Fact>
            <Fact label="보고서 공개일"><span className="tabular">{formatDate(rec.published_date)}</span></Fact>
            {rec.incident_id && <Fact label="사고"><Link href={`/incidents/${rec.incident_id}`} className="hover:underline">{rec.incident_title ?? rec.incident_id}</Link></Fact>}
            <Fact label="사고 종류">{rec.accident_type ?? "-"}</Fact>
          </dl>
          <div className="mt-3 border-t border-line pt-3"><GraphLink label="Recommendation" nodeKey={rec.rec_id}>이 권고 주변 그래프</GraphLink></div>
        </Card>
      </aside>
    </div>
  );
}

export function RecommendationDetailView({ id }: { id: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const asOf = params.get("as_of") || today();
  const { resource, retry } = useResource(`rec|${id}|${asOf}`, (signal) =>
    unwrap(api.GET("/api/recommendations/{rec_id}", { params: { path: { rec_id: id }, query: { as_of: asOf } }, signal })),
  );
  const data = resource.status === "loading" && resource.stale ? { status: "ready" as const, data: resource.stale } : resource;
  if (resource.status === "error" && resource.status_code === 404 && asOf !== today()) {
    // 기준일에 아직 공개되지 않은 권고: 날짜 입력이 있는 본문이 안 보이므로 오늘 기준으로 돌아갈 길을 준다
    return (
      <StateMessage tone="empty" title="이 기준일에는 볼 수 없는 권고입니다">
        {resource.message}{" "}
        <button type="button" onClick={() => router.replace(`${pathname}?as_of=${today()}`, { scroll: false })} className="font-semibold text-action hover:underline">
          오늘 기준으로 보기
        </button>
      </StateMessage>
    );
  }
  return (
    <DetailState resource={data} retry={retry} what="안전권고">
      {(detail) => <Body data={detail} asOf={asOf} onAsOf={(value) => router.replace(`${pathname}?as_of=${value}`, { scroll: false })} />}
    </DetailState>
  );
}
