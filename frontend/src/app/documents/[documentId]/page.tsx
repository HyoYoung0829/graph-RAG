import type { Metadata } from "next";
import { Suspense } from "react";

import { DocumentViewer } from "@/features/documents/document-viewer";

export const metadata: Metadata = { title: "문서 열람" };

export default async function DocumentPage({ params }: { params: Promise<{ documentId: string }> }) {
  const { documentId } = await params;
  return (
    <Suspense fallback={<p role="status" className="text-sm text-ink-muted">문서를 불러오는 중입니다…</p>}>
      <DocumentViewer documentId={documentId} />
    </Suspense>
  );
}
