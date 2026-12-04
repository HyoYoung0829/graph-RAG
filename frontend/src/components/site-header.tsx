"use client";

import { ClipboardCheck, FileText, Gavel, MessageSquareText, Search, Share2, Siren } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { BrandMark } from "@/components/brand-mark";
import { CommandPalette, useCommandPalette } from "@/components/command-palette";
import { SampleDataCard, SampleDataStrip } from "@/components/sample-data-notice";
import { cn } from "@/components/ui/cn";

type NavItem = { href: string; label: string; icon: typeof Search; match: (path: string) => boolean };

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "검색",
    items: [{ href: "/", label: "문서에 질문", icon: MessageSquareText, match: (path) => path === "/" }],
  },
  {
    label: "지식 베이스",
    items: [
      { href: "/graph", label: "지식 그래프", icon: Share2, match: (path) => path.startsWith("/graph") },
      { href: "/incidents", label: "사건", icon: Siren, match: (path) => path.startsWith("/incidents") },
      { href: "/recommendations", label: "안전권고", icon: Gavel, match: (path) => path.startsWith("/recommendations") },
      { href: "/reports", label: "보고서", icon: FileText, match: (path) => path.startsWith("/reports") },
    ],
  },
  {
    label: "실험",
    items: [{ href: "/evaluation", label: "검색 품질 평가", icon: ClipboardCheck, match: (path) => path.startsWith("/evaluation") }],
  },
];

const ALL_ITEMS = NAV_GROUPS.flatMap((group) => group.items);

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2.5 rounded-lg">
      <BrandMark className="size-8 shrink-0" />
      <span className="leading-tight">
        <span className="block text-[0.9375rem] font-bold tracking-[-0.02em]">철도안전 자료실</span>
        <span className="block text-xs text-ink-subtle">GraphRAG Workspace</span>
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

function SearchButton({ onOpen, className }: { onOpen: () => void; className?: string }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className={cn(
        "flex h-9 w-full items-center gap-2 rounded-lg bg-surface px-2.5 text-sm text-ink-subtle ring-1 ring-line transition-colors hover:text-ink hover:ring-line-strong",
        className,
      )}
    >
      <Search className="size-4" aria-hidden />
      <span className="flex-1 text-left">자료 바로 찾기</span>
      <kbd className="rounded bg-sunken px-1.5 font-sans text-[0.6875rem] font-semibold text-ink-muted ring-1 ring-line">Ctrl K</kbd>
    </button>
  );
}

/** 데스크톱 상단 내비게이션. */
export function WorkspaceBar() {
  const pathname = usePathname();
  const palette = useCommandPalette();

  return (
    <header className="workspace-bar">
      <SkipLink />
      <Brand />
      <nav aria-label="주요 화면">
        {ALL_ITEMS.map(({href, label, match, icon: Icon}) => <Link key={href} href={href} aria-current={match(pathname) ? "page" : undefined}><Icon size={15} aria-hidden />{label}</Link>)}
      </nav>
      <div className="workspace-tools"><SearchButton onOpen={palette.open} /><SampleDataCard /></div>
      <CommandPalette open={palette.isOpen} onOpenChange={palette.setOpen} />
    </header>
  );
}

/** 좁은 화면의 상단 막대. */
export function SiteTopBar() {
  const pathname = usePathname();
  const palette = useCommandPalette({ listenShortcut: false });

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface lg:hidden">
      <SkipLink />
      <div className="flex items-center justify-between gap-3 px-4 pb-2 pt-3">
        <Brand />
        <button
          type="button"
          onClick={palette.open}
          className="inline-flex size-9 items-center justify-center rounded-lg text-ink-muted ring-1 ring-line hover:text-ink"
          aria-label="사건·보고서·권고 찾기"
        >
          <Search className="size-4" aria-hidden />
        </button>
      </div>
      <nav aria-label="주요 화면" className="overflow-x-auto px-3 pb-2">
        <ul className="flex w-max gap-1">
          {ALL_ITEMS.map((item) => {
            const active = item.match(pathname);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex h-8 items-center rounded-lg px-3 text-[0.8125rem] font-medium whitespace-nowrap transition-colors",
                    active ? "bg-primary text-white" : "text-ink-muted hover:bg-sunken",
                  )}
                >
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <SampleDataStrip />
      <CommandPalette open={palette.isOpen} onOpenChange={palette.setOpen} />
    </header>
  );
}
