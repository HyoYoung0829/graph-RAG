"use client";

import { useCallback, useEffect, useState } from "react";

export type Resource<T> =
  /** stale: 새 요청을 기다리는 동안 계속 보여줄 수 있는 직전 성공 결과 */
  | { status: "loading"; stale?: T }
  | { status: "error"; message: string; status_code?: number }
  | { status: "ready"; data: T };

function isAbort(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

/**
 * API 요청을 상태로 바꾼다. key가 바뀌면 이전 요청을 취소하고 다시 부른다. key가 null이면 부르지 않는다.
 * load는 key가 바뀔 때만 다시 만들면 된다.
 */
export function useResource<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ key: string | null; resource: Resource<T> }>({ key: null, resource: { status: "loading" } });
  const requestKey = key === null ? null : `${key}|${attempt}`;

  useEffect(() => {
    if (requestKey === null) return;
    const controller = new AbortController();
    load(controller.signal)
      .then((data) => setState({ key: requestKey, resource: { status: "ready", data } }))
      .catch((error: unknown) => {
        if (isAbort(error)) return;
        const code = typeof (error as { status?: unknown })?.status === "number" ? (error as { status: number }).status : undefined;
        setState({
          key: requestKey,
          resource: { status: "error", message: error instanceof Error ? error.message : "알 수 없는 오류가 발생했습니다.", status_code: code },
        });
      });
    return () => controller.abort();
    // load는 key와 함께 바뀐다고 가정한다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey]);

  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  // 응답이 현재 요청의 것이 아니면 로딩으로 본다.
  const resource: Resource<T> =
    state.key === requestKey
      ? state.resource
      : { status: "loading", stale: state.resource.status === "ready" ? state.resource.data : undefined };
  return { resource, retry };
}
