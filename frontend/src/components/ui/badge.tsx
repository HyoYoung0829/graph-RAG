import type { ReactNode } from "react";

import { cn } from "./cn";

const TONE = {
  neutral: "bg-sunken text-ink-muted ring-line",
  outline: "bg-surface text-ink-muted ring-line",
  success: "bg-supported-soft text-supported ring-supported/20",
  warning: "bg-unresolved-soft text-unresolved ring-unresolved/25",
  danger: "bg-danger-soft text-danger ring-danger/20",
  info: "bg-new-soft text-new ring-new/20",
  accent: "bg-action-soft text-action ring-action/20",
} as const;

export type BadgeTone = keyof typeof TONE;

export function Badge({ tone = "neutral", children, className }: { tone?: BadgeTone; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-xs font-semibold ring-1 ring-inset", TONE[tone], className)}>
      {children}
    </span>
  );
}
