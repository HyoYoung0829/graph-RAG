import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";
import { EvaluationView } from "@/features/evaluation/evaluation-view";

export const metadata: Metadata = { title: "평가 결과" };

export default function EvaluationPage() {
  return (
    <>
      <PageHeader
        eyebrow="Evaluation"
        title="평가 결과"
        description="같은 자료·모델·근거 분량에서 기준선과 GraphRAG를 같은 평가 질문으로 실행한 결과입니다. 총점보다 어떤 질문에서 무엇 때문에 달라졌는지를 봅니다."
      />
      <div className="mt-6">
        <EvaluationView />
      </div>
    </>
  );
}
