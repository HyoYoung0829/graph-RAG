"use client";

import { useId } from "react";

/** 선로(레일과 침목)를 단순화한 표지. 사이드바와 상단 막대에 함께 쓰이므로 그라디언트 id를 인스턴스마다 따로 만든다. */
export function BrandMark({ className }: { className?: string }) {
  const gradientId = useId();
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#0891b2" />
          <stop offset="100%" stopColor="#7c3aed" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#${gradientId})`} />
      <path d="M11 7v18M21 7v18" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      <path d="M9 11.5h14M9 16h14M9 20.5h14" stroke="#fff" strokeOpacity="0.7" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
