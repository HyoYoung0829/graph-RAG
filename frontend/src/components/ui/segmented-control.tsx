"use client";

import { motion } from "motion/react";
import { useId, type ReactNode } from "react";

import { cn } from "./cn";

export type SegmentOption<T extends string> = {
  value: T;
  label: ReactNode;
  description?: ReactNode;
};

/**
 * 하나를 고르는 전환 버튼 묶음. 기본 라디오 입력을 써서 화살표 키 이동과 화면 낭독기 안내를 그대로 얻고,
 * 선택 표시는 부드럽게 미끄러지도록 한다.
 */
export function SegmentedControl<T extends string>({
  legend,
  hideLegend = false,
  options,
  value,
  onChange,
  size = "md",
  className,
}: {
  legend: string;
  hideLegend?: boolean;
  options: SegmentOption<T>[];
  value: T;
  onChange: (value: T) => void;
  size?: "sm" | "md";
  className?: string;
}) {
  const name = useId();

  return (
    <fieldset className={cn("min-w-0", className)}>
      <legend className={cn("mb-1.5 text-xs font-medium text-ink-subtle", hideLegend && "sr-only")}>{legend}</legend>
      <div className="inline-flex max-w-full flex-wrap gap-0.5 rounded-xl bg-sunken p-1 ring-1 ring-inset ring-line/70">
        {options.map((option) => {
          const checked = option.value === value;
          return (
            <label
              key={option.value}
              className={cn(
                "relative flex cursor-pointer flex-col justify-center rounded-lg text-left transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 has-[:focus-visible]:outline-focus",
                size === "sm" ? "min-h-8 px-3 py-1 text-[0.8125rem]" : "min-h-10 px-3.5 py-1.5 text-sm",
                checked ? "text-ink" : "text-ink-muted hover:text-ink",
              )}
            >
              {checked && (
                <motion.span
                  layoutId={`segment-${name}`}
                  className="absolute inset-0 rounded-lg bg-surface shadow-[0_1px_2px_rgb(16_16_24/0.08),0_1px_6px_-1px_rgb(16_16_24/0.10)] ring-1 ring-line"
                  transition={{ type: "spring", stiffness: 520, damping: 38 }}
                  aria-hidden
                />
              )}
              <input
                type="radio"
                name={name}
                value={option.value}
                checked={checked}
                onChange={() => onChange(option.value)}
                className="sr-only"
              />
              <span className={cn("relative leading-snug", checked ? "font-semibold" : "font-medium")}>{option.label}</span>
              {option.description && <span className="relative text-[0.6875rem] leading-snug text-ink-subtle">{option.description}</span>}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
