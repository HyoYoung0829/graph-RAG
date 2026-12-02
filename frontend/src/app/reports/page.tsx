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
        description="수집한 조사보고서와 처리 상태입니다. 처리가 끝난 보고서만 답변과 지식 그래프에 쓰이며, 반영 대기·실패 보고서는 여기서 확인합니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">보고서 목록을 준비하는 중입니다…</p>}>
        <ReportList />
      </Suspense>
    </>
  );
}
