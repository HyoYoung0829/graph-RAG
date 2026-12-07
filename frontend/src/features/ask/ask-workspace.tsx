"use client";

import { ArrowUpRight, BookOpen, CornerDownRight, GitFork, History, Layers3, ListChecks, MessageSquarePlus, X } from "lucide-react";
import Link from "next/link";
import { Popover } from "radix-ui";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { api, unwrap, type AskRequest, type EvaluationQuestion } from "@/api/client";
import { cn } from "@/components/ui/cn";
import { useResource } from "@/components/use-resource";
import { ANSWERABILITY_NAME, asOfLabel, formatDate, isPastAsOf, today } from "@/domain/labels";

import { AskForm, type AskDraft } from "./ask-form";
import { BotMark } from "./bot-mark";
import {
  CONVERSATIONS_KEY,
  LEGACY_QUESTIONS_KEY,
  nextTurnId,
  parseConversations,
  storeConversations,
  updateTurn,
  upsertConversation,
  type Conversation,
} from "./conversations";
import { EvidenceDrawer } from "./evidence-drawer";
import { TurnView, type Turn } from "./turn-view";

function emptyDraft(): AskDraft {
  return { question: "", as_of: today(), context: "", method: "graph_auto", verify: false };
}

/* ───────── 빈 화면 ───────── */

/** 평가 질문지의 대표 상황 셋. 질문 ID 앞부분(s1·s2·s3)으로 나눈다. */
const EXAMPLES_PER_SCENARIO = 4;

/** 평가 질문지의 답할 수 있는 정도(A~D). 예시가 '모른다고 해야 맞는' 질문인지 미리 알려 준다. */
const EXPECT_NAME: Record<string, string> = { A: "답할 수 있음", B: "일부만 답함", C: "자료 없음 · 보류가 정답", D: "단정하지 않아야 함" };
const EXPECT_TONE: Record<string, string> = { A: "bg-supported-soft text-supported", B: "bg-action-soft text-action", C: "bg-sunken text-ink-muted", D: "bg-sunken text-ink-muted" };
const EXPECT_ORDER: Record<string, number> = { A: 0, B: 1, C: 2, D: 3 };
const SCENARIOS: Record<string, string> = { s1: "새 사고 직후", s2: "신규 설비 도입 검토", s3: "안전회의 준비" };

/** 예시는 상황 문장을 질문 앞에 붙여 한 문장으로 묻는다. 상황 칸을 따로 쓰지 않아도 된다는 것을 보여 준다. */
/**
 * 예시를 물을 기준일. 질문지의 가장 늦은 기준일(질문지를 고정한 날, 2026-12-04)은 "지금"을 가정한 질문이라 오늘로 묻는다.
 * 그 사이 새로 들어온 자료가 없으면 답은 같다. 사고 당일처럼 일부러 과거로 돌아간 질문만 그 날짜로 묻는다. 평가는 질문지 날짜 그대로 돈다.
 */
function exampleAsOf(question: EvaluationQuestion, fixedDate: string) {
  return question.as_of === fixedDate ? today() : question.as_of;
}

function exampleText(question: EvaluationQuestion) {
  return [question.context.trim(), question.question.trim()].filter(Boolean).join(" ");
}

