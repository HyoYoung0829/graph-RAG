"use client";

import { StateMessage } from "@/components/ui/state-message";

export default function ErrorPage({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <StateMessage tone="error" title="화면을 표시하지 못했습니다" onRetry={reset}>
      {error.message || "알 수 없는 오류가 발생했습니다."}
    </StateMessage>
  );
}
