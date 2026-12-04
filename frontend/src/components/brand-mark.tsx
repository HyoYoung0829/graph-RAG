/** 선로(레일과 침목)를 단순화한 표지. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="9" fill="#263fab" />
      <path d="M7 24 23 8M12 25l6-6V9M8 17h6" fill="none" stroke="white" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round"/>
      <circle cx="23" cy="8" r="2.4" fill="#c3ddff"/><circle cx="8" cy="17" r="2" fill="white"/>
    </svg>
  );
}
