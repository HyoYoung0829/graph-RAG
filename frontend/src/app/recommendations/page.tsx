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
        description="기관별 개선 요구와 관련 사건을 조회합니다. 이행 기록은 자료의 유무를 나타내며, 완료 여부와는 다릅니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">안전권고 목록을 준비하는 중입니다…</p>}>
        <RecommendationList />
      </Suspense>
    </>
  );
}
