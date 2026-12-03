import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";
import { EvaluationView } from "@/features/evaluation/evaluation-view";

export const metadata: Metadata = { title: "검색 품질 평가" };

export default function EvaluationPage() {
  return (
    <>
      <PageHeader
        title="검색 품질 평가"
        description="평가 질문마다 원문 검색(기준선)과 GraphRAG의 답을 기대 답·필수 근거와 대조해 채점한 실험 기록입니다. 어떤 질문에 GraphRAG를 쓸지, 무엇을 먼저 고칠지 판단하는 데 씁니다."
      />
      <EvaluationView />
    </>
  );
}
