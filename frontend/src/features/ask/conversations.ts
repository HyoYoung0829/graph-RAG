/**
 * 이 탭의 지난 대화. sessionStorage에 두어 탭을 닫으면 사라진다.
 * 답(근거 본문 포함)을 통째로 남겨, 목록에서 고르면 다시 묻지 않고 그대로 보여준다.
 */
import type { Turn } from "./turn-view";

export type Conversation = { id: string; title: string; updatedAt: number; turns: Turn[] };

export const CONVERSATIONS_KEY = "rail-search.conversations";
/** 예전 "최근 질문" 저장 키. 새 구조로 바꾸며 지운다. */
export const LEGACY_QUESTIONS_KEY = "rail-search.questions";
export const MAX_CONVERSATIONS = 12;
export const INTERRUPTED = "페이지를 다시 불러와 답을 받지 못했습니다";

/** 저장된 글을 대화 목록으로. 모양이 다른 항목은 버리고, 기다리던 질문은 끊긴 것으로 바꿔 다시 시도할 수 있게 한다. */
export function parseConversations(raw: string | null): Conversation[] {
  if (!raw) return [];
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(value)) return [];
  return value
    .filter(
      (item): item is Conversation =>
        typeof item?.id === "string" && typeof item.title === "string" && typeof item.updatedAt === "number" && Array.isArray(item.turns) && item.turns.length > 0,
    )
    .map((conversation) => ({
      ...conversation,
      turns: conversation.turns
        .filter((turn) => typeof turn?.id === "number" && typeof turn.request?.question === "string")
        .map((turn): Turn => (turn.status === "pending" ? { id: turn.id, request: turn.request, startedAt: turn.startedAt, status: "error", message: INTERRUPTED } : turn)),
    }))
    .filter((conversation) => conversation.turns.length > 0)
    .slice(0, MAX_CONVERSATIONS);
}

/** 대화를 맨 앞으로 올려 넣거나 바꾼다. 개수가 넘치면 오래된 것부터 버린다. */
export function upsertConversation(list: Conversation[], conversation: Conversation): Conversation[] {
  return [conversation, ...list.filter((item) => item.id !== conversation.id)].slice(0, MAX_CONVERSATIONS);
}

/** 모든 대화에서 id가 같은 질문 하나를 바꾼다. 다른 대화를 보는 사이에 답이 와도 제자리에 들어간다. */
export function updateTurn(list: Conversation[], id: number, change: (turn: Turn) => Turn): Conversation[] {
  return list.map((conversation) =>
    conversation.turns.some((turn) => turn.id === id) ? { ...conversation, turns: conversation.turns.map((turn) => (turn.id === id ? change(turn) : turn)) } : conversation,
  );
}

export function nextTurnId(list: Conversation[]): number {
  return list.reduce((max, conversation) => Math.max(max, ...conversation.turns.map((turn) => turn.id)), 0) + 1;
}

/** 저장. 용량이 넘치면 오래된 대화부터 빼며 다시 시도한다. */
export function storeConversations(storage: Pick<Storage, "setItem" | "removeItem">, list: Conversation[]) {
  for (let size = list.length; size >= 0; size--) {
    try {
      storage.setItem(CONVERSATIONS_KEY, JSON.stringify(list.slice(0, size)));
      return;
    } catch {
      /* 사생활 보호 모드이거나 용량 초과. */
    }
  }
}
