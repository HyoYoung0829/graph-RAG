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
        description="조사보고서가 다룬 철도사고입니다. 한 사고에 중간·최종 보고서가 여러 건 있을 수 있어, 건수는 보고서가 아니라 사고 단위로 셉니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">사고 목록을 준비하는 중입니다…</p>}>
        <IncidentList />
      </Suspense>
    </>
  );
}
