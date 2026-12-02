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
        description="조사보고서가 기관에 요구한 개선 사항입니다. ‘이행 기록’은 수집한 자료에 이행 관련 기록이 있는지만 나타내며, 실제 이행 완료를 뜻하지 않습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">안전권고 목록을 준비하는 중입니다…</p>}>
        <RecommendationList />
      </Suspense>
    </>
  );
}
