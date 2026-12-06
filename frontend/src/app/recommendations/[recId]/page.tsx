import type { Metadata } from "next";
import { Suspense } from "react";

import { RecommendationDetailView } from "@/features/knowledge/recommendation-detail";

export const metadata: Metadata = { title: "안전권고 상세" };

export default async function RecommendationPage({ params }: { params: Promise<{ recId: string }> }) {
  const { recId } = await params;
  return (
    <Suspense fallback={<p role="status" className="text-sm text-ink-muted">안전권고를 준비하는 중입니다…</p>}>
      <RecommendationDetailView id={decodeURIComponent(recId)} />
    </Suspense>
  );
}
