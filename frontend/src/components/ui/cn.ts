import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// 프로젝트 색 토큰(ink, line 등)을 tailwind-merge가 색 클래스로 인식하게 한다.
const merge = extendTailwindMerge({
  extend: {
    theme: {
      color: [
        "paper", "surface", "sunken", "ink", "ink-muted", "ink-subtle", "line", "line-strong",
        "primary", "primary-hover", "action", "action-hover", "action-soft", "focus",
        "baseline", "baseline-soft", "graph", "graph-soft",
        "supported", "supported-soft", "unresolved", "unresolved-soft", "unresolved-line",
        "new", "new-soft", "updated", "updated-soft", "danger", "danger-soft",
        "sample", "sample-soft", "sample-line",
      ],
    },
  },
});

export function cn(...values: ClassValue[]) {
  return merge(clsx(values));
}
