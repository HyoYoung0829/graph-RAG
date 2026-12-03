import { Network, Search } from "lucide-react";

import { cn } from "@/components/ui/cn";
import { RETRIEVER_LABEL } from "@/domain/labels";
import type { RetrieverKind } from "@/domain/types";

const STYLE: Record<RetrieverKind, { icon: typeof Search; className: string }> = {
  baseline: { icon: Search, className: "bg-baseline-soft text-[#0e6b84] ring-baseline/25" },
  graphrag: { icon: Network, className: "bg-graph-soft text-[#6427c9] ring-graph/25" },
};

export const RETRIEVER_DOT: Record<RetrieverKind, string> = {
  baseline: "bg-baseline",
  graphrag: "bg-graph",
};

/** 검색 방식 표지. 아이콘과 이름이 정체성을 전하고 색은 보조 단서다. */
export function RetrieverBadge({ retriever, size = "md", className }: { retriever: RetrieverKind; size?: "sm" | "md"; className?: string }) {
  const { icon: Icon, className: tone } = STYLE[retriever];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full font-semibold ring-1 ring-inset",
        size === "sm" ? "px-2 py-0.5 text-[0.6875rem]" : "px-2.5 py-1 text-xs",
        tone,
        className,
      )}
    >
      <Icon className={size === "sm" ? "size-3" : "size-3.5"} aria-hidden />
      {RETRIEVER_LABEL[retriever]}
    </span>
  );
}
