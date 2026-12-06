import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { ReportList } from "@/features/knowledge/report-list";

export const metadata: Metadata = { title: "보고서" };

export default function ReportsPage() {
  return (
    <>
      <PageHeader
        title="보고서"
        description="그래프에 들어간 ARAIB 철도사고 조사보고서입니다. 공개일은 답의 기준일과 비교하는 날짜로, 기준일 뒤에 공개된 보고서는 답에 쓰지 않습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">보고서 목록을 준비하는 중입니다…</p>}>
        <ReportList />
      </Suspense>
    </>
  );
}
