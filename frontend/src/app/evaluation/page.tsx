import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { EvaluationView } from "@/features/evaluation/evaluation-view";

export const metadata: Metadata = { title: "기술 선택과 평가" };

export default function EvaluationPage() {
  return (
    <>
      <PageHeader
        title="기술 선택과 평가"
        description="철도사고 조사보고서로 사내 Graph RAG를 만들며, 단계마다 무엇을 시험하고 왜 골랐는지와 마지막 성능 비교를 모았습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">평가 결과를 준비하는 중입니다…</p>}>
        <EvaluationView />
      </Suspense>
    </>
  );
}