function ExampleCards({ onPick }: { onPick: (question: EvaluationQuestion, asOf: string) => void }) {
  const questions = useResource("eval-questions", (signal) => unwrap(api.GET("/api/evaluation/questions", { signal })));
  const [open, setOpen] = useState<Record<string, boolean>>({});
  if (questions.resource.status === "loading") return <div className="grid gap-3 md:grid-cols-3" aria-hidden>{[0, 1, 2].map((i) => <div key={i} className="skeleton h-48" />)}</div>;
  if (questions.resource.status === "error") return <p className="text-sm text-danger">질문 예시를 불러오지 못했습니다: {questions.resource.message}</p>;
  // 앞 질문에 이어지는 질문(follows)은 혼자서는 뜻이 모자라 뺀다.
  const fixedDate = questions.resource.data.reduce((latest, item) => (item.as_of > latest ? item.as_of : latest), "");
  const groups = new Map<string, EvaluationQuestion[]>();
  for (const question of questions.resource.data.filter((item) => !item.follows)) {
    const key = question.question_id.split("-")[0];
    groups.set(key, [...(groups.get(key) ?? []), question]);
  }
  // 답할 수 있는 질문을 위로 올린다.
  for (const items of groups.values()) items.sort((a, b) => (EXPECT_ORDER[a.answerability] ?? 9) - (EXPECT_ORDER[b.answerability] ?? 9));
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {[...groups].map(([key, items]) => (
        <section key={key} aria-label={SCENARIOS[key] ?? key} className="rounded-2xl bg-paper/60 p-3 ring-1 ring-line">
          <h3 className="px-1 text-xs font-semibold text-ink-muted">{SCENARIOS[key] ?? key}</h3>
          <ul className="mt-2 space-y-1.5">
            {(open[key] ? items : items.slice(0, EXAMPLES_PER_SCENARIO)).map((question) => (
              <li key={question.question_id}>
                <button
                  type="button"
                  onClick={() => onPick(question, exampleAsOf(question, fixedDate))}
                  title={`기준일 ${formatDate(exampleAsOf(question, fixedDate))}`}
                  className="group flex w-full items-start gap-2 rounded-xl bg-surface px-3 py-2.5 text-left text-[0.8125rem] leading-5 shadow-[var(--shadow-card)] ring-1 ring-line transition-colors hover:bg-action-soft/60 hover:ring-action/30"
                >
                  <span className="min-w-0 flex-1">
                    {exampleText(question)}
                    <span className="mt-1.5 flex flex-wrap gap-1 text-[0.6875rem]">
                      <span className={cn("tabular rounded px-1.5 py-0.5", isPastAsOf(exampleAsOf(question, fixedDate)) ? "bg-unresolved-soft text-unresolved" : "bg-sunken text-ink-muted")}>{asOfLabel(exampleAsOf(question, fixedDate))}</span>
                      <span className={cn("rounded px-1.5 py-0.5", EXPECT_TONE[question.answerability] ?? "bg-sunken text-ink-muted")}>{EXPECT_NAME[question.answerability] ?? ANSWERABILITY_NAME[question.answerability] ?? question.answerability}</span>
                    </span>
                  </span>
                  <ArrowUpRight className="mt-0.5 size-3.5 shrink-0 text-ink-subtle group-hover:text-action" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
          {items.length > EXAMPLES_PER_SCENARIO && (
            <button type="button" onClick={() => setOpen((old) => ({ ...old, [key]: !old[key] }))} className="mt-2 px-1 text-xs font-semibold text-action hover:underline">
              {open[key] ? "접기" : `${items.length - EXAMPLES_PER_SCENARIO}개 더 보기`}
            </button>
          )}
        </section>
      ))}
    </div>
  );
}

function Welcome({ form, onPick }: { form: React.ReactNode; onPick: (question: EvaluationQuestion, asOf: string) => void }) {
  return (
    <div className="mx-auto w-full max-w-4xl space-y-10 pb-10 pt-6 sm:pt-[9vh]">
      <div className="mx-auto max-w-3xl space-y-5">
        <div className="text-center">
          <BotMark className="mx-auto size-11" />
          <h1 className="mt-3 text-[1.625rem] font-bold tracking-[-0.035em] sm:text-[1.875rem]">철도안전 챗봇 에이전트</h1>
          <p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-ink-muted">
            철도사고 조사보고서와 사내 문서를 근거로 답하고, 문장마다 근거 번호를 붙입니다. 상황을 질문에 함께 적으면 더 정확하게 찾고, 답을 받은 뒤 &ldquo;그중 화물열차는?&rdquo;처럼 이어서 물을 수 있습니다.
          </p>
        </div>
        {form}
      </div>
      <section aria-labelledby="examples-heading" className="space-y-3">
        <h2 id="examples-heading" className="text-center text-xs font-semibold text-ink-subtle">이렇게 물어보세요 · 평가 질문지의 질문이며, 누르면 바로 묻습니다. 사고 당일 질문만 그날 시점으로 묻습니다</h2>
        <p className="text-center text-[0.6875rem] text-ink-subtle">&ldquo;보류가 정답&rdquo;인 질문은 그 시점에 자료가 없어, 지어내지 않고 모른다고 하는지 보는 질문입니다.</p>
        <ExampleCards onPick={onPick} />
      </section>
      <Collection className="lg:hidden" />
    </div>
  );
}

/** 자료 보관함. 작게: 수 세 개와 최근 공개 보고서. */
function Collection({ className }: { className?: string }) {
  const stats = useResource("stats", (signal) => unwrap(api.GET("/api/stats", { signal })));
  const recent = useResource("recent-reports", (signal) =>
    unwrap(api.GET("/api/reports", { params: { query: { sort: "published_date", order: "desc", page: 1, page_size: 3 } }, signal })),
  );
  const s = stats.resource.status === "ready" ? stats.resource.data : null;
  const count = (value: number | undefined) => (value === undefined ? "–" : value.toLocaleString("ko-KR"));
  return (
    <section aria-labelledby="collection-heading" className={cn("space-y-2 text-xs", className)}>
      <h2 id="collection-heading" className="font-semibold text-ink-subtle">자료 보관함</h2>
      <div className="flex flex-wrap gap-1.5">
        {[
          { label: "보고서", href: "/reports", n: s?.reports, icon: BookOpen },
          { label: "사고", href: "/incidents", n: s?.incidents, icon: Layers3 },
          { label: "권고", href: "/recommendations", n: s?.recommendations, icon: ListChecks },
          { label: "그래프", href: "/graph", n: undefined, icon: GitFork },
        ].map(({ label, href, n, icon: Icon }) => (
          <Link key={href} href={href} className="inline-flex h-7 items-center gap-1 rounded-full px-2.5 text-ink-muted ring-1 ring-line hover:text-action hover:ring-action/30">
            <Icon className="size-3.5" aria-hidden />
            {label}
            {href !== "/graph" && <strong className="tabular font-semibold text-ink">{count(n)}</strong>}
          </Link>
        ))}
      </div>
      {recent.resource.status === "ready" && recent.resource.data.items.length > 0 && (
        <div>
          <p className="mb-1 text-ink-subtle">최근 공개 보고서{s ? ` · 마지막 공개 ${formatDate(s.latest_published)}` : ""}</p>
          <ul className="space-y-0.5">
            {recent.resource.data.items.map((report) => (
              <li key={report.report_id}>
                <Link href={`/reports/${encodeURIComponent(report.report_id)}`} className="group flex items-start gap-1 rounded-md py-1 text-ink-muted hover:text-action">
                  <span className="line-clamp-2 min-w-0 flex-1 leading-5">{report.title}</span>
                  <ArrowUpRight className="mt-0.5 size-3 shrink-0 opacity-50 group-hover:opacity-100" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

/* ───────── 지난 대화 목록 ───────── */

function HistoryList({ conversations, activeId, onOpen, onClear }: { conversations: Conversation[]; activeId: string | null; onOpen: (id: string) => void; onClear: () => void }) {
  if (conversations.length === 0) return <p className="px-2 text-xs leading-5 text-ink-subtle">이 탭에서 나눈 대화가 여기에 남습니다. 탭을 닫으면 사라집니다.</p>;
  return (
    <div className="space-y-1">
      <ul className="space-y-0.5">
        {conversations.map((conversation) => (
          <li key={conversation.id}>
            <button
              type="button"
              onClick={() => onOpen(conversation.id)}
              aria-current={conversation.id === activeId ? "true" : undefined}
              className={cn(
                "w-full rounded-lg px-2.5 py-2 text-left text-[0.8125rem] leading-5 transition-colors",
                conversation.id === activeId ? "bg-action-soft font-semibold text-action" : "text-ink-muted hover:bg-sunken hover:text-ink",
              )}
            >
              <span className="line-clamp-2">{conversation.title}</span>
              <span className="mt-0.5 block text-[0.6875rem] font-normal text-ink-subtle">
                질문 {conversation.turns.length}개 · 기준일 {formatDate(conversation.turns[0].request.as_of)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <button type="button" onClick={onClear} className="px-2.5 text-[0.6875rem] text-ink-subtle hover:text-ink">기록 지우기</button>
    </div>
  );
}

/* ───────── 작업 공간 ───────── */

const subscribeNothing = () => () => {};

/**
 * 챗봇 에이전트 화면. 저장된 대화를 sessionStorage에서 읽어야 해서 브라우저에서만 그린다(서버 렌더와 어긋나지 않게).
 */
export function AskWorkspace() {
  const hydrated = useSyncExternalStore(subscribeNothing, () => true, () => false);
  if (!hydrated) return <div className="mx-auto max-w-3xl space-y-3 pt-10" aria-hidden><div className="skeleton h-8 w-1/2" /><div className="skeleton h-24" /></div>;
  return <ChatWorkspace />;
}

function readStored(): Conversation[] {
  try {
    return parseConversations(sessionStorage.getItem(CONVERSATIONS_KEY));
  } catch {
    return [];
  }
}

/** 이벤트 처리에서만 부르는 현재 시각. */
function now() {
  return Date.now();
}

type DrawerState = { turnId: number; selected: number | null; nonce: number };

function ChatWorkspace() {
  const [conversations, setConversations] = useState<Conversation[]>(readStored);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [draft, setDraft] = useState<AskDraft>(emptyDraft);
  const [drawer, setDrawer] = useState<DrawerState | null>(null);
  const [replyTo, setReplyTo] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const nextId = useRef(nextTurnId(conversations));
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const active = conversations.find((conversation) => conversation.id === activeId) ?? null;
  const turns = active?.turns ?? [];
  // API 서버는 한 번에 하나씩 처리하므로, 어느 대화든 기다리는 질문이 있으면 새로 보내지 않는다.
  const pending = conversations.some((conversation) => conversation.turns.some((turn) => turn.status === "pending"));

  useEffect(() => {
    storeConversations(sessionStorage, conversations);
    try {
      sessionStorage.removeItem(LEGACY_QUESTIONS_KEY);
    } catch {
      /* 저장소를 못 쓰면 지울 것도 없다. */
    }
  }, [conversations]);

  const run = (id: number, request: AskRequest) => {
    unwrap(api.POST("/api/ask", { body: request }))
      .then((response) => setConversations((list) => updateTurn(list, id, (turn) => ({ ...turn, status: "done", response }))))
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : "알 수 없는 오류";
        setConversations((list) => updateTurn(list, id, (turn) => ({ id: turn.id, request: turn.request, startedAt: turn.startedAt, status: "error", message })));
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
    const turn: Turn = { id, request, startedAt: now(), status: "pending" };
    const conversation: Conversation =
      base.length > 0 && active
        ? { ...active, turns: [...base, turn], updatedAt: turn.startedAt }
        : { id: `c${turn.startedAt.toString(36)}${id}`, title: request.question, updatedAt: turn.startedAt, turns: [turn] };
    setConversations((list) => upsertConversation(list, conversation));
    setActiveId(conversation.id);
    setDraft({ ...input, question: "" });
    setReplyTo(null);
    run(id, request);
    requestAnimationFrame(() => document.getElementById(`turn-${id}`)?.scrollIntoView({ block: "start", behavior: "smooth" }));
  };

  const retry = (turn: Turn) => {
    setConversations((list) => updateTurn(list, turn.id, () => ({ id: turn.id, request: turn.request, startedAt: now(), status: "pending" })));
    run(turn.id, turn.request);
  };

  const newConversation = () => {
    setActiveId(null);
    setDrawer(null);
    setReplyTo(null);
    setDraft(emptyDraft());
    requestAnimationFrame(() => inputRef.current?.focus());
  };

  const openConversation = (id: string) => {
    const conversation = conversations.find((item) => item.id === id);
    setActiveId(id);
    setHistoryOpen(false);
    setDrawer(null);
    setReplyTo(null);
    // 이어 물을 때 같은 조건이 가도록 그 대화의 마지막 질문 조건을 입력창에 둔다.
    const last = conversation?.turns.at(-1)?.request;
    if (last) setDraft({ question: "", as_of: last.as_of, context: last.context ?? "", method: last.method ?? "graph_auto", verify: last.verify ?? false });
    requestAnimationFrame(() => window.scrollTo({ top: 0 }));
  };

  const clearHistory = () => {
    setConversations((list) => list.filter((conversation) => conversation.turns.some((turn) => turn.status === "pending")));
    setActiveId((id) => (conversations.find((item) => item.id === id)?.turns.some((turn) => turn.status === "pending") ? id : null));
    setDrawer(null);
  };

  const closeDrawer = useCallback(() => setDrawer(null), []);
  const drawerTurn = drawer ? turns.find((turn) => turn.id === drawer.turnId) : undefined;

  // 대화 중에 기준일을 바꾸면 앞 답이 다른 시점의 정보라 새 대화로 시작한다.
  const conversationAsOf = turns.at(-1)?.request.as_of;
  const asOfChanged = Boolean(conversationAsOf && draft.as_of !== conversationAsOf);
  const inConversation = turns.length > 0 && !asOfChanged;

  const form = (
    <AskForm
      ref={inputRef}
      draft={draft}
      onChange={setDraft}
      onSubmit={() => send(draft, asOfChanged ? [] : turns)}
      pending={pending}
      inConversation={inConversation}
      placeholder={replyTo && !asOfChanged ? "되물은 내용에 답하세요" : undefined}
    />
  );

  const historyList = <HistoryList conversations={conversations} activeId={activeId} onOpen={openConversation} onClear={clearHistory} />;
  const newButton = (
    <button
      type="button"
      onClick={newConversation}
      disabled={turns.length === 0}
      className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-surface px-3 text-[0.8125rem] font-semibold text-ink ring-1 ring-line hover:ring-line-strong disabled:opacity-50"
    >
      <MessageSquarePlus className="size-4" aria-hidden />새 대화
    </button>
  );

  return (
    <div
      className={cn(
        "-mb-20 grid items-start gap-x-6 lg:grid-cols-[13.5rem_minmax(0,1fr)]",
        drawerTurn?.status === "done" && "xl:grid-cols-[13.5rem_minmax(0,1fr)_24rem]",
      )}
    >
      {/* 넓은 화면: 왼쪽 지난 대화 */}
      <aside aria-label="지난 대화" className="sticky top-6 hidden max-h-[calc(100dvh-7rem)] flex-col gap-4 overflow-y-auto pb-6 lg:flex">
        {newButton}
        <div>
          <h2 className="mb-1.5 flex items-center gap-1.5 px-2 text-xs font-semibold text-ink-subtle"><History className="size-3.5" aria-hidden />지난 대화</h2>
          {historyList}
        </div>
        <Collection className="mt-auto border-t border-line px-1 pt-4" />
      </aside>

      <section aria-label="대화" className="flex min-h-[calc(100dvh-13rem)] min-w-0 flex-col lg:min-h-[calc(100dvh-8rem)]">
        {/* 좁은 화면: 위쪽 막대 */}
        <div className="mb-3 flex items-center justify-between gap-2 lg:hidden">
          <Popover.Root open={historyOpen} onOpenChange={setHistoryOpen}>
            <Popover.Trigger className="inline-flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-[0.8125rem] font-medium text-ink-muted ring-1 ring-line hover:text-ink">
              <History className="size-4" aria-hidden />지난 대화 <span className="tabular text-ink-subtle">{conversations.length}</span>
            </Popover.Trigger>
            <Popover.Portal>
              <Popover.Content align="start" sideOffset={6} collisionPadding={12} className="z-50 max-h-[60dvh] w-[min(20rem,calc(100vw-1.5rem))] overflow-y-auto rounded-xl bg-surface p-2 shadow-[var(--shadow-float)] ring-1 ring-line outline-none">
                {historyList}
              </Popover.Content>
            </Popover.Portal>
          </Popover.Root>
          {newButton}
        </div>

        <div className="flex-1">
          {turns.length === 0 ? (
            <Welcome form={form} onPick={(question, asOf) => send({ question: exampleText(question), as_of: asOf, context: "", method: draft.method, verify: draft.verify }, [])} />
          ) : (
            <div className="mx-auto w-full max-w-3xl space-y-8 pb-8">
              {isPastAsOf(conversationAsOf) && (
                <div role="note" className="sticky top-2 z-10 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-unresolved-soft px-4 py-2.5 text-xs leading-5 text-ink shadow-[var(--shadow-card)] ring-1 ring-unresolved-line">
                  <History className="size-4 shrink-0 text-unresolved" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <strong className="font-semibold text-unresolved">과거 시점 대화 · {formatDate(conversationAsOf)}</strong> 그날까지 공개된 보고서와 작성된 사내 문서만으로 답합니다. 그 뒤에 나온 자료는 보지 않습니다.
                  </span>
                  <button type="button" onClick={newConversation} disabled={pending} className="shrink-0 font-semibold text-action hover:underline disabled:opacity-50">오늘 기준으로 새 대화</button>
                </div>
              )}
              {turns.map((turn) => (
                <div key={turn.id} id={`turn-${turn.id}`} className="scroll-mt-28 lg:scroll-mt-6">
                  <TurnView
                    turn={turn}
                    onRetry={() => retry(turn)}
                    onCite={(n) => setDrawer((old) => ({ turnId: turn.id, selected: n, nonce: (old?.nonce ?? 0) + 1 }))}
                    onReply={(question) => {
                      setReplyTo(question);
                      inputRef.current?.focus();
                    }}
                  />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* 대화가 시작되면 입력창을 화면 아래에 고정한다 */}
        {turns.length > 0 && (
          <div className="sticky bottom-0 z-20 -mx-1 bg-surface px-1 pb-3 pt-2 sm:pb-5">
            <div className="mx-auto w-full max-w-3xl space-y-2">
              {asOfChanged && (
                <p role="status" className="rounded-lg bg-unresolved-soft px-3 py-2 text-xs leading-5 text-ink ring-1 ring-unresolved-line">
                  기준일을 {formatDate(conversationAsOf)}에서 {formatDate(draft.as_of)}(으)로 바꿨습니다. 앞 대화는 다른 시점의 정보라 이어받지 않고 새 대화로 시작합니다.
                </p>
              )}
              {replyTo && !asOfChanged && (
                <p className="flex items-start gap-1.5 rounded-lg bg-new-soft px-3 py-2 text-xs leading-5 text-ink ring-1 ring-new/20">
                  <CornerDownRight className="mt-0.5 size-3.5 shrink-0 text-new" aria-hidden />
                  <span className="min-w-0 flex-1"><span className="font-semibold text-new">되물음에 답하는 중</span> · {replyTo}</span>
                  <button type="button" onClick={() => setReplyTo(null)} aria-label="되물음 답하기 취소" className="text-ink-subtle hover:text-ink"><X className="size-3.5" aria-hidden /></button>
                </p>
              )}
              {form}
              {inConversation && <p className="hidden text-center sm:block text-[0.6875rem] text-ink-subtle">다음 질문에는 이 대화의 앞 질문 {turns.length}개와 답이 함께 갑니다.</p>}
            </div>
          </div>
        )}
      </section>

      {drawerTurn?.status === "done" && (
        <EvidenceDrawer
          target={{ turnId: drawerTurn.id, question: drawerTurn.request.question, response: drawerTurn.response, selected: drawer!.selected, nonce: drawer!.nonce }}
          onClose={closeDrawer}
        />
      )}
    </div>
  );
}
