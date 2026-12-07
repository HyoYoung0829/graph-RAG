"use client";

import { AlertTriangle, Check, CornerDownLeft, FileSearch, Loader2, MessageCircleQuestion, RotateCw } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useState, type ReactNode } from "react";

import type { AskRequest, AskResponse } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { branchName, formatSeconds, asOfLabel, isPastAsOf } from "@/domain/labels";
import { graphHref } from "@/features/knowledge/shared";

import { BotMark } from "./bot-mark";
import { ClaimList, PendingList } from "./claims";

export type Turn = {
  id: number;
  request: AskRequest;
  startedAt: number;
} & ({ status: "pending" } | { status: "error"; message: string } | { status: "done"; response: AskResponse });

const CITE_CLASS =
  "mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded bg-action-soft px-1 align-text-top text-[0.6875rem] font-semibold text-action ring-1 ring-inset ring-action/20 hover:bg-action hover:text-white";

/** 답 글의 [3] 같은 표시를 근거 서랍을 여는 버튼으로 바꾼다. */
function WithCitations({ text, onCite }: { text: string; onCite: (index: number) => void }) {
  const parts = text.split(/(\[\d+(?:\s*,\s*\d+)*\])/g);
  return (
    <>
      {parts.map((part, i) => {
        const match = part.match(/^\[(.+)\]$/);
        if (!match) return <Fragment key={i}>{part}</Fragment>;
        return (
          <span key={i} className="whitespace-nowrap">
            {match[1].split(",").map((n) => Number(n.trim())).map((n) => (
              <button key={n} type="button" onClick={() => onCite(n)} className={CITE_CLASS} aria-label={`근거 ${n} 보기`}>
                {n}
              </button>
            ))}
          </span>
        );
      })}
    </>
  );
}

/**
 * 기다리는 동안의 단계 표시. 백엔드는 스트리밍이 없어 실제 단계를 알 수 없으므로,
 * 보통 걸리는 시간에 맞춰 단계 이름만 넘긴다(진행률 숫자는 쓰지 않는다). 경과 시간은 실제 값이다.
 */
const STAGES = [
  { label: "질문 해석", until: 4 },
  { label: "근거 검색", until: 14 },
  { label: "답 쓰기", until: Infinity },
];

function useElapsed(since: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return Math.max(0, Math.floor((now - since) / 1000));
}

function Waiting({ since }: { since: number }) {
  const seconds = useElapsed(since);
  const current = STAGES.findIndex((stage) => seconds < stage.until);
  return (
    <div role="status" aria-live="polite" className="space-y-2.5">
      <ol className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem]">
        {STAGES.map((stage, i) => (
          <li key={stage.label} className="flex items-center gap-2">
            {i > 0 && <span className="h-px w-4 bg-line-strong" aria-hidden />}
            <span className={cn("inline-flex items-center gap-1.5", i < current ? "text-ink-muted" : i === current ? "font-semibold text-ink" : "text-ink-subtle")}>
              {i < current ? <Check className="size-3.5 text-supported" aria-hidden /> : i === current ? <Loader2 className="size-3.5 animate-spin text-action motion-reduce:animate-none" aria-hidden /> : <span className="size-1.5 rounded-full bg-line-strong" aria-hidden />}
              {stage.label}
              {i === current && <span className="sr-only">중</span>}
            </span>
          </li>
        ))}
        <li className="tabular text-xs text-ink-subtle">· {seconds}초</li>
      </ol>
      <p className="text-xs text-ink-subtle">보통 10~30초, 서버를 띄운 뒤 첫 질문은 색인 준비로 1분쯤 걸립니다. 단계 이름은 시간에 맞춘 안내입니다.</p>
      <div className="space-y-2" aria-hidden>
        <div className="skeleton h-4 w-2/3" />
        <div className="skeleton h-4 w-full" />
      </div>
    </div>
  );
}

