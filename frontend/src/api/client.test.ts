import assert from "node:assert/strict";
import test from "node:test";

import { ApiError, unwrap } from "./client.ts";

test("unwrap은 데이터를 꺼낸다", async () => {
  const data = await unwrap(Promise.resolve({ data: { ok: 1 }, response: new Response(null, { status: 200 }) }));
  assert.deepEqual(data, { ok: 1 });
});

test("unwrap은 오류면 서버의 detail로 ApiError를 던진다", async () => {
  await assert.rejects(
    unwrap(Promise.resolve({ error: { detail: "사고가 없습니다" }, response: new Response(null, { status: 404 }) })),
    (e: unknown) => e instanceof ApiError && e.status === 404 && e.message === "사고가 없습니다",
  );
});
