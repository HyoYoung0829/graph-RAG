"use client";

import { BookOpenCheck, GitCompareArrows, Quote } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";

import { StateMessage } from "@/components/ui/state-message";
import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import { matchExampleQuestion } from "@/domain/question-match";
import type { CorpusSnapshot, ExampleQuestion } from "@/domain/types";

import { AskResultView } from "./ask-result";
import { RetrieverBadge } from "./retriever-badge";
import { QuestionForm } from "./question-form";
import { useAsk } from "./use-ask";

function ResultSkeleton({ snapshot }: { snapshot: CorpusSnapshot }) {
  return (
    <section aria-busy="true" aria-labelledby="loading-label">
      <p id="loading-label" role="status" className="flex items-center gap-2 text-sm text-ink-muted">
        <span className="relative flex size-2">
          <span className="absolute inline-flex size-full rounded-full bg-action opacity-60 motion-safe:animate-ping" />
          <span className="relative inline-flex size-2 rounded-full bg-action" />
        </span>
        {snapshot.label} 자료에서 두 방식으로 검색하는 중입니다…
      </p>
      <div className="mt-4 grid gap-5 lg:grid-cols-2">
        {(["baseline", "graphrag"] as const).map((retriever) => (
          <div key={retriever} className="rounded-2xl bg-surface p-6 shadow-[var(--shadow-lift)] ring-1 ring-line">
            <RetrieverBadge retriever={retriever} />
            <div className="mt-5 space-y-2.5" aria-hidden>
              <div className="skeleton h-4 w-11/12" />
              <div className="skeleton h-4 w-9/12" />
              <div className="skeleton mt-6 h-12 w-full" />
              <div className="skeleton h-12 w-full" />
              <div className="skeleton h-10 w-8/12" />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function IntroGuide() {
  const items = [
    { icon: GitCompareArrows, title: "두 방식을 나란히", text: "같은 자료·같은 근거 분량에서 기준선과 GraphRAG의 답을 비교합니다.", tone: "bg-baseline-soft text-[#0e6b84] ring-baseline/20" },
    { icon: Quote, title: "주장마다 원문 근거", text: "번호를 누르면 보고서 이름, 쪽, 발췌문이 열리고 원문 문맥으로 이동합니다.", tone: "bg-graph-soft text-[#6427c9] ring-graph/20" },
    { icon: BookOpenCheck, title: "확인 불가는 따로", text: "자료로 확인할 수 없는 내용은 답에 섞지 않고 이유와 함께 보류합니다.", tone: "bg-unresolved-soft text-unresolved ring-unresolved/20" },
  ];
  return (
    <section aria-label="화면 안내" className="grid gap-3 sm:grid-cols-3">
      {items.map(({ icon: Icon, title, text, tone }) => (
        <div key={title} className="rounded-2xl bg-surface p-5 shadow-[var(--shadow-card)] ring-1 ring-line">
          <span className={`flex size-9 items-center justify-center rounded-xl ring-1 ring-inset ${tone}`}>
            <Icon className="size-[1.125rem]" aria-hidden />
          </span>
          <h2 className="mt-3 text-sm font-semibold">{title}</h2>
          <p className="mt-1 text-[0.8125rem] leading-5 text-ink-muted">{text}</p>
        </div>
      ))}
    </section>
  );
}

function OutOfScope({ text, questions, onAsk }: { text: string; questions: ExampleQuestion[]; onAsk: (text: string) => void }) {
  return (
    <StateMessage tone="empty" title="예시 데이터로 답할 수 없는 질문입니다">
      <p>
        <q className="font-medium text-ink">{text}</q>에 대응하는 예시 답변이 없습니다. 지금은 백엔드가 연결되지 않아 새 답변을 생성하지 않고,
        미리 준비한 질문(또는 같은 핵심어를 포함한 입력)에만 답합니다.
      </p>
      <p className="mt-3 font-medium text-ink">이런 질문을 해 보세요</p>
      <ul className="mt-1.5 flex flex-wrap gap-1.5">
        {questions.map((question) => (
          <li key={question.id}>
            <button
              type="button"
              onClick={() => onAsk(question.text)}
              className="rounded-lg bg-surface px-2.5 py-1.5 text-left text-[0.8125rem] font-medium text-ink ring-1 ring-line transition-colors hover:bg-sunken hover:ring-line-strong"
            >
              {question.text}
            </button>
          </li>
        ))}
      </ul>
    </StateMessage>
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
      const [overview, questions] = await Promise.all([dataSource.getCorpusOverview(options), dataSource.listExampleQuestions(options)]);
      return { snapshots: overview.snapshots, questions };
    },
    { applyScenario: false },
  );

  const snapshots = meta.resource.status === "ready" ? meta.resource.data.snapshots : [];
  const questions = meta.resource.status === "ready" ? meta.resource.data.questions : [];
  const snapshot = snapshots.find((item) => item.id === requestedSnapshotId) ?? snapshots[0] ?? null;

  const { resource, retry } = useAsk(text, snapshot, snapshots);
  // 사용자가 새 질문을 고른 뒤에만 결과로 이동한다. 주소로 바로 들어온 경우는 화면 맨 위를 유지한다.
  const scrollToResult = useRef(false);

  useEffect(() => {
    if (!scrollToResult.current || resource.status === "loading") return;
    scrollToResult.current = false;
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const region = document.getElementById("ask-result-region");
    region?.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
    document.getElementById("result-question")?.focus({ preventScroll: true });
  }, [resource.status]);

  const navigate = useCallback(
    (next: { q?: string | null; at?: string }, mode: "push" | "replace") => {
      const params = new URLSearchParams(searchParams.toString());
      if (next.q !== undefined) {
        // 같은 질문을 다시 고르면 요청이 바뀌지 않으므로 바로 결과로 이동한다.
        if (next.q && next.q === text) document.getElementById("ask-result-region")?.scrollIntoView({ block: "start" });
        else scrollToResult.current = Boolean(next.q);
        if (next.q) params.set("q", next.q);
        else params.delete("q");
      }
      if (next.at) params.set("at", next.at);
      const url = `${pathname}?${params.toString()}`;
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
        {meta.resource.status === "error" ? meta.resource.message : "자료 기준 시점이 없습니다."}
      </StateMessage>
    );
  }

  const activeQuestion = text ? matchExampleQuestion(text, questions) : null;
  // 같은 질문의 시점만 바꿀 때는 새 답변이 올 때까지 직전 답변을 흐리게 유지해 화면이 튀지 않게 한다.
  const stale = resource.status === "loading" ? resource.stale : undefined;
  const refreshing = Boolean(stale && stale.text === text);
  const data = resource.status === "ready" ? resource.data : refreshing ? stale : undefined;

  return (
    <>
      <QuestionForm
        initialText={text ?? ""}
        activeQuestionId={activeQuestion?.id ?? null}
        questions={questions}
        snapshots={snapshots}
        snapshotId={snapshot.id}
        onAsk={(value) => navigate({ q: value, at: snapshot.id }, "push")}
        onSnapshotChange={(id) => navigate({ at: id }, "replace")}
      />

      <p role="status" className="sr-only">
        {data?.outcome.status === "answered" && !refreshing && `${data.snapshot.label} 기준 두 답변을 불러왔습니다.`}
        {data?.outcome.status === "out_of_scope" && "예시 데이터로 답할 수 없는 질문입니다."}
        {refreshing && `${snapshot.label} 기준 답변을 불러오는 중입니다.`}
      </p>
      <div id="ask-result-region" className="scroll-mt-40 lg:scroll-mt-6">
        {!text && <IntroGuide />}
        {text && resource.status === "loading" && !refreshing && <ResultSkeleton snapshot={snapshot} />}
        {text && resource.status === "error" && (
          <StateMessage tone="error" title="답변을 불러오지 못했습니다" onRetry={retry}>
            {resource.message}
          </StateMessage>
        )}
        {text && data?.outcome.status === "out_of_scope" && (
          <OutOfScope text={text} questions={questions} onAsk={(value) => navigate({ q: value, at: snapshot.id }, "push")} />
        )}
        {text && data?.outcome.status === "answered" && (
          <div aria-busy={refreshing || undefined} className={refreshing ? "pointer-events-none opacity-55 transition-opacity motion-reduce:transition-none" : undefined}>
            <AskResultView
              result={data.outcome.result}
              snapshot={data.snapshot}
              selectedSnapshotId={snapshot.id}
              snapshots={snapshots}
              onSnapshotChange={(id) => navigate({ at: id }, "replace")}
              previous={
                data.previous && data.previous.outcome.status === "answered"
                  ? { snapshot: data.previous.snapshot, result: data.previous.outcome.result }
                  : null
              }
            />
          </div>
        )}
      </div>
    </>
  );
}
