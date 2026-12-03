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
        description="보고서에서 추출한 사건·조사 결과·안전권고·기관과 그 관계입니다. GraphRAG는 이 연결을 따라 근거를 찾습니다. 각 관계는 원문 문단으로 확인할 수 있습니다."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">지식 그래프를 준비하는 중입니다…</p>}>
        <GraphExplorer />
      </Suspense>
    </>
  );
}
