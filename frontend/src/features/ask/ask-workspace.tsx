"use client";

import { ArrowRight, RotateCcw } from "lucide-react";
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

function Examples({ questions, onPick }: { questions: EvaluationQuestion[]; onPick: (question: EvaluationQuestion) => void }) {
  // 앞 질문에 이어지는 질문(follows)은 혼자서는 뜻이 모자라 뺀다.
  const items = questions.filter((question) => !question.follows);
  return (
    <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-card)] ring-1 ring-line">
      {items.map((question) => (
        <li key={question.question_id}>
          <button type="button" onClick={() => onPick(question)} className="group flex w-full items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-paper">
            <span className="w-14 shrink-0 pt-0.5 font-mono text-xs text-ink-subtle">{question.question_id}</span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-medium">{question.question}</span>
              <span className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-ink-subtle">
                <span className="tabular">기준일 {formatDate(question.as_of)}</span>
                {question.context && <span className="truncate" title={question.context}>상황: {question.context}</span>}
              </span>
            </span>
            <ArrowRight className="mt-1 size-4 shrink-0 text-ink-subtle transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none" aria-hidden />
          </button>
        </li>
      ))}
    </ul>
  );
}

export function AskWorkspace() {
  const [draft, setDraft] = useState<AskDraft>(emptyDraft);
  const [turns, setTurns] = useState<Turn[]>([]);
  const nextId = useRef(1);
  const stats = useResource("stats", (signal) => unwrap(api.GET("/api/stats", { signal })));
  const questions = useResource("eval-questions", (signal) => unwrap(api.GET("/api/evaluation/questions", { signal })));
  const pending = turns.some((turn) => turn.status === "pending");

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
    setTurns([...base, { id, request, startedAt: Date.now(), status: "pending" }]);
    setDraft({ ...input, question: "" });
    run(id, request);
    requestAnimationFrame(() => document.getElementById(`turn-${id}`)?.scrollIntoView({ block: "start", behavior: "smooth" }));
  };

  const retry = (turn: Turn) => {
    setTurns((list) => list.map((item) => (item.id === turn.id ? { id: turn.id, request: turn.request, startedAt: Date.now(), status: "pending" } : item)));
    run(turn.id, turn.request);
  };

  const pick = (question: EvaluationQuestion) => {
    send({ question: question.question, as_of: question.as_of, context: question.context, method: draft.method, verify: draft.verify }, []);
  };

  if (turns.length === 0) {
    const s = stats.resource.status === "ready" ? stats.resource.data : null;
    return (
      <div className="mx-auto max-w-2xl pt-2 lg:pt-10">
        <h1 className="text-[1.75rem] font-bold leading-tight tracking-[-0.035em] sm:text-[2rem]">조사보고서와 사내 문서에 질문하세요</h1>
        <p className="mt-2 text-[0.9375rem] leading-7 text-ink-muted">
          기준일까지 공개된 철도사고 조사보고서{s && <> <strong className="font-semibold text-ink">{s.reports.toLocaleString("ko-KR")}건</strong></>}, 그리고 그날까지 작성된 사내 문서(합성 자료)만으로 답합니다.
          라우터가 문서 검색과 그래프 가지(원인, 권고, 비슷한 사고, 집계, 이행 상태 등) 가운데 필요한 것을 고르고, 답에는 인용한 근거 번호가 붙습니다. 질문이 모호하면 되묻습니다.
        </p>
        <div className="mt-6">
          <AskForm draft={draft} onChange={setDraft} onSubmit={() => send(draft, [])} pending={pending} inConversation={false} />
        </div>

        <section aria-labelledby="examples-heading" className="mt-10">
          <h2 id="examples-heading" className="text-sm font-semibold">평가 질문으로 해 보기</h2>
          <p className="mt-1 text-xs leading-5 text-ink-subtle">최종 평가에 쓴 질문입니다. 누르면 그 질문의 기준일과 사용자 상황으로 바로 묻습니다.</p>
          <div className="mt-3">
            {questions.resource.status === "ready" && <Examples questions={questions.resource.data} onPick={pick} />}
            {questions.resource.status === "loading" && <div className="skeleton h-40 w-full" aria-hidden />}
            {questions.resource.status === "error" && <p className="text-sm text-danger">평가 질문을 불러오지 못했습니다: {questions.resource.message}</p>}
          </div>
        </section>

        {s && (
          <p className="mt-8 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-subtle">
            <span>사고 <Link href="/incidents" className="font-semibold text-ink hover:underline">{s.incidents.toLocaleString("ko-KR")}건</Link></span>
            <span>안전권고 <Link href="/recommendations" className="font-semibold text-ink hover:underline">{s.recommendations.toLocaleString("ko-KR")}건</Link></span>
            <span>보고서 <Link href="/reports" className="font-semibold text-ink hover:underline">{s.reports.toLocaleString("ko-KR")}건</Link></span>
            <span>사내 문서 {s.internal_docs.toLocaleString("ko-KR")}건</span>
            <span className="tabular">마지막 공개 보고서 {formatDate(s.latest_published)}</span>
          </p>
        )}
      </div>
    );
  }

  // 대화 중에 기준일을 바꾸면 앞 답이 다른 시점의 정보라 새 대화로 시작한다.
  const conversationAsOf = turns.at(-1)?.request.as_of;
  const asOfChanged = Boolean(conversationAsOf && draft.as_of !== conversationAsOf);

  return (
    <div className="space-y-10">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-ink-muted">대화 {turns.length}개 · 다음 질문에는 앞 질문과 답이 함께 갑니다</p>
        <button
          type="button"
          onClick={() => {
            setTurns([]);
            setDraft(emptyDraft());
          }}
          disabled={pending}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-sm font-medium text-ink-muted ring-1 ring-line hover:bg-sunken hover:text-ink disabled:opacity-40"
        >
          <RotateCcw className="size-4" aria-hidden />새 대화
        </button>
      </div>
      {turns.map((turn) => (
        <div key={turn.id} id={`turn-${turn.id}`} className="scroll-mt-6 border-b border-line pb-10 last:border-b-0">
          <TurnView turn={turn} onRetry={() => retry(turn)} />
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
