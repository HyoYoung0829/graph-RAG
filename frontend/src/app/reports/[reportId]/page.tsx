import type { Metadata } from "next";
import { Suspense } from "react";

import { ReportReader } from "@/features/knowledge/report-reader";

export const metadata: Metadata = { title: "보고서 열람" };

export default async function ReportPage({ params }: { params: Promise<{ reportId: string }> }) {
  const { reportId } = await params;
  return (
    <Suspense fallback={<p role="status" className="text-sm text-ink-muted">보고서를 준비하는 중입니다…</p>}>
      <ReportReader id={decodeURIComponent(reportId)} />
    </Suspense>
  );
}
