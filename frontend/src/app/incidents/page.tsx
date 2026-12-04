import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { IncidentList } from "@/features/knowledge/incident-list";

export const metadata: Metadata = { title: "사건" };

export default function IncidentsPage() {
  return (
    <>
      <PageHeader
        title="사건 기록"
        description="발생일과 노선으로 사건을 찾고, 조사 경과와 후속 권고를 확인하세요."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">사건 목록을 준비하는 중입니다…</p>}>
        <IncidentList />
      </Suspense>
    </>
  );
}
