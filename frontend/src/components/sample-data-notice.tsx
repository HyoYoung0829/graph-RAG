"use client";

import { useId } from "react";

import { useDemoScenario } from "@/components/demo-scenario";
import { cn } from "@/components/ui/cn";
import { isSampleData, type DemoScenario } from "@/data-access";

const SCENARIO_LABEL: Record<DemoScenario, string> = {
  normal: "정상",
  slow: "느린 응답",
  error: "오류",
};

function ScenarioSelect({ className }: { className?: string }) {
  const { scenario, setScenario } = useDemoScenario();
  const selectId = useId();
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <label htmlFor={selectId} className="whitespace-nowrap text-xs font-medium text-ink-muted">응답 상황</label>
      <select
        id={selectId}
        value={scenario}
        onChange={(event) => setScenario(event.target.value as DemoScenario)}
        className="h-8 min-w-0 flex-1 rounded-lg border border-line bg-surface px-2 text-[0.8125rem] text-ink shadow-[var(--shadow-card)]"
      >
        {(Object.keys(SCENARIO_LABEL) as DemoScenario[]).map((value) => (
          <option key={value} value={value}>{SCENARIO_LABEL[value]}</option>
        ))}
      </select>
    </div>
  );
}

function DemoBadge() {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-sample-soft px-2 py-0.5 text-[0.6875rem] font-semibold text-sample ring-1 ring-sample-line">
      <span className="relative flex size-1.5">
        <span className="absolute inline-flex size-full rounded-full bg-amber-500 opacity-60 motion-safe:animate-ping" />
        <span className="relative inline-flex size-1.5 rounded-full bg-amber-500" />
      </span>
      예시 데이터
    </span>
  );
}

/** 사이드바 아래쪽 안내. 예시 데이터 모드임을 알리고 응답 상황을 바꿔 로딩·오류 화면을 확인하게 한다. */
export function SampleDataCard() {
  if (!isSampleData) return null;
  return (
    <section aria-label="예시 데이터 안내" className="rounded-xl border border-line bg-paper/70 p-3">
      <details className="demo-pop"><summary className="flex items-center justify-between text-xs text-ink-muted"><DemoBadge /></summary>
      <p className="mt-2 text-xs leading-5 text-ink-muted">
        노선·역·기관·사건·보고서와 지연·비용·채점 수치는 화면 시연용으로 지어낸 값이며 실제 조사·측정 결과가 아닙니다.
      </p>
      <ScenarioSelect className="mt-2.5" /></details>
    </section>
  );
}

/** 좁은 화면 상단의 한 줄 안내. */
export function SampleDataStrip() {
  if (!isSampleData) return null;
  return (
    <div className="flex items-center justify-between gap-3 border-t border-line bg-sample-soft/60 px-4 py-1.5">
      <p className="flex min-w-0 items-center gap-2 text-xs text-sample">
        <DemoBadge />
        <span className="truncate">사건·기관·수치는 시연용 가상 값</span>
      </p>
      <ScenarioSelect className="shrink-0 [&_label]:sr-only" />
    </div>
  );
}
