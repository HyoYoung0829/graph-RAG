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
        description="평가 결과 파일(evaluation/results)과 블라인드 채점입니다. 방식별 점수와 치명 오류, 질문별 답과 채점 메모를 봅니다. 같은 답도 채점 회차에 따라 1.5점까지 흔들리므로, 그보다 작은 차이는 의미 있게 보지 않습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">평가 결과를 준비하는 중입니다…</p>}>
        <EvaluationView />
      </Suspense>
    </>
  );
}
