import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { GraphExplorer } from "@/features/graph/graph-explorer";

export const metadata: Metadata = { title: "지식 그래프" };

export default function GraphPage() {
  return (
    <>
      <PageHeader
        title="지식 그래프"
        description="Neo4j에 넣은 사고·보고서·원인·안전권고·기관과 사내 문서의 관계입니다. 질문하기의 그래프 가지는 이 연결을 따라 근거를 찾습니다. 원인과 권고는 원문 청크로 확인할 수 있습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">지식 그래프를 준비하는 중입니다…</p>}>
        <GraphExplorer />
      </Suspense>
    </>
  );
}
