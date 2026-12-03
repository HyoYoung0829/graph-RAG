"use client";

import { useResource } from "@/components/use-resource";
import { dataSource } from "@/data-access";
import type { AskOutcome, CorpusSnapshot } from "@/domain/types";

export type AskData = {
  /** 이 결과를 요청한 질문과 시점 */
  text: string;
  snapshot: CorpusSnapshot;
  outcome: AskOutcome;
  /** 바로 이전 시점의 같은 질문 결과. 시점 간 변화를 보여줄 때 쓴다. */
  previous: { snapshot: CorpusSnapshot; outcome: AskOutcome } | null;
};

/** 현재 시점과 직전 시점의 답변을 함께 불러온다. */
export function useAsk(text: string | null, snapshot: CorpusSnapshot | null, snapshots: CorpusSnapshot[]) {
  const index = snapshot ? snapshots.findIndex((item) => item.id === snapshot.id) : -1;
  const previousSnapshot = index > 0 ? snapshots[index - 1] : null;
  const key = text && snapshot ? `${snapshot.id}|${text}` : null;

  return useResource<AskData>(key, async (options) => {
    if (!text || !snapshot) throw new Error("질문과 시점이 필요합니다.");
    const [outcome, previousOutcome] = await Promise.all([
      dataSource.ask({ text, snapshotId: snapshot.id }, options),
      previousSnapshot ? dataSource.ask({ text, snapshotId: previousSnapshot.id }, options) : Promise.resolve(null),
    ]);
    return {
      text,
      snapshot,
      outcome,
      previous: previousSnapshot && previousOutcome ? { snapshot: previousSnapshot, outcome: previousOutcome } : null,
    };
  });
}
