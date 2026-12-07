import { BrandMark } from "@/components/brand-mark";
import { cn } from "@/components/ui/cn";

/** 답하는 쪽(자료실) 표지. 대화 줄 왼쪽에 붙는다. */
export function BotMark({ className }: { className?: string }) {
  return <BrandMark className={cn("size-7 shrink-0 rounded-[9px]", className)} />;
}
