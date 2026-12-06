"use client";

import { AlertTriangle, MessageCircleQuestion, RotateCw } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useState, type ReactNode } from "react";

import type { AskRequest, AskResponse, Evidence } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/components/ui/cn";
import { branchName, formatDate, formatSeconds } from "@/domain/labels";
import { SourceLink, chunkHref, graphHref } from "@/features/knowledge/shared";

import { ClaimList, PendingList } from "./claims";

export type Turn = {
  id: number;
  request: AskRequest;
  startedAt: number;
} & ({ status: "pending" } | { status: "error"; message: string } | { status: "done"; response: AskResponse });

const KIND_NAME: Record<Evidence["kind"], string> = { report: "보고서", internal: "사내 문서", graph: "그래프" };
const KIND_TONE = { report: "outline", internal: "warning", graph: "accent" } as const;

/** 답 글의 [3] 같은 표시를 근거로 가는 버튼으로 바꾼다. */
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
              <button
                key={n}
                type="button"
                onClick={() => onCite(n)}
                className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded bg-action-soft px-1 align-text-top text-[0.6875rem] font-semibold text-action ring-1 ring-inset ring-action/20 hover:bg-action hover:text-white"
                aria-label={`근거 ${n} 보기`}
              >
                {n}
              </button>
            ))}
          </span>
        );
      })}
    </>
  );
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span className="tabular">{Math.max(0, Math.round((now - since) / 1000))}초</span>;
}

function EvidenceList({ response, selected, onSelect, turnId }: { response: AskResponse; selected: number | null; onSelect: (n: number) => void; turnId: number }) {
  const [onlyCited, setOnlyCited] = useState(response.citations.length > 0);
  const cited = new Set(response.citations);
  const items = onlyCited ? response.evidence.filter((item) => cited.has(item.index)) : response.evidence;
  return (
    <div className="rounded-2xl bg-surface px-4 py-4 shadow-[var(--shadow-card)] ring-1 ring-line">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold">근거 <span className="tabular text-ink-subtle">{cited.size} 인용 / {response.evidence.length}</span></h3>
        <label className="flex items-center gap-1.5 text-xs text-ink-muted">
          <input type="checkbox" checked={onlyCited} onChange={(event) => setOnlyCited(event.target.checked)} />
          인용한 근거만
        </label>
      </div>
      <p className="mt-0.5 text-xs text-ink-subtle">답변 문장의 번호를 누르면 해당 근거로 이동합니다. 답을 만들 때 모델에게 준 근거 전체입니다.</p>
      <ol className="mt-3 space-y-2">
        {items.length === 0 && <li className="text-sm text-ink-muted">{onlyCited ? "인용한 근거가 없습니다." : "근거가 없습니다."}</li>}
        {items.map((item) => {
          const active = selected === item.index;
          return (
            <li
              key={item.index}
              id={`ev-${turnId}-${item.index}`}
              tabIndex={-1}
              className={cn("scroll-mt-24 rounded-xl px-3.5 py-2.5 outline-none ring-1", active ? "bg-action-soft ring-action/40" : "bg-paper/50 ring-line")}
            >
              <button type="button" onClick={() => onSelect(item.index)} className="w-full text-left">
                <p className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className={cn("inline-flex h-5 min-w-5 items-center justify-center rounded px-1 font-semibold", cited.has(item.index) ? "bg-action text-white" : "bg-sunken text-ink-muted")}>{item.index}</span>
                  <Badge tone={KIND_TONE[item.kind]}>{KIND_NAME[item.kind]}</Badge>
                  <span className="min-w-0 flex-1 truncate font-medium text-ink">{item.title}</span>
                </p>
                <p className="mt-1 text-[0.6875rem] text-ink-subtle">
                  {item.kind === "internal" ? "작성" : item.kind === "report" ? "공개" : ""} {item.date ? formatDate(item.date) : ""}
                  {item.pages && ` · ${item.pages}`}
                  {item.section && ` · ${item.section}`}
                  {item.kind !== "graph" && ` · ${item.source_id}`}
                </p>
                <p className={cn("mt-1.5 whitespace-pre-wrap text-[0.8125rem] leading-6", !active && "line-clamp-3")}>{item.text}</p>
              </button>
              {item.kind === "report" && (
                <div className="mt-1 flex justify-end"><SourceLink href={chunkHref(item.source_id, item.chunk_id)}>보고서에서 보기</SourceLink></div>
              )}
            </li>
          );
        })}
      </ol>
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

function Answer({ turn, response }: { turn: Turn; response: AskResponse }) {
  const [selected, setSelected] = useState<number | null>(null);
  const cite = (n: number) => {
    setSelected(n);
    requestAnimationFrame(() => {
      const target = document.getElementById(`ev-${turn.id}-${n}`);
      target?.scrollIntoView({ block: "nearest", behavior: "smooth" });
      target?.focus({ preventScroll: true });
    });
  };

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_26rem]">
      <div className="min-w-0 space-y-5">
        {response.action === "clarify" ? (
          <div className="rounded-xl bg-new-soft/60 px-4 py-3.5 ring-1 ring-inset ring-new/20">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-new"><MessageCircleQuestion className="size-4" aria-hidden />되묻기</p>
            <p className="mt-1 text-[1.0625rem] font-medium leading-8">{response.clarify_question || response.text}</p>
            <p className="mt-1 text-xs text-ink-muted">아래 입력창에 답하면 이 대화를 이어서 다시 찾습니다.</p>
          </div>
        ) : response.action === "invalid" ? (
          <div className="rounded-xl bg-danger-soft px-4 py-3.5 ring-1 ring-inset ring-danger/20">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-danger"><AlertTriangle className="size-4" aria-hidden />답 형식이 깨졌습니다</p>
            <p className="mt-1 whitespace-pre-wrap text-sm leading-7">{response.text}</p>
          </div>
        ) : (
          <>
            <div className="summary-panel">
              <h2>답변</h2>
              {(response.claims ?? []).length > 0 ? (
                <ClaimList claims={response.claims ?? []} onCite={cite} />
              ) : (response.pending ?? []).length > 0 ? (
                <p className="text-[1.0625rem] font-medium leading-8">받은 근거로는 이 질문에 답할 수 없습니다.</p>
              ) : (
                <p className="whitespace-pre-wrap text-[1.0625rem] font-medium leading-8 tracking-[-0.01em]">
                  <WithCitations text={response.answer || response.text} onCite={cite} />
                </p>
              )}
            </div>
            <IncidentLinks response={response} />
            {(response.pending ?? []).length > 0 && <PendingList items={response.pending ?? []} />}
            {response.basis && <Field label="근거"><WithCitations text={response.basis} onCite={cite} /></Field>}
            {response.note && <Field label="참고"><WithCitations text={response.note} onCite={cite} /></Field>}
            {response.citations.length > 0 && (
              <p className="flex flex-wrap items-center gap-1 text-xs text-ink-subtle">
                인용한 근거
                {response.citations.map((n) => (
                  <button key={n} type="button" onClick={() => cite(n)} className="inline-flex h-5 min-w-5 items-center justify-center rounded bg-action-soft px-1 font-semibold text-action ring-1 ring-inset ring-action/20 hover:bg-action hover:text-white">{n}</button>
                ))}
              </p>
            )}
          </>
        )}

        <details className="rounded-xl bg-paper/70 ring-1 ring-line">
          <summary className="flex cursor-pointer flex-wrap items-center gap-1.5 px-3.5 py-2.5 text-[0.8125rem] font-semibold">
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
      </div>
      <aside aria-label="근거" className="xl:sticky xl:top-6 xl:max-h-[calc(100dvh-3rem)] xl:overflow-y-auto">
        <EvidenceList response={response} selected={selected} onSelect={setSelected} turnId={turn.id} />
      </aside>
    </div>
  );
}