/** 답 문장이 인용한 보고서의 사고로 가는 그래프 링크. 이름은 그 사고를 인용한 보고서 제목을 쓴다. */
function IncidentLinks({ response }: { response: AskResponse }) {
  const titles = new Map<string, string>();
  for (const claim of response.claims ?? []) {
    const reports = claim.citations.map((n) => response.evidence.find((item) => item.index === n)).filter((item) => item?.kind === "report");
    for (const id of claim.incident_ids) {
      if (!titles.has(id)) titles.set(id, claim.incident_ids.length === 1 && reports[0] ? reports[0].title : `사고 ${id}`);
    }
  }
  if (titles.size === 0) return null;
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2">
      {[...titles].map(([id, title]) => (
        <Link key={id} href={graphHref("Incident", id)} className="graph-jump">{title} · 연결 보기 ↗</Link>
      ))}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="text-xs font-semibold text-ink-subtle">{label}</h3>
      <div className="mt-1 whitespace-pre-wrap text-sm leading-7">{children}</div>
    </div>
  );
}

function SearchPath({ response }: { response: AskResponse }) {
  return (
    <details className="rounded-xl bg-paper/70 ring-1 ring-line">
      <summary className="flex cursor-pointer flex-wrap items-center gap-1.5 px-3 py-2 text-xs font-semibold text-ink-muted">
        검색 경로
        {response.branches.map((branch) => <Badge key={branch} tone="neutral">{branchName(branch)}</Badge>)}
        <span className="ml-auto font-normal text-ink-subtle">{formatSeconds(response.seconds)}{response.revised ? " · 검증기가 고침" : ""}</span>
      </summary>
      <div className="space-y-3 border-t border-line px-3.5 py-3 text-[0.8125rem] leading-6">
        <p><span className="font-semibold">라우터가 고른 이유</span> · {response.route_reason || "-"}</p>
        {Object.entries(response.branch_notes).map(([branch, notes]) => (
          <div key={branch}>
            <p className="font-semibold">{branchName(branch)} <span className="font-mono text-xs font-normal text-ink-subtle">{branch}</span></p>
            {notes.length === 0 ? <p className="text-xs text-ink-subtle">메모 없음</p> : (
              <ul className="list-disc pl-5 text-xs text-ink-muted">{notes.map((note, i) => <li key={i} className="whitespace-pre-wrap">{note}</li>)}</ul>
            )}
          </div>
        ))}
        {(response.verify_problems ?? []).length > 0 && (
          <div>
            <p className="font-semibold">검증기가 찾은 문제</p>
            <ul className="list-disc pl-5 text-xs text-ink-muted">{(response.verify_problems ?? []).map((problem, i) => <li key={i}>{JSON.stringify(problem)}</li>)}</ul>
          </div>
        )}
        <p className="text-xs text-ink-subtle">{Object.entries(response.versions).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
      </div>
    </details>
  );
}

function Answer({ response, onCite, onReply }: { response: AskResponse; onCite: (n: number | null) => void; onReply: (question: string) => void }) {
  if (response.action === "clarify") {
    const question = response.clarify_question || response.text;
    return (
      <div className="space-y-2">
        <div className="rounded-2xl rounded-tl-md bg-new-soft px-4 py-3 ring-1 ring-inset ring-new/20">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-new"><MessageCircleQuestion className="size-4" aria-hidden />되묻기</p>
          <p className="mt-1 text-[1rem] font-medium leading-7">{question}</p>
        </div>
        <button type="button" onClick={() => onReply(question)} className="inline-flex h-8 items-center gap-1.5 rounded-full bg-surface px-3 text-xs font-semibold text-action ring-1 ring-action/30 hover:bg-action-soft">
          <CornerDownLeft className="size-3.5" aria-hidden />여기에 답하기
        </button>
        <SearchPath response={response} />
      </div>
    );
  }
  if (response.action === "invalid") {
    return (
      <div className="rounded-2xl rounded-tl-md bg-danger-soft px-4 py-3 ring-1 ring-inset ring-danger/20">
        <p className="flex items-center gap-1.5 text-xs font-semibold text-danger"><AlertTriangle className="size-4" aria-hidden />답 형식이 깨졌습니다</p>
        <p className="mt-1 whitespace-pre-wrap text-sm leading-7">{response.text}</p>
      </div>
    );
  }
  const claims = response.claims ?? [];
  const pending = response.pending ?? [];
  return (
    <div className="space-y-3">
      <div className="rounded-2xl rounded-tl-md bg-surface px-2 py-2 shadow-[var(--shadow-card)] ring-1 ring-line sm:px-3">
        {claims.length > 0 ? (
          <ClaimList claims={claims} onCite={onCite} />
        ) : (
          <p className="whitespace-pre-wrap px-2 py-1.5 text-[1rem] leading-7">
            {pending.length > 0 ? "받은 근거로는 이 질문에 답할 수 없습니다." : <WithCitations text={response.answer || response.text} onCite={onCite} />}
          </p>
        )}
        {(response.basis || response.note) && (
          <div className="space-y-3 border-t border-line px-2 pb-1 pt-3 sm:px-3">
            {response.basis && <Field label="근거"><WithCitations text={response.basis} onCite={onCite} /></Field>}
            {response.note && <Field label="참고"><WithCitations text={response.note} onCite={onCite} /></Field>}
          </div>
        )}
      </div>
      {pending.length > 0 && <PendingList items={pending} />}
      <IncidentLinks response={response} />
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => onCite(null)}
          className="inline-flex h-8 items-center gap-1.5 rounded-full bg-surface px-3 text-xs font-semibold text-action ring-1 ring-action/30 hover:bg-action-soft"
        >
          <FileSearch className="size-3.5" aria-hidden />근거 {response.citations.length > 0 ? `${response.citations.length}개 인용` : "보기"} · 받은 근거 {response.evidence.length}
        </button>
      </div>
      <SearchPath response={response} />
    </div>
  );
}

