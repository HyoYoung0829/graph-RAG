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
        description="조사보고서가 기관에 요구한 개선 사항입니다. 기준일을 정하면 그날까지의 사내 문서(합성 자료)로 정한 이행 상태가 붙습니다. 이행 상태는 사내 기록의 단계이며, 실제 이행 완료를 뜻하지 않습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">안전권고 목록을 준비하는 중입니다…</p>}>
        <RecommendationList />
      </Suspense>
    </>
  );
}
