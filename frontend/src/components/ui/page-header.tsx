import type { ReactNode } from "react";

/** 화면 제목 영역. 제목과 이 화면에서 하는 일을 한두 문장으로 밝힌다. */
export function PageHeader({ title, description, aside }: { title: ReactNode; description: ReactNode; aside?: ReactNode }) {
  return (
    <header className="library-heading flex flex-wrap items-end justify-between gap-x-8 gap-y-4 pb-6">
      <div className="max-w-2xl">
        <h1 className="text-[1.625rem] font-bold leading-tight tracking-[-0.035em] sm:text-[1.875rem]">{title}</h1>
        <p className="mt-1.5 text-pretty text-[0.9375rem] leading-7 text-ink-muted">{description}</p>
      </div>
      {aside}
    </header>
  );
}