export function TurnView({ turn, first = false, onRetry }: { turn: Turn; first?: boolean; onRetry: () => void }) {
  const req = turn.request;
  return (
    <article aria-label={req.question} className="space-y-4">
      <header>
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-subtle">
          <span className="tabular">기준일 {formatDate(req.as_of)}</span>
          {req.method === "vector" && <Badge tone="outline">문서 검색만</Badge>}
          {req.verify && <Badge tone="outline">검증기</Badge>}
          {(req.history?.length ?? 0) > 0 && <span>앞 대화 {req.history!.length}개를 함께 보냄</span>}
          {req.context && <span className="truncate" title={req.context}>상황: {req.context}</span>}
        </p>
        {first ? (
          <h1 id="result-question" className="mt-2 text-balance font-bold">{req.question}</h1>
        ) : (
          <h2 className="mt-1 text-balance text-xl font-bold tracking-[-0.03em]">{req.question}</h2>
        )}
      </header>
      {turn.status === "pending" && (
        <div role="status" className="space-y-3">
          <p className="text-sm text-ink-muted">
            라우터가 가지를 고르고 근거를 모아 답을 만드는 중입니다 · <Elapsed since={turn.startedAt} />
            <span className="block text-xs text-ink-subtle">보통 10~30초, 서버를 띄운 뒤 첫 질문은 색인 준비로 1분쯤 걸립니다.</span>
          </p>
          <div className="skeleton h-6 w-2/3" aria-hidden />
          <div className="skeleton h-5 w-full" aria-hidden />
          <div className="skeleton h-5 w-5/6" aria-hidden />
        </div>
      )}
      {turn.status === "error" && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-danger-soft px-4 py-3 text-sm text-danger ring-1 ring-inset ring-danger/20">
          <span>답을 받지 못했습니다: {turn.message}</span>
          <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 font-semibold hover:underline"><RotateCw className="size-4" aria-hidden />다시 시도</button>
        </div>
      )}
      {turn.status === "done" && <Answer turn={turn} response={turn.response} />}
    </article>
  );
}
