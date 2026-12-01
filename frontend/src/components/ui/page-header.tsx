import type { ReactNode } from "react";

/** 화면 제목 영역. 짧은 분류, 제목, 한두 문장 설명을 같은 위계로 보여준다. */
export function PageHeader({ eyebrow, title, description, aside }: { eyebrow: string; title: ReactNode; description: ReactNode; aside?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4 border-b border-line pb-6">
      <div className="max-w-2xl">
        <p className="text-xs font-semibold uppercase tracking-[0.1em] text-action">{eyebrow}</p>
        <h1 className="mt-2 text-[1.75rem] font-bold leading-tight tracking-[-0.035em] sm:text-[2rem]">{title}</h1>
        <p className="mt-2 text-pretty text-[0.9375rem] leading-7 text-ink-muted">{description}</p>
      </div>
      {aside}
    </header>
  );
}
