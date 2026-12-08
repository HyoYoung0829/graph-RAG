import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { EvaluationView } from "@/features/evaluation/evaluation-view";

export const metadata: Metadata = { title: "검색 품질 평가" };

export default function EvaluationPage() {
  return (
    <>
      <PageHeader
        title="검색 품질 평가"
        description="같은 질문에 일반 RAG와 그래프 RAG가 각각 답하게 하고, 정답과 대조해 채점한 결과입니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">평가 결과를 준비하는 중입니다…</p>}>
        <EvaluationView />
      </Suspense>
    </>
  );
}
