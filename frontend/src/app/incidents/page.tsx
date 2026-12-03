import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { IncidentList } from "@/features/knowledge/incident-list";

export const metadata: Metadata = { title: "사건" };

export default function IncidentsPage() {
  return (
    <>
      <PageHeader
        title="사건"
        description="조사보고서가 다룬 철도사고입니다. 한 사건에 중간·최종 보고서가 여러 건 있을 수 있으므로, 반복 여부와 건수는 보고서가 아니라 사건 단위로 셉니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">사건 목록을 준비하는 중입니다…</p>}>
        <IncidentList />
      </Suspense>
    </>
  );
}
