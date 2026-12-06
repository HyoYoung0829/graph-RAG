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
        description="보고서 제목이나 번호로 원문을 찾으세요. 공개일이 기준일보다 늦은 보고서는 답에 쓰지 않습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">보고서 목록을 준비하는 중입니다…</p>}>
        <ReportList />
      </Suspense>
    </>
  );
}
