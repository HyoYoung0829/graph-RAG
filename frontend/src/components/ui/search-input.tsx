"use client";

import { Search, X } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { cn } from "./cn";

/** 입력이 멈춘 뒤에 검색어를 알린다. 매 글자마다 서버를 부르지 않기 위해서다. */
export function SearchInput({
  label,
  value,
  onChange,
  placeholder,
  className,
  delay = 250,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
  delay?: number;
}) {
  const id = useId();
  const [draft, setDraft] = useState(value);
  const [synced, setSynced] = useState(value);
  if (synced !== value) {
    setSynced(value);
    setDraft(value);
  }

  useEffect(() => {
    if (draft === value) return;
    const timer = setTimeout(() => onChange(draft.trim()), delay);
    return () => clearTimeout(timer);
  }, [draft, value, onChange, delay]);

  return (
    <div className={cn("relative", className)}>
      <label htmlFor={id} className="sr-only">{label}</label>
      <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-subtle" aria-hidden />
      <input
        id={id}
        type="search"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        placeholder={placeholder}
        className="h-9 w-full rounded-lg bg-surface pl-9 pr-8 text-sm ring-1 ring-line outline-none transition-shadow placeholder:text-ink-subtle hover:ring-line-strong focus:ring-2 focus:ring-action/60 [&::-webkit-search-cancel-button]:hidden"
      />
      {draft && (
        <button
          type="button"
          onClick={() => { setDraft(""); onChange(""); }}
          className="absolute right-2 top-1/2 inline-flex size-5 -translate-y-1/2 items-center justify-center rounded text-ink-subtle hover:text-ink"
          aria-label="검색어 지우기"
        >
          <X className="size-3.5" aria-hidden />
        </button>
      )}
    </div>
  );
}
