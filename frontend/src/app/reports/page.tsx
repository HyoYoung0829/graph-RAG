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
        description="보고서 제목이나 사건 번호로 원문을 찾고, 검색과 그래프에 반영된 상태를 확인하세요."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">보고서 목록을 준비하는 중입니다…</p>}>
        <ReportList />
      </Suspense>
    </>
  );
}
