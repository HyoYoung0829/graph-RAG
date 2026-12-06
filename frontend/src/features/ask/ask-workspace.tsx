"use client";

import { ArrowLeft, ArrowRight, ArrowUpRight, BookOpen, FileStack, GitFork, Layers3, ListChecks } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { api, unwrap, type AskRequest, type EvaluationQuestion } from "@/api/client";
import { useResource } from "@/components/use-resource";
import { formatDate, today } from "@/domain/labels";

import { AskForm, type AskDraft } from "./ask-form";
import { TurnView, type Turn } from "./turn-view";

function emptyDraft(): AskDraft {
  return { question: "", as_of: today(), context: "", method: "graph_auto", verify: false };
}

/** 이 탭에서 물은 질문. 기준일과 상황까지 같이 남겨 누르면 같은 조건으로 다시 묻는다. */
type RecentQuestion = { question: string; as_of: string; context: string };
const HISTORY_KEY = "rail-search.questions";

function readQuestions(): RecentQuestion[] {
  if (typeof window === "undefined") return [];
  try {
    const value = JSON.parse(sessionStorage.getItem(HISTORY_KEY) ?? "[]");
    return Array.isArray(value)
      ? value.filter((item) => typeof item?.question === "string" && typeof item.as_of === "string").map((item) => ({ ...item, context: typeof item.context === "string" ? item.context : "" })).slice(0, 6)
      : [];
  } catch {
    return [];
  }
}

function storeQuestions(items: RecentQuestion[]) {
  try {
    sessionStorage.setItem(HISTORY_KEY, JSON.stringify(items));
  } catch {
    /* 사생활 보호 모드에서는 저장소를 못 쓸 수 있다. */
  }
}

function ExampleList({ questions, onPick }: { questions: EvaluationQuestion[]; onPick: (question: EvaluationQuestion) => void }) {
  // 앞 질문에 이어지는 질문(follows)은 혼자서는 뜻이 모자라 뺀다.
  const items = questions.filter((question) => !question.follows);
  return (
    <ul className="question-grid">
      {items.map((question) => (
        <li key={question.question_id}>
          <button type="button" onClick={() => onPick(question)} className="question-tile group" title={`기준일 ${formatDate(question.as_of)}${question.context ? ` · 상황: ${question.context}` : ""}`}>
            <span className="question-type font-mono">{question.question_id}</span>
            <span className="min-w-0 flex-1 text-sm font-medium">{question.question}</span>
            <ArrowRight className="size-4 shrink-0 text-ink-subtle transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none" aria-hidden />
          </button>
        </li>
      ))}
    </ul>
  );
}

function Collection() {
  const stats = useResource("stats", (signal) => unwrap(api.GET("/api/stats", { signal })));
  const recent = useResource("recent-reports", (signal) =>
    unwrap(api.GET("/api/reports", { params: { query: { sort: "published_date", order: "desc", page: 1, page_size: 3 } }, signal })),
  );
  const s = stats.resource.status === "ready" ? stats.resource.data : null;
  const count = (value: number | undefined) => (value === undefined ? "–" : value.toLocaleString("ko-KR"));
  return (
    <aside className="collection">
      <h2 className="desk-title">자료 보관함</h2>
      {[
        { label: "조사보고서", href: "/reports", count: s?.reports, icon: BookOpen },
        { label: "사고", href: "/incidents", count: s?.incidents, icon: Layers3 },
        { label: "안전권고", href: "/recommendations", count: s?.recommendations, icon: ListChecks },
      ].map(({ label, href, count: n, icon: Icon }) => (
        <Link key={href} href={href} className="collection-row">
          <Icon size={19} aria-hidden />
          <span>{label}</span>
          <strong>{count(n)}</strong>
          <ArrowUpRight size={13} aria-hidden />
        </Link>
      ))}
      <Link href="/graph" className="graph-entry">
        <GitFork size={18} aria-hidden /> 지식 그래프 탐색 <ArrowRight size={15} aria-hidden />
      </Link>
      <section className="recent-reports">
        <h2 className="desk-title">최근 공개 보고서</h2>
        {recent.resource.status === "loading" && <div className="skeleton h-40 w-full" aria-hidden />}
        {recent.resource.status === "error" && <p className="text-xs text-danger">보고서를 불러오지 못했습니다.</p>}
        {recent.resource.status === "ready" &&
          recent.resource.data.items.map((report) => (
            <Link key={report.report_id} href={`/reports/${encodeURIComponent(report.report_id)}`} className="report-preview">
              <span className="document-icon" aria-hidden><span>보고서</span><i /><i /><i /></span>
              <span>
                <small className="report-ref">{report.report_no ?? report.report_id}</small>
                <strong>{report.title}</strong>
                <small>{formatDate(report.published_date)} · {report.report_kind === "중간" ? "중간 보고서" : report.report_kind === "최종" ? "최종 보고서" : (report.report_kind ?? "보고서")}</small>
              </span>
            </Link>
          ))}
      </section>
    </aside>
  );
}

