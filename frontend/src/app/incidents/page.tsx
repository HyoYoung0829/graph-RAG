import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { IncidentList } from "@/features/knowledge/incident-list";

export const metadata: Metadata = { title: "사고" };

export default function IncidentsPage() {
  return (
    <>
      <PageHeader
        title="사고"
        description="발생일과 노선으로 사고를 찾고, 중간·최종 보고서와 원인·권고를 확인하세요. 건수는 보고서가 아니라 사고 단위로 셉니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">사고 목록을 준비하는 중입니다…</p>}>
        <IncidentList />
      </Suspense>
    </>
  );
}
