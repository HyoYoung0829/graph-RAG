import { CheckCircle2, MinusCircle, XCircle } from "lucide-react";

import { cn } from "@/components/ui/cn";
import { VERDICT_LABEL } from "@/domain/labels";
import type { Verdict } from "@/domain/types";

const STYLE: Record<Verdict, { icon: typeof CheckCircle2; className: string }> = {
  correct: { icon: CheckCircle2, className: "text-supported" },
  abstained_ok: { icon: CheckCircle2, className: "text-supported" },
  partial: { icon: MinusCircle, className: "text-unresolved" },
  wrong: { icon: XCircle, className: "text-danger" },
  missed: { icon: XCircle, className: "text-danger" },
};

export function VerdictChip({ verdict, className }: { verdict: Verdict; className?: string }) {
  const { icon: Icon, className: tone } = STYLE[verdict];
  return (
    <span className={cn("inline-flex items-center gap-1 text-[0.8125rem] font-medium", tone, className)}>
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="text-ink">{VERDICT_LABEL[verdict]}</span>
    </span>
  );
}
