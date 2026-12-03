import { Suspense } from "react";

import { AskWorkspace } from "@/features/ask/ask-workspace";

export default function AskPage() {
  return (
    <Suspense fallback={<p role="status" className="text-sm text-ink-muted">화면을 준비하는 중입니다…</p>}>
      <AskWorkspace />
    </Suspense>
  );
}
