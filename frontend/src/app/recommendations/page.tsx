import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { RecommendationList } from "@/features/knowledge/recommendation-list";

export const metadata: Metadata = { title: "안전권고" };

export default function RecommendationsPage() {
  return (
    <>
      <PageHeader
        title="안전권고"
        description="기관별 개선 요구와 관련 사고를 조회합니다. 기준일을 정하면 사내 기록으로 정한 이행 상태가 붙으며, 이는 기록의 단계이지 이행 완료를 뜻하지 않습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">안전권고 목록을 준비하는 중입니다…</p>}>
        <RecommendationList />
      </Suspense>
    </>
  );
}
