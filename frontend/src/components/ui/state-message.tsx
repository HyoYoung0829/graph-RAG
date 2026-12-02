import { AlertTriangle, RotateCw, SearchX } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "./cn";

/** 결과 없음·오류처럼 본문 대신 보여주는 안내. */
export function StateMessage({
  tone,
  title,
  children,
  onRetry,
  className,
}: {
  tone: "empty" | "error";
  title: string;
  children?: ReactNode;
  onRetry?: () => void;
  className?: string;
}) {
  const Icon = tone === "error" ? AlertTriangle : SearchX;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn(
        "rounded-2xl px-5 py-6 shadow-[var(--shadow-card)] ring-1 sm:px-6",
        tone === "error" ? "bg-danger-soft ring-danger/20" : "bg-surface ring-line",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-xl ring-1", tone === "error" ? "bg-surface text-danger ring-danger/20" : "bg-sunken text-ink-muted ring-line")}>
          <Icon className="size-[1.125rem]" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-semibold">{title}</h2>
          {children && <div className="mt-1.5 text-sm leading-6 text-ink-muted">{children}</div>}
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-xl bg-primary px-3.5 text-sm font-semibold text-white hover:bg-primary-hover"
            >
              <RotateCw className="size-4" aria-hidden />
              다시 시도
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