function AskEntry({
  draft,
  onDraft,
  onAsk,
  onPick,
  pending,
  recentQuestions,
  onClearHistory,
}: {
  draft: AskDraft;
  onDraft: (draft: AskDraft) => void;
  onAsk: () => void;
  onPick: (question: RecentQuestion) => void;
  pending: boolean;
  recentQuestions: RecentQuestion[];
  onClearHistory: () => void;
}) {
  const [showRecent, setShowRecent] = useState(recentQuestions.length > 0);
  const stats = useResource("stats", (signal) => unwrap(api.GET("/api/stats", { signal })));
  const questions = useResource("eval-questions", (signal) => unwrap(api.GET("/api/evaluation/questions", { signal })));
  const s = stats.resource.status === "ready" ? stats.resource.data : null;
  return (
    <div className="search-desk">
      <section className="search-cover">
        <div className="cover-heading">
          <div>
            <h1>조사보고서 검색</h1>
            <p className="cover-description">사고 원인과 안전권고를 질문하면 기준일까지 공개된 조사보고서와 사내 문서로 답하고, 문장마다 근거 번호를 붙입니다.</p>
          </div>
        </div>
        <AskForm draft={draft} onChange={onDraft} onSubmit={onAsk} pending={pending} inConversation={false} />
        <p className="cover-count">
          <FileStack size={14} aria-hidden /> 기준일 {formatDate(draft.as_of)}까지 공개된 보고서만 검색 · 보유 보고서 <strong>{s ? `${s.reports.toLocaleString("ko-KR")}건` : "–"}</strong>
          {s && <> · 마지막 공개 {formatDate(s.latest_published)}</>}
        </p>
      </section>

      <section className="desk-examples" aria-labelledby="examples-heading">
        <div className="question-switcher">
          <h2 id="examples-heading" className="sr-only">질문 목록</h2>
          <button type="button" aria-pressed={!showRecent} onClick={() => setShowRecent(false)}>평가 질문</button>
          <button type="button" aria-pressed={showRecent} onClick={() => setShowRecent(true)}>최근 질문 <span>{recentQuestions.length}</span></button>
        </div>
        {showRecent ? (
          recentQuestions.length ? (
            <>
              <ul className="question-grid">
                {recentQuestions.map((item) => (
                  <li key={JSON.stringify([item.question, item.as_of, item.context])}>
                    <button type="button" className="recent-question w-full text-left" onClick={() => onPick(item)}>
                      <span>{item.question}</span>
                      <small className="tabular">기준일 {formatDate(item.as_of)}</small>
                      <ArrowUpRight size={15} aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
              <button className="history-clear" type="button" onClick={onClearHistory}>기록 지우기</button>
            </>
          ) : (
            <p className="history-empty">이 탭에서 물은 질문이 여기에 표시됩니다.</p>
          )
        ) : (
          <>
            {questions.resource.status === "ready" && (
              <ExampleList questions={questions.resource.data} onPick={(question) => onPick({ question: question.question, as_of: question.as_of, context: question.context })} />
            )}
            {questions.resource.status === "loading" && <div className="skeleton h-40 w-full" aria-hidden />}
            {questions.resource.status === "error" && <p className="text-sm text-danger">평가 질문을 불러오지 못했습니다: {questions.resource.message}</p>}
            <p className="desk-note mt-3">최종 평가에 쓴 질문입니다. 누르면 그 질문의 기준일과 사용자 상황으로 바로 묻습니다.</p>
          </>
        )}
      </section>

      <Collection />
    </div>
  );
}

export function AskWorkspace() {
  const [draft, setDraft] = useState<AskDraft>(emptyDraft);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [recentQuestions, setRecentQuestions] = useState(readQuestions);
  const nextId = useRef(1);
  const pending = turns.some((turn) => turn.status === "pending");

  const remember = (item: RecentQuestion) => {
    const items = [item, ...recentQuestions.filter((old) => old.question !== item.question || old.as_of !== item.as_of || old.context !== item.context)].slice(0, 6);
    setRecentQuestions(items);
    storeQuestions(items);
  };

  const run = (id: number, request: AskRequest) => {
    unwrap(api.POST("/api/ask", { body: request }))
      .then((response) => setTurns((list) => list.map((turn) => (turn.id === id ? { ...turn, status: "done", response } : turn))))
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : "알 수 없는 오류";
        setTurns((list) => list.map((turn) => (turn.id === id ? { ...turn, status: "error", message } : turn)));
      });
  };

  const send = (input: AskDraft, base: Turn[]) => {
    // 같은 대화의 앞 질문과 답(화면에 보인 답 글), 그 답이 정한 집계 조건을 history로 보낸다.
    const history = base.flatMap((turn) =>
      turn.status === "done"
        ? [{ question: turn.request.question, answer: turn.response.text, conditions: turn.response.conditions ?? null, as_of: turn.request.as_of }]
        : [],
    );
    const request: AskRequest = { question: input.question.trim(), as_of: input.as_of, context: input.context.trim(), history, method: input.method, verify: input.verify };
    const id = nextId.current++;
    // 대화의 첫 질문만 최근 질문에 남긴다. 이어 묻는 질문은 앞 대화 없이는 뜻이 모자란다.
    if (base.length === 0) remember({ question: request.question, as_of: request.as_of, context: request.context ?? "" });
    setTurns([...base, { id, request, startedAt: Date.now(), status: "pending" }]);
    setDraft({ ...input, question: "" });
    run(id, request);
    requestAnimationFrame(() => {
      if (base.length === 0) window.scrollTo({ top: 0 });
      else document.getElementById(`turn-${id}`)?.scrollIntoView({ block: "start", behavior: "smooth" });
    });
  };

  const retry = (turn: Turn) => {
    setTurns((list) => list.map((item) => (item.id === turn.id ? { id: turn.id, request: turn.request, startedAt: Date.now(), status: "pending" } : item)));
    run(turn.id, turn.request);
  };

  const reset = () => {
    setTurns([]);
    setDraft(emptyDraft());
  };

  if (turns.length === 0) {
    return (
      <AskEntry
        draft={draft}
        onDraft={setDraft}
        onAsk={() => send(draft, [])}
        onPick={(item) => send({ ...item, method: draft.method, verify: draft.verify }, [])}
        pending={pending}
        recentQuestions={recentQuestions}
        onClearHistory={() => {
          setRecentQuestions([]);
          storeQuestions([]);
        }}
      />
    );
  }

  // 대화 중에 기준일을 바꾸면 앞 답이 다른 시점의 정보라 새 대화로 시작한다.
  const conversationAsOf = turns.at(-1)?.request.as_of;
  const asOfChanged = Boolean(conversationAsOf && draft.as_of !== conversationAsOf);

  return (
    <div className="space-y-8">
      <div className="result-navigation">
        <button type="button" onClick={reset} disabled={pending} className="inline-flex items-center gap-1 hover:text-ink disabled:opacity-40">
          <ArrowLeft className="size-3.5" aria-hidden />새 질문
        </button>
        <span>대화 {turns.length}개 · 다음 질문에는 앞 질문과 답이 함께 갑니다</span>
      </div>
      {turns.map((turn, index) => (
        <div key={turn.id} id={`turn-${turn.id}`} className="scroll-mt-6 border-b border-line pb-10 last:border-b-0">
          <TurnView turn={turn} first={index === 0} onRetry={() => retry(turn)} />
        </div>
      ))}
      <div className="sticky bottom-4 z-10">
        {asOfChanged && (
          <p role="status" className="mb-2 rounded-lg bg-unresolved-soft px-3 py-2 text-xs leading-5 text-ink shadow-[var(--shadow-card)] ring-1 ring-line">
            기준일을 {formatDate(conversationAsOf)}에서 {formatDate(draft.as_of)}(으)로 바꿨습니다. 앞 대화는 다른 시점의 정보라 이어받지 않고 새 대화로 시작합니다.
          </p>
        )}
        <AskForm draft={draft} onChange={setDraft} onSubmit={() => send(draft, asOfChanged ? [] : turns)} pending={pending} inConversation compact />
      </div>
    </div>
  );
}
