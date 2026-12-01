"use client";

import { BarChart3, Library, MessagesSquare } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "motion/react";

import { BrandMark } from "@/components/brand-mark";
import { SampleDataCard, SampleDataStrip } from "@/components/sample-data-notice";
import { cn } from "@/components/ui/cn";

const NAVIGATION = [
  { href: "/", label: "질문 비교", description: "답변과 근거 비교", icon: MessagesSquare, match: (path: string) => path === "/" },
  { href: "/documents", label: "수집 자료", description: "보고서와 수집 시점", icon: Library, match: (path: string) => path.startsWith("/documents") },
  { href: "/evaluation", label: "평가 결과", description: "유형별 개선·퇴보", icon: BarChart3, match: (path: string) => path.startsWith("/evaluation") },
];

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2.5 rounded-lg">
      <BrandMark className="size-8 shrink-0" />
      <span className="leading-tight">
        <span className="block text-[0.9375rem] font-semibold tracking-[-0.02em]">Rail Record Lens</span>
        <span className="block text-xs text-ink-subtle">철도사고 기록 비교 검토</span>
      </span>
    </Link>
  );
}

function SkipLink() {
  return (
    <a
      href="#main"
      className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:text-white"
    >
      본문으로 건너뛰기
    </a>
  );
}

/** 넓은 화면의 왼쪽 사이드바. */
export function SiteSidebar() {
  const pathname = usePathname();
  return (
    <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r border-line bg-surface/80 px-4 py-5 backdrop-blur lg:flex">
      <SkipLink />
      <div className="px-1"><Brand /></div>
      <nav aria-label="주요 화면" className="mt-8">
        <p className="px-2 text-[0.6875rem] font-semibold uppercase tracking-[0.08em] text-ink-subtle">Workspace</p>
        <ul className="mt-2 space-y-0.5">
          {NAVIGATION.map((item) => {
            const active = item.match(pathname);
            const Icon = item.icon;
            return (
              <li key={item.href} className="relative">
                {active && (
                  <motion.span
                    layoutId="sidebar-active"
                    className="absolute inset-0 rounded-lg bg-sunken"
                    transition={{ type: "spring", stiffness: 500, damping: 40 }}
                  />
                )}
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm transition-colors",
                    active ? "font-semibold text-ink" : "text-ink-muted hover:bg-sunken/60 hover:text-ink",
                  )}
                >
                  <Icon className={cn("size-[1.125rem] shrink-0", active ? "text-action" : "text-ink-subtle")} aria-hidden />
                  <span className="min-w-0">
                    <span className="block leading-tight">{item.label}</span>
                    <span className="block text-[0.6875rem] font-normal leading-tight text-ink-subtle">{item.description}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="mt-auto">
        <SampleDataCard />
        <p className="mt-3 px-1 text-[0.6875rem] leading-4 text-ink-subtle">V2 실험 · 원문 하이브리드 검색 대비 GraphRAG</p>
      </div>
    </aside>
  );
}

/** 좁은 화면의 상단 막대. */
export function SiteTopBar() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/85 backdrop-blur-md lg:hidden">
      <SkipLink />
      <div className="flex items-center justify-between gap-3 px-4 pb-2 pt-3">
        <Brand />
      </div>
      <nav aria-label="주요 화면" className="px-3 pb-2">
        <ul className="flex gap-1">
          {NAVIGATION.map((item) => {
            const active = item.match(pathname);
            const Icon = item.icon;
            return (
              <li key={item.href} className="flex-1">
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex h-9 items-center justify-center gap-1.5 rounded-lg text-[0.8125rem] font-medium transition-colors",
                    active ? "bg-primary text-white" : "text-ink-muted hover:bg-sunken",
                  )}
                >
                  <Icon className="size-4" aria-hidden />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <SampleDataStrip />
    </header>
  );
}
