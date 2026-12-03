import type { Incident } from "@/domain/types";

import { cn } from "./cn";

/** 사건 표지. 글자(A, B…)가 정체성을 전하고 색은 보조 단서다. */
const MARKER_TONE: Record<string, string> = {
  A: "border-[#b45309] text-[#8a3f06] bg-[#fdf3e7]",
  B: "border-[#0369a1] text-[#075985] bg-[#eaf5fb]",
  C: "border-[#7c3aed] text-[#5b21b6] bg-[#f3eefe]",
  D: "border-[#be123c] text-[#9f1239] bg-[#fdedf1]",
  E: "border-[#047857] text-[#065f46] bg-[#e8f6f0]",
};

export function IncidentMarker({
  incident,
  decorative = false,
  className,
}: {
  incident: Pick<Incident, "marker" | "title">;
  /** 옆에 사건 이름이 함께 보이면 true. 화면 낭독기가 이름을 두 번 읽지 않게 한다. */
  decorative?: boolean;
  className?: string;
}) {
  if (!incident.marker) return null;
  return (
    <span
      className={cn(
        "inline-flex size-5 shrink-0 items-center justify-center rounded border text-[0.6875rem] font-bold leading-none",
        MARKER_TONE[incident.marker] ?? "border-line-strong bg-sunken text-ink",
        className,
      )}
      title={incident.title}
      aria-hidden={decorative || undefined}
    >
      <span aria-hidden>{incident.marker}</span>
      {!decorative && <span className="sr-only">사건 {incident.marker}: {incident.title}</span>}
    </span>
  );
}
