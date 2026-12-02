/** 선로(레일과 침목)를 단순화한 표지. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="8" fill="#111114" />
      <path d="M11 7v18M21 7v18" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      <path d="M9 11.5h14M9 16h14M9 20.5h14" stroke="#fff" strokeOpacity="0.6" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
