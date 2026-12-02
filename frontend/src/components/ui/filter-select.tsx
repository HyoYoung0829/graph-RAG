"use client";

import { Check, ChevronDown } from "lucide-react";
import { Select } from "radix-ui";

import { cn } from "./cn";

const ALL = "__all__";

/** 목록 필터 선택. 값이 없으면 ‘전체’로 본다. */
export function FilterSelect({
  label,
  value,
  options,
  onChange,
  allLabel = "전체",
  className,
}: {
  label: string;
  value: string | undefined;
  options: { value: string; label: string }[];
  onChange: (value: string | null) => void;
  allLabel?: string;
  className?: string;
}) {
  const selected = options.find((option) => option.value === value);
  return (
    <Select.Root value={value ?? ALL} onValueChange={(next) => onChange(next === ALL ? null : next)}>
      <Select.Trigger
        aria-label={label}
        className={cn(
          "inline-flex h-9 min-w-0 items-center gap-1.5 rounded-lg bg-surface px-3 text-sm ring-1 ring-line transition-colors hover:ring-line-strong data-[placeholder]:text-ink-muted",
          value && "ring-ink/40",
          className,
        )}
      >
        <span className="text-ink-subtle">{label}</span>
        <span className={cn("truncate font-medium", !selected && "text-ink-muted")}>
          <Select.Value>{selected?.label ?? allLabel}</Select.Value>
        </span>
        <Select.Icon className="ml-auto"><ChevronDown className="size-4 text-ink-subtle" aria-hidden /></Select.Icon>
      </Select.Trigger>
      <Select.Portal>
        <Select.Content position="popper" sideOffset={6} className="z-50 max-h-80 min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-xl bg-surface p-1 shadow-[var(--shadow-float)] ring-1 ring-line">
          <Select.Viewport>
            {[{ value: ALL, label: allLabel }, ...options].map((option) => (
              <Select.Item
                key={option.value}
                value={option.value}
                className="relative flex cursor-pointer select-none items-center rounded-lg py-2 pl-8 pr-3 text-sm outline-none data-[highlighted]:bg-sunken data-[state=checked]:font-semibold"
              >
                <Select.ItemIndicator className="absolute left-2.5"><Check className="size-4" aria-hidden /></Select.ItemIndicator>
                <Select.ItemText>{option.label}</Select.ItemText>
              </Select.Item>
            ))}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}
