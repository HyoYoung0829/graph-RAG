"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

import { api, unwrap, type IncidentDetail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { useResource } from "@/components/use-resource";
import { formatDate, sharedName } from "@/domain/labels";

import { Card, CauseList, DetailSection, DetailState, Fact, GraphLink, RecommendationCards, ReportKindBadge } from "./shared";

function Body({ data }: { data: IncidentDetail }) {
  const { incident, reports, causes, recommendations, vehicles, similar } = data;
  const hasInterimAndFinal = reports.some((report) => report.report_kind === "중간") && reports.some((report) => report.report_kind === "최종");
  return (
    <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-10">
        <header className="case-heading">
          <p className="flex flex-wrap items-center gap-2 text-xs text-ink-subtle">
            <Link href="/incidents" className="hover:underline">사고</Link>
            <span aria-hidden>/</span>
            <span className="font-mono">{incident.incident_id}</span>
            {incident.accident_type && <Badge tone="outline">{incident.accident_type}</Badge>}
            {incident.freight && <Badge tone="neutral">화물</Badge>}
            {!incident.has_final && <Badge tone="warning">최종 보고서 전</Badge>}
          </p>
          <h1 className="mt-2 text-[1.625rem] font-bold tracking-[-0.035em] sm:text-[1.875rem]">{incident.title}</h1>
          <p className="case-dateline">
            {formatDate(incident.accident_date)} 발생
            {[incident.line, incident.places.join(", ")].filter(Boolean).length > 0 && <><span aria-hidden>·</span>{[...new Set([incident.line, ...incident.places].filter(Boolean))].join(" ")}</>}
            {incident.operator && <><span aria-hidden>·</span>{incident.operator}</>}
          </p>
        </header>

        <DetailSection id="reports" title="보고서" count={reports.length} description="이 사고를 다룬 조사보고서입니다.">
          <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-surface ring-1 ring-line">
            {reports.map((report) => (
              <li key={report.report_id}>
                <Link href={`/reports/${report.report_id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 hover:bg-paper">
                  <ReportKindBadge kind={report.report_kind} />
                  <span className="min-w-0 flex-1 text-sm font-medium">{report.title}</span>
                  <span className="tabular text-xs text-ink-subtle">공개 {formatDate(report.published_date)} · {report.report_no ?? report.report_id}</span>
                  <ArrowUpRight className="size-4 shrink-0 text-ink-subtle" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </DetailSection>

        <DetailSection id="causes" title="원인" count={causes.length} description={hasInterimAndFinal ? "보고서가 밝힌 주원인과 기여요인입니다. 조사 진행에 따라 최종 보고서의 내용이 중간 보고서와 다를 수 있습니다." : "보고서가 밝힌 주원인과 기여요인입니다."}>
          <CauseList causes={causes} showReport={reports.length > 1} />
        </DetailSection>

        <DetailSection id="recommendations" title="안전권고" count={recommendations.length} description="이행 상태는 기준일마다 다릅니다. 권고의 ‘이행 상태’에서 기준일을 정해 확인합니다.">
          <RecommendationCards recommendations={recommendations} causes={causes} />
        </DetailSection>

        {vehicles.length > 0 && (
          <DetailSection id="vehicles" title="차량" count={vehicles.length}>
            <ul className="grid gap-2 sm:grid-cols-2">
              {vehicles.map((vehicle) => (
                <li key={vehicle.vehicle_id} className="rounded-xl bg-surface px-4 py-3 text-sm ring-1 ring-line">
                  <p className="font-medium">{[vehicle.train_type, vehicle.train_no].filter(Boolean).join(" ") || vehicle.vehicle_id}</p>
                  <p className="mt-0.5 text-xs text-ink-subtle">
                    {[vehicle.role, vehicle.vehicle_class, vehicle.model, vehicle.formation].filter(Boolean).join(" · ") || "세부 정보 없음"}
                  </p>
                </li>
              ))}
            </ul>
          </DetailSection>
        )}

        <DetailSection id="similar" title="비슷한 사고" count={similar.length} description="장소·노선·사고 종류·차량 계열·원인 유형을 공유하는 사고입니다(Adamic-Adar 점수).">
          {similar.length === 0 ? (
            <p className="reading-empty">공유하는 속성이 있는 사고가 없습니다.</p>
          ) : (
            <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-surface ring-1 ring-line">
              {similar.map((row) => (
                <li key={row.incident_id}>
                  <Link href={`/incidents/${row.incident_id}`} className="block px-4 py-3 hover:bg-paper">
                    <span className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-medium">{row.title}</span>
                      <span className="tabular text-xs text-ink-subtle">{formatDate(row.accident_date)} · 점수 {row.score.toFixed(2)}</span>
                    </span>
                    <span className="mt-1 flex flex-wrap gap-1">{row.shared.map((item) => <Badge key={item} tone="neutral">{sharedName(item)}</Badge>)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </DetailSection>
      </div>

      <aside aria-label="사고 정보" className="xl:sticky xl:top-6">
        <Card className="case-index px-5 py-4">
          <h2 className="text-sm font-semibold">사고 정보</h2>
          <dl className="mt-2 divide-y divide-line">
            <Fact label="발생일"><span className="tabular">{formatDate(incident.accident_date)}</span></Fact>
            <Fact label="노선">{incident.line ?? "-"}</Fact>
            <Fact label="장소">{incident.places.join(", ") || "-"}</Fact>
            <Fact label="운영 기관">{incident.operator ?? "-"}</Fact>
            <Fact label="첫 보고서 공개"><span className="tabular">{formatDate(incident.first_published)}</span></Fact>
            <Fact label="보고서">{incident.report_count}건</Fact>
            <Fact label="안전권고">{incident.recommendation_count}건</Fact>
          </dl>
          <nav aria-label="이 화면의 구역" className="mt-4 border-t border-line pt-3">
            <ul className="case-sections">
              {[["reports", "보고서"], ["causes", "원인"], ["recommendations", "안전권고"], ["similar", "비슷한 사고"]].map(([anchor, label]) => (
                <li key={anchor}><a href={`#${anchor}`} className="text-ink-muted hover:text-ink">{label}</a></li>
              ))}
            </ul>
          </nav>
          <div className="mt-3 border-t border-line pt-3"><GraphLink label="Incident" nodeKey={incident.incident_id}>이 사고 주변 그래프</GraphLink></div>
        </Card>
      </aside>
    </div>
  );
}

export function IncidentDetailView({ id }: { id: string }) {
  const { resource, retry } = useResource(`incident|${id}`, (signal) =>
    unwrap(api.GET("/api/incidents/{incident_id}", { params: { path: { incident_id: id } }, signal })),
  );
  return <DetailState resource={resource} retry={retry} what="사고">{(data) => <Body data={data} />}</DetailState>;
}
