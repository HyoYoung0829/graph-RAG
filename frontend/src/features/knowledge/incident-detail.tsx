"use client";

import { ArrowUpRight, FileText, Share2 } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { formatDate } from "@/domain/labels";

import { BackLink, DetailSection, DocumentKindBadge, FindingKindBadge, ImplementationBadge, ProcessingBadge } from "./shared";

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-2 text-sm">
      <dt className="text-ink-muted">{label}</dt>
      <dd className="text-right font-medium">{children}</dd>
    </div>
  );
}

export function IncidentDetailView({ id }: { id: string }) {
  const { resource, retry } = useResource(`incident-${id}`, (options) => dataSource.getIncident(id, options));

  if (resource.status === "loading") {
    return (
      <div aria-busy="true" className="space-y-4">
        <p role="status" className="sr-only">사건을 불러오는 중입니다…</p>
        <div className="skeleton h-8 w-1/2" />
        <div className="skeleton h-5 w-2/3" />
        <div className="skeleton h-48 w-full" />
      </div>
    );
  }
  if (resource.status === "error") return <StateMessage tone="error" title="사건을 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>;
  if (!resource.data) {
    return <StateMessage tone="empty" title="사건을 찾을 수 없습니다"><Link href="/incidents" className="font-semibold text-action hover:underline">사건 목록으로 돌아가기</Link></StateMessage>;
  }

  const { incident, reports, findings, recommendations, agencies, related } = resource.data;
  const agencyName = (agencyId: string) => agencies.find((agency) => agency.id === agencyId)?.name ?? agencyId;
  const findingGroups = reports
    .map((report) => ({ report, items: findings.filter((finding) => finding.reportId === report.id) }))
    .filter((group) => group.items.length > 0)
    .reverse();
  const hasInterimAndFinal = reports.some((report) => report.kind === "interim_report") && reports.some((report) => report.kind === "final_report");

  return (
    <div>
      <BackLink href="/incidents">사건 목록</BackLink>
      <header className="mt-3 flex flex-wrap items-end justify-between gap-4 border-b border-line pb-6">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
            <span className="font-mono">{incident.code}</span>
            <Badge tone="outline">{incident.category}</Badge>
          </p>
          <h1 className="mt-2 text-[1.625rem] font-bold tracking-[-0.035em] sm:text-[1.875rem]">{incident.title}</h1>
          <p className="mt-1.5 max-w-2xl text-[0.9375rem] leading-7 text-ink-muted">{incident.summary}</p>
        </div>
        <Link href={`/graph?node=${incident.id}&depth=1`} className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm font-semibold ring-1 ring-line hover:bg-surface">
          <Share2 className="size-4" aria-hidden />
          그래프에서 보기
        </Link>
      </header>

      <div className="mt-8 grid items-start gap-10 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="min-w-0 space-y-10">
          <DetailSection id="reports" title="보고서" count={reports.length} description={hasInterimAndFinal ? "중간 조사 결과와 최종 보고서가 따로 공개된 사건입니다. 최종 보고서의 판단이 중간 추정을 대체합니다." : undefined}>
            <ol className="relative space-y-3 border-l border-line pl-5">
              {reports.map((report) => (
                <li key={report.id} className="relative">
                  <span className="absolute -left-[1.6rem] top-4 size-2.5 rounded-full bg-surface ring-2 ring-ink-subtle" aria-hidden />
                  <Link href={`/reports/${report.id}`} className="block rounded-xl bg-surface px-4 py-3 shadow-[var(--shadow-card)] ring-1 ring-line transition-colors hover:ring-line-strong">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
                      <span className="tabular font-semibold text-ink">{formatDate(report.publishedAt)} 공개</span>
                      <DocumentKindBadge kind={report.kind} />
                      <ProcessingBadge status={report.processing.status} />
                    </div>
                    <p className="mt-1.5 flex items-center gap-2 text-sm font-semibold">
                      <FileText className="size-4 text-ink-subtle" aria-hidden />
                      {report.title}
                      <span className="font-mono text-xs font-normal text-ink-subtle">{report.reportNumber}</span>
                    </p>
                  </Link>
                </li>
              ))}
            </ol>
          </DetailSection>

          <DetailSection id="findings" title="조사 결과" count={findings.length}>
            {findingGroups.length === 0 ? (
              <p className="text-sm text-ink-muted">추출된 조사 결과가 없습니다. 보고서 처리 상태를 확인하세요.</p>
            ) : (
              <div className="space-y-4">
                {findingGroups.map(({ report, items }) => (
                  <div key={report.id} className="overflow-hidden rounded-xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
                    <p className="flex flex-wrap items-center gap-2 border-b border-line bg-paper/70 px-4 py-2 text-xs text-ink-muted">
                      <span className="font-semibold text-ink">{report.title}</span>
                      <DocumentKindBadge kind={report.kind} />
                    </p>
                    <ul className="divide-y divide-line">
                      {items.map((finding) => (
                        <li key={finding.id} className="flex flex-wrap items-start gap-x-3 gap-y-1.5 px-4 py-3">
                          <FindingKindBadge kind={finding.kind} />
                          <span className={finding.superseded ? "min-w-0 flex-1 text-sm text-ink-muted line-through decoration-ink-subtle" : "min-w-0 flex-1 text-sm font-medium"}>
                            {finding.text}
                          </span>
                          {finding.superseded && <Badge tone="info">최종 보고서에서 바뀜</Badge>}
                          <Link href={`/reports/${finding.reportId}?p=${finding.paragraphId}`} className="inline-flex items-center gap-0.5 text-xs font-semibold text-action hover:underline">
                            근거 문단<ArrowUpRight className="size-3.5" aria-hidden />
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </DetailSection>

          <DetailSection
            id="recommendations"
            title="안전권고"
            count={recommendations.length}
            description="‘이행 기록’은 수집한 자료에 이행 관련 기록이 있는지만 나타내며, 실제 이행 완료를 뜻하지 않습니다."
          >
            {recommendations.length === 0 ? (
              <p className="text-sm text-ink-muted">{reports.some((report) => report.kind === "final_report") ? "이 사건에 내려진 안전권고가 없습니다." : "최종 보고서가 공개되지 않아 안전권고가 아직 없습니다."}</p>
            ) : (
              <div className="overflow-x-auto rounded-xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
                <table className="w-full min-w-[40rem] text-left text-sm">
                  <caption className="sr-only">이 사건의 안전권고</caption>
                  <thead className="border-b border-line bg-paper/70 text-xs text-ink-muted">
                    <tr>
                      <th scope="col" className="px-4 py-2.5 font-semibold">권고 번호</th>
                      <th scope="col" className="px-4 py-2.5 font-semibold">내용</th>
                      <th scope="col" className="px-4 py-2.5 font-semibold">대상 기관</th>
                      <th scope="col" className="px-4 py-2.5 font-semibold">이행 기록</th>
                      <th scope="col" className="px-4 py-2.5 font-semibold"><span className="sr-only">근거</span></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {recommendations.map((recommendation) => (
                      <tr key={recommendation.id} className="align-top">
                        <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-ink-muted">{recommendation.code}</td>
                        <td className="px-4 py-3 font-medium">{recommendation.text}</td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <Link href={`/recommendations?agencyId=${recommendation.agencyId}`} className="hover:underline">{agencyName(recommendation.agencyId)}</Link>
                        </td>
                        <td className="px-4 py-3"><ImplementationBadge value={recommendation.implementation} /></td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <Link href={`/reports/${recommendation.reportId}?p=${recommendation.paragraphId}`} className="inline-flex items-center gap-0.5 text-xs font-semibold text-action hover:underline">
                            근거 문단<ArrowUpRight className="size-3.5" aria-hidden />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </DetailSection>

          <DetailSection id="related" title="관련 사건" count={related.length} description="같은 유형이거나 같은 운영 기관의 사건입니다. 반복 여부를 검토할 때 출발점으로 씁니다.">
            <ul className="divide-y divide-line overflow-hidden rounded-xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
              {related.map((row) => (
                <li key={row.id}>
                  <Link href={`/incidents/${row.id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 hover:bg-paper">
                    <span className="font-mono text-xs text-ink-subtle">{row.code}</span>
                    <span className="min-w-0 flex-1 text-sm font-semibold">{row.title}</span>
                    {row.category === incident.category && <Badge tone="accent">같은 유형</Badge>}
                    {row.operatorId === incident.operatorId && <Badge tone="outline">같은 운영 기관</Badge>}
                    <span className="tabular text-xs text-ink-subtle">{formatDate(row.occurredAt)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </DetailSection>
        </div>

        <aside aria-label="사건 정보" className="rounded-2xl bg-surface px-5 py-4 shadow-[var(--shadow-card)] ring-1 ring-line xl:sticky xl:top-6">
          <h2 className="text-sm font-semibold">사건 정보</h2>
          <dl className="mt-2 divide-y divide-line">
            <Fact label="발생일"><span className="tabular">{formatDate(incident.occurredAt)}</span></Fact>
            <Fact label="노선">{incident.line}</Fact>
            <Fact label="장소">{incident.station}</Fact>
            <Fact label="운영 기관">{incident.operatorName}</Fact>
            <Fact label="보고서">{reports.length}건</Fact>
            <Fact label="최종 보고서">{reports.some((report) => report.kind === "final_report") ? "공개됨" : "미공개"}</Fact>
            <Fact label="안전권고">{recommendations.length}건</Fact>
          </dl>
          <nav aria-label="이 화면의 구역" className="mt-4 border-t border-line pt-3">
            <ul className="space-y-1 text-sm">
              {[["reports", "보고서"], ["findings", "조사 결과"], ["recommendations", "안전권고"], ["related", "관련 사건"]].map(([anchor, label]) => (
                <li key={anchor}><a href={`#${anchor}`} className="text-ink-muted hover:text-ink">{label}</a></li>
              ))}
            </ul>
          </nav>
        </aside>
      </div>
    </div>
  );
}
