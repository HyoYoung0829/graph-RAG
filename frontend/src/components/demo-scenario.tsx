"use client";

import { MotionConfig } from "motion/react";
import { createContext, useCallback, useContext, useMemo, useSyncExternalStore, type ReactNode } from "react";

import type { DemoScenario } from "@/data-access";

const STORAGE_KEY = "demo-scenario";
const SCENARIOS: DemoScenario[] = ["normal", "slow", "error"];

const listeners = new Set<() => void>();

function readScenario(): DemoScenario {
  const stored = window.sessionStorage.getItem(STORAGE_KEY);
  return SCENARIOS.includes(stored as DemoScenario) ? (stored as DemoScenario) : "normal";
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

type DemoScenarioValue = { scenario: DemoScenario; setScenario: (scenario: DemoScenario) => void };

const DemoScenarioContext = createContext<DemoScenarioValue | null>(null);

/**
 * 예시 데이터 모드의 응답 상황(정상·지연·오류). 탭을 닫기 전까지 유지한다.
 * 애니메이션은 운영체제의 ‘동작 줄이기’ 설정을 따른다.
 */
export function DemoScenarioProvider({ children }: { children: ReactNode }) {
  const scenario = useSyncExternalStore(subscribe, readScenario, () => "normal" as const);

  const setScenario = useCallback((next: DemoScenario) => {
    window.sessionStorage.setItem(STORAGE_KEY, next);
    listeners.forEach((listener) => listener());
  }, []);

  const value = useMemo(() => ({ scenario, setScenario }), [scenario, setScenario]);
  return (
    <DemoScenarioContext.Provider value={value}>
      <MotionConfig reducedMotion="user">{children}</MotionConfig>
    </DemoScenarioContext.Provider>
  );
}

export function useDemoScenario() {
  const value = useContext(DemoScenarioContext);
  if (!value) throw new Error("DemoScenarioProvider 안에서 사용해야 합니다.");
  return value;
}
