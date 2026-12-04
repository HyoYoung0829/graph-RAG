"use client";

import { ArrowRight, ArrowUpRight, BookOpen, FileStack, GitFork, Layers3, ListChecks } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";

import type { ReportRow } from "@/domain/knowledge-types";
import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource, isSampleData } from "@/data-access";
import { QUESTION_TYPE_LABEL, formatDate } from "@/domain/labels";
import type { CorpusSnapshot, CorpusStats, ExampleQuestion } from "@/domain/types";

import { QuestionInput } from "./question-input";
import { ResultView } from "./result-view";
import { useAsk } from "./use-ask";

function ExampleList({ questions, onAsk }: { questions: ExampleQuestion[]; onAsk: (text: string) => void }) {
  return (
    <ul className="question-grid">
      {questions.map((question) => (
        <li key={question.id}>
          <button
            type="button"
            onClick={() => onAsk(question.text)}
            className="question-tile group"
          >
            <span className="question-type">{QUESTION_TYPE_LABEL[question.type]}</span>
            <span className="min-w-0 flex-1 text-sm font-medium">{question.text}</span>
            <ArrowRight className="size-4 shrink-0 text-ink-subtle transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none" aria-hidden />
          </button>
        </li>
      ))}
    </ul>
  );
}

function AskEntry({
  stats,
  recentReports,
  questions,
  snapshots,
  snapshotId,
  onAsk,
  onSnapshotChange,
}: {
  stats: CorpusStats;
  recentReports: ReportRow[];
  questions: ExampleQuestion[];
  snapshots: CorpusSnapshot[];
  snapshotId: string;
  onAsk: (text: string) => void;
  onSnapshotChange: (id: string) => void;
}) {
  return (
    <div className="search-desk">
      <section className="search-cover">
        <div className="cover-heading"><div>
          
          <h1>조사보고서 검색</h1>
          <p className="cover-description">사고 원인과 안전권고를 질문하고, 답변의 근거가 된 문단을 확인하세요.</p>
        </div>
</div>
        <QuestionInput initialText="" snapshots={snapshots} snapshotId={snapshotId} onAsk={onAsk} onSnapshotChange={onSnapshotChange} />
        <p className="cover-count"><FileStack size={14} aria-hidden /> 선택한 기준일의 검색 대상 <strong>{snapshots.find(item => item.id === snapshotId)?.documentIds.length}건</strong></p>
      </section>
      <section className="desk-examples" aria-labelledby="examples-heading">
        <h2 id="examples-heading" className="desk-title">업무별 질문</h2>
        {isSampleData && <p className="desk-note">예시 질문을 선택하면 준비된 답변과 인용 문단을 확인할 수 있습니다.</p>}
        <ExampleList questions={questions} onAsk={onAsk} />
      </section>
      <aside className="collection"><h2 className="desk-title">자료 보관함</h2>

        {[
          { label: "조사보고서", href: "/reports", count: stats.reports, icon: BookOpen },
          { label: "사건 기록", href: "/incidents", count: stats.incidents, icon: Layers3 },
          { label: "안전권고", href: "/recommendations", count: stats.recommendations, icon: ListChecks },
        ].map(({label,href,count,icon: Icon}) => <Link key={href} href={href} className="collection-row"><Icon size={19} aria-hidden/><span>{label}</span><strong>{count}</strong><ArrowUpRight size={13} aria-hidden/></Link>)}
        <Link href="/graph" className="graph-entry"><GitFork size={18} aria-hidden/> 지식 그래프 탐색 <ArrowRight size={15} aria-hidden/></Link>
        <section className="recent-reports">
          <h2 className="desk-title">최근 공개 보고서</h2>
          {recentReports.map(report => <Link key={report.id} href={`/reports/${report.id}`} className="report-preview">
            <span className="document-icon" aria-hidden><BookOpen size={20} /></span>
            <span><strong>{report.title}</strong><small>{formatDate(report.publishedAt)} · {report.kind === "interim_report" ? "중간 조사 결과" : "최종 보고서"}</small></span>
          </Link>)}
        </section>
      </aside>
    </div>
  );
}

function ResultSkeleton() {
  return (
    <div aria-busy="true" className="space-y-6">
      <p role="status" className="text-sm text-ink-muted">보고서에서 근거를 찾는 중입니다…</p>
      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_25rem]" aria-hidden>
        <div className="space-y-3">
          <div className="skeleton h-7 w-2/3" />
          <div className="skeleton h-5 w-full" />
          <div className="skeleton h-5 w-5/6" />
          <div className="skeleton mt-6 h-14 w-full" />
          <div className="skeleton h-14 w-full" />
          <div className="skeleton h-40 w-full" />
        </div>
        <div className="skeleton hidden h-96 xl:block" />
      </div>
    </div>
  );
}

