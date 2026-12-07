import assert from "node:assert/strict";
import test from "node:test";

import { isExpiredSignature, pdfPageSrc } from "./report-pdf.ts";

test("pdfPageSrc는 서명 URL 뒤에 쪽 번호를 붙이고 범위를 맞춘다", () => {
  const url = "https://s.supabase.co/storage/v1/object/sign/b/a.pdf?token=t";
  assert.equal(pdfPageSrc("blob:http://localhost:3104/abc", 5), "blob:http://localhost:3104/abc#page=5");
  assert.equal(pdfPageSrc(url, 7), `${url}#page=7`);
  assert.equal(pdfPageSrc(`${url}#page=2`, 3), `${url}#page=3`);
  assert.equal(pdfPageSrc(url, null), `${url}#page=1`);
  assert.equal(pdfPageSrc(url, 0), `${url}#page=1`);
  assert.equal(pdfPageSrc(url, 90, 42), `${url}#page=42`);
});

test("isExpiredSignature는 Storage의 서명 거절(400·401·403)만 참", () => {
  for (const code of [400, 401, 403]) assert.equal(isExpiredSignature(code), true);
  for (const code of [200, 404, 500, 503]) assert.equal(isExpiredSignature(code), false);
});
