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
        description="사고나 기관을 골라 연결된 원인·권고와 근거 청크를 살펴보세요."
      />
      <Suspense fallback={<p role="status" className="text-sm text-ink-muted">지식 그래프를 준비하는 중입니다…</p>}>
        <GraphExplorer />
      </Suspense>
    </>
  );
}
