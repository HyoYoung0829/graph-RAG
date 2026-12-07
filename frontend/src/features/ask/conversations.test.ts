import assert from "node:assert/strict";
import test from "node:test";

import { INTERRUPTED, MAX_CONVERSATIONS, nextTurnId, parseConversations, storeConversations, updateTurn, upsertConversation, type Conversation } from "./conversations.ts";

const request = { question: "이번 분기 사고는?", as_of: "2024-06-30", context: "", method: "graph_auto" as const, verify: false };

function conversation(id: string, turnIds: number[]): Conversation {
  return { id, title: id, updatedAt: 1, turns: turnIds.map((turnId) => ({ id: turnId, request, startedAt: 0, status: "error", message: "x" })) };
}

test("parseConversations는 깨진 값을 버리고 기다리던 질문을 끊긴 것으로 바꾼다", () => {
  assert.deepEqual(parseConversations(null), []);
  assert.deepEqual(parseConversations("{"), []);
  assert.deepEqual(parseConversations('{"a":1}'), []);
  const raw = JSON.stringify([
    { id: "a", title: "t", updatedAt: 1, turns: [{ id: 1, request, startedAt: 0, status: "pending" }] },
    { id: "b", title: "t", updatedAt: 1, turns: [] },
    { id: 3 },
  ]);
  const list = parseConversations(raw);
  assert.equal(list.length, 1);
  assert.deepEqual(list[0].turns[0], { id: 1, request, startedAt: 0, status: "error", message: INTERRUPTED });
});

test("upsertConversation은 맨 앞에 두고 개수를 제한한다", () => {
  let list: Conversation[] = [];
  for (let i = 0; i < MAX_CONVERSATIONS + 3; i++) list = upsertConversation(list, conversation(`c${i}`, [i + 1]));
  assert.equal(list.length, MAX_CONVERSATIONS);
  assert.equal(list[0].id, `c${MAX_CONVERSATIONS + 2}`);
  list = upsertConversation(list, conversation("c5", [99]));
  assert.equal(list[0].id, "c5");
  assert.equal(list.filter((item) => item.id === "c5").length, 1);
});

test("updateTurn은 어느 대화에 있든 같은 id의 질문만 바꾼다", () => {
  const list = [conversation("a", [1, 2]), conversation("b", [3])];
  const next = updateTurn(list, 3, (turn) => ({ ...turn, startedAt: 7 }));
  assert.equal(next[1].turns[0].startedAt, 7);
  assert.equal(next[0], list[0]);
  assert.equal(nextTurnId(list), 4);
  assert.equal(nextTurnId([]), 1);
});

test("storeConversations는 용량이 넘치면 오래된 대화부터 뺀다", () => {
  const saved: string[] = [];
  const storage = {
    setItem: (_key: string, value: string) => {
      if (JSON.parse(value).length > 1) throw new Error("quota");
      saved.push(value);
    },
    removeItem: () => {},
  };
  storeConversations(storage, [conversation("a", [1]), conversation("b", [2]), conversation("c", [3])]);
  assert.equal(JSON.parse(saved[0])[0].id, "a");
});