/** 사용자 질문 말풍선(오른쪽). 기준일·상황·방식을 작게 붙인다. */
function UserBubble({ request }: { request: AskRequest }) {
  return (
    <div className="flex flex-col items-end gap-1 pl-8 sm:pl-16">
      <p className="max-w-full whitespace-pre-wrap rounded-2xl rounded-tr-md bg-primary px-4 py-2.5 text-[0.9375rem] leading-6 text-white">{request.question}</p>
      <p className="flex max-w-full flex-wrap justify-end gap-x-2 gap-y-0.5 text-[0.6875rem] text-ink-subtle">
        <span className={cn("tabular", isPastAsOf(request.as_of) && "font-semibold text-unresolved")}>{asOfLabel(request.as_of)}</span>
        {request.context && <span className="max-w-[16rem] truncate" title={request.context}>상황: {request.context}</span>}
        {request.method === "vector" && <span>문서 검색만</span>}
        {request.verify && <span>검증기</span>}
        {(request.history?.length ?? 0) > 0 && <span>앞 대화 {request.history!.length}개 이어받음</span>}
      </p>
    </div>
  );
}

export function TurnView({
  turn,
  onRetry,
  onCite,
  onReply,
}: {
  turn: Turn;
  onRetry: () => void;
  onCite: (n: number | null) => void;
  onReply: (question: string) => void;
}) {
  return (
    <article aria-label={turn.request.question} className="space-y-4">
      <UserBubble request={turn.request} />
      <div className="flex gap-2.5 pr-0 sm:pr-6">
        <BotMark />
        <div className="min-w-0 flex-1 pt-0.5">
          {turn.status === "pending" && <Waiting since={turn.startedAt} />}
          {turn.status === "error" && (
            <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-2xl rounded-tl-md bg-danger-soft px-4 py-3 text-sm text-danger ring-1 ring-inset ring-danger/20">
              <span>답을 받지 못했습니다: {turn.message}</span>
              <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 font-semibold hover:underline"><RotateCw className="size-4" aria-hidden />다시 시도</button>
            </div>
          )}
          {turn.status === "done" && <Answer response={turn.response} onCite={onCite} onReply={onReply} />}
        </div>
      </div>
    </article>
  );
}
