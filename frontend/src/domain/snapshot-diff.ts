import type { RetrievalAnswer } from "./types.ts";

export type ClaimChange =
  | { kind: "new" }
  | { kind: "updated"; previousText: string }
  | { kind: "same" };

export type AnswerDiff = {
  /** 현재 답변의 주장 id → 변화 */
  claims: Map<string, ClaimChange>;
  /** 이전 시점에는 있었지만 현재 답변에서 빠진 주장 */
  removed: { id: string; text: string }[];
  /** 이전 시점에 보류했다가 현재 시점에 더 이상 보류하지 않는 항목 */
  resolved: { id: string; text: string }[];
  /** 현재 시점에 새로 보류한 항목 */
  newlyUnresolved: Set<string>;
  counts: { new: number; updated: number; removed: number; resolved: number };
};

/**
 * 같은 질문의 두 시점 답변을 주장 id 기준으로 비교한다.
 * id가 같고 문장이 다르면 갱신, 이전에 없던 id면 새로 확인으로 본다.
 */
export function diffAnswers(previous: RetrievalAnswer, current: RetrievalAnswer): AnswerDiff {
  const previousClaims = new Map(previous.claims.map((claim) => [claim.id, claim]));
  const currentClaimIds = new Set(current.claims.map((claim) => claim.id));
  const claims = new Map<string, ClaimChange>();

  for (const claim of current.claims) {
    const before = previousClaims.get(claim.id);
    if (!before) claims.set(claim.id, { kind: "new" });
    else if (before.text !== claim.text) claims.set(claim.id, { kind: "updated", previousText: before.text });
    else claims.set(claim.id, { kind: "same" });
  }

  const removed = previous.claims
    .filter((claim) => !currentClaimIds.has(claim.id))
    .map(({ id, text }) => ({ id, text }));

  const currentUnresolvedIds = new Set(current.unresolved.map((item) => item.id));
  const previousUnresolvedIds = new Set(previous.unresolved.map((item) => item.id));
  const resolved = previous.unresolved
    .filter((item) => !currentUnresolvedIds.has(item.id))
    .map(({ id, text }) => ({ id, text }));
  const newlyUnresolved = new Set(
    current.unresolved.filter((item) => !previousUnresolvedIds.has(item.id)).map((item) => item.id),
  );

  let newCount = 0;
  let updatedCount = 0;
  for (const change of claims.values()) {
    if (change.kind === "new") newCount += 1;
    if (change.kind === "updated") updatedCount += 1;
  }

  return {
    claims,
    removed,
    resolved,
    newlyUnresolved,
    counts: { new: newCount, updated: updatedCount, removed: removed.length, resolved: resolved.length },
  };
}

export function hasChanges(diff: AnswerDiff) {
  const { counts } = diff;
  return counts.new + counts.updated + counts.removed + counts.resolved + diff.newlyUnresolved.size > 0;
}
