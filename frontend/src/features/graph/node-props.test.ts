import assert from "node:assert/strict";
import test from "node:test";

import { canvasLabel, visibleProps } from "./node-props.ts";

test("visibleProps는 한국어 이름으로, 내부 ID·중복 본문·요약 칸은 숨긴다", () => {
  const rows = visibleProps(
    {
      rec_id: "230392:R6", number: "4.3.3", text: "원문", parts: "원문", urgent: false, page: 52,
      extractor: "graph-extract-v2", short_name: "요약", short_name_version: "graph-summary-v1",
    },
    "4.3.3 요약",
  );
  assert.deepEqual(rows, [["번호", "4.3.3"], ["긴급", "아니요"], ["쪽", "p.52"]]);
});

test("visibleProps는 제목과 같은 값과 빈 값을 빼고 모르는 칸은 원래 이름으로 뒤에 둔다", () => {
  const rows = visibleProps({ title: "도담역 탈선", line: "", extra: "x", accident_type: "탈선" }, "도담역 탈선");
  assert.deepEqual(rows, [["사고 종류", "탈선"], ["extra", "x"]]);
});

test("canvasLabel은 긴 이름만 말줄임한다", () => {
  assert.equal(canvasLabel("짧은 이름"), "짧은 이름");
  assert.equal(canvasLabel("가".repeat(40)), `${"가".repeat(33)}…`);
});
