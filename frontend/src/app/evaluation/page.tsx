import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";
import { EvaluationView } from "@/features/evaluation/evaluation-view";

export const metadata: Metadata = { title: "검색 품질 평가" };

export default function EvaluationPage() {
  return (
    <>
      <PageHeader
        title="검색 품질 평가"
        description="같은 질문에 대한 원문 검색과 GraphRAG의 정확도, 응답 시간, 실패 사례를 비교합니다."
      />
      <EvaluationView />
    </>
  );
}
