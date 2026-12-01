import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { DocumentList } from "@/features/documents/document-list";

export const metadata: Metadata = { title: "수집 자료" };

export default function DocumentsPage() {
  return (
    <>
      <PageHeader
        eyebrow="Corpus"
        title="수집 자료"
        description="검색에 쓰는 조사보고서와 수집 시점입니다. 사건 발생일과 보고서 공개일은 다르며, 한 사건에 중간·최종 보고서가 따로 있을 수 있습니다."
      />
      <div className="mt-6">
        <Suspense fallback={<p role="status" className="text-sm text-ink-muted">수집 자료를 불러오는 중입니다…</p>}>
          <DocumentList />
        </Suspense>
      </div>
    </>
  );
}