function OutOfScope({ text, questions, onAsk }: { text: string; questions: ExampleQuestion[]; onAsk: (text: string) => void }) {
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <StateMessage tone="empty" title="이 질문에는 답을 준비하지 못했습니다">
        <p>
          <q className="font-medium text-ink">{text}</q>에 대한 예시 답변이 없습니다. 지금은 백엔드가 연결되지 않아 새 답변을 만들지 않고, 준비한 질문에만 답합니다.
        </p>
      </StateMessage>
      <ExampleList questions={questions} onAsk={onAsk} />
    </div>
  );
}

export function AskWorkspace() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const text = searchParams.get("q")?.trim() || null;
  const requestedSnapshotId = searchParams.get("at");

  const meta = useResource(
    "ask-meta",
    async (options) => {
      const [snapshots, questions, stats, reports] = await Promise.all([
        dataSource.listSnapshots(options),
        dataSource.listExampleQuestions(options),
        dataSource.getCorpusStats(options),
        dataSource.listReports({ page: 1, pageSize: 3, sort: { field: "publishedAt", direction: "desc" } }, options),
      ]);
      return { snapshots, questions, stats, recentReports: reports.items };
    },
    { applyScenario: false },
  );

  const snapshots = meta.resource.status === "ready" ? meta.resource.data.snapshots : [];
  // 기본은 최신 자료다.
  const snapshot = snapshots.find((item) => item.id === requestedSnapshotId) ?? snapshots[snapshots.length - 1] ?? null;
  const { resource, retry } = useAsk(text, snapshot, snapshots);
  const focusResult = useRef(false);

  useEffect(() => {
    if (!focusResult.current || resource.status !== "ready") return;
    focusResult.current = false;
    window.scrollTo({ top: 0 });
    document.getElementById("result-question")?.focus({ preventScroll: true });
  }, [resource.status]);

  const navigate = useCallback(
    (next: { q?: string | null; at?: string }, mode: "push" | "replace") => {
      const params = new URLSearchParams(searchParams.toString());
      if (next.q !== undefined) {
        focusResult.current = Boolean(next.q) && next.q !== text;
        if (next.q) params.set("q", next.q);
        else params.delete("q");
      }
      if (next.at) params.set("at", next.at);
      const query = params.toString();
      const url = query ? `${pathname}?${query}` : pathname;
      if (mode === "push") router.push(url, { scroll: false });
      else router.replace(url, { scroll: false });
    },
    [pathname, router, searchParams, text],
  );

  if (meta.resource.status === "loading") {
    return <p role="status" className="text-sm text-ink-muted">화면을 준비하는 중입니다…</p>;
  }
  if (meta.resource.status === "error" || !snapshot) {
    return (
      <StateMessage tone="error" title="질문 화면을 불러오지 못했습니다" onRetry={meta.retry}>
        {meta.resource.status === "error" ? meta.resource.message : "자료 기준일 정보가 없습니다."}
      </StateMessage>
    );
  }

  const { questions, stats } = meta.resource.data;
  const ask = (value: string) => navigate({ q: value, at: snapshot.id }, "push");
  const changeSnapshot = (id: string) => navigate({ at: id }, "replace");

  if (!text) {
    return <AskEntry recentReports={meta.resource.data.recentReports} stats={stats} questions={questions} snapshots={snapshots} snapshotId={snapshot.id} onAsk={ask} onSnapshotChange={changeSnapshot} />;
  }

  // 같은 질문의 기준일만 바꿀 때는 새 답변이 올 때까지 직전 답변을 흐리게 유지해 화면이 튀지 않게 한다.
  const stale = resource.status === "loading" ? resource.stale : undefined;
  const refreshing = Boolean(stale && stale.text === text);
  const data = resource.status === "ready" ? resource.data : refreshing ? stale : undefined;

  return (
    <div className="space-y-8">
      <QuestionInput compact initialText={text} snapshots={snapshots} snapshotId={snapshot.id} onAsk={ask} onSnapshotChange={changeSnapshot} />

      <p role="status" className="sr-only">
        {data?.outcome.status === "answered" && !refreshing && "답변을 불러왔습니다."}
        {data?.outcome.status === "out_of_scope" && "이 질문에는 답을 준비하지 못했습니다."}
        {refreshing && "선택한 기준일로 답변을 다시 불러오는 중입니다."}
      </p>

      {resource.status === "loading" && !refreshing && <ResultSkeleton />}
      {resource.status === "error" && (
        <StateMessage tone="error" title="답변을 불러오지 못했습니다" onRetry={retry}>{resource.message}</StateMessage>
      )}
      {data?.outcome.status === "out_of_scope" && <OutOfScope text={text} questions={questions} onAsk={ask} />}
      {data?.outcome.status === "answered" && (
        <div aria-busy={refreshing || undefined} className={refreshing ? "pointer-events-none opacity-55 transition-opacity motion-reduce:transition-none" : undefined}>
          <ResultView
            result={data.outcome.result}
            snapshot={data.snapshot}
            previous={data.previous && data.previous.outcome.status === "answered" ? { snapshot: data.previous.snapshot, result: data.previous.outcome.result } : null}
          />
        </div>
      )}
    </div>
  );
}
