import assert from "node:assert/strict";
import test from "node:test";

import { REC_STATUSES, branchName, formatDate, formatPages, formatSeconds, relationName, sharedName } from "./labels.ts";

test("formatDate는 백엔드 날짜를 한국식으로, 빈 값은 '날짜 없음'으로", () => {
  assert.equal(formatDate("2024-03-05"), "2024. 3. 5.");
  assert.equal(formatDate("2024-03"), "2024. 3.");
  assert.equal(formatDate(null), "날짜 없음");
});

test("formatPages는 쪽 범위를 줄인다", () => {
  assert.equal(formatPages(3, 3), "3쪽");
  assert.equal(formatPages(3, 5), "3~5쪽");
  assert.equal(formatPages(null, null), "쪽 정보 없음");
});

test("formatSeconds", () => {
  assert.equal(formatSeconds(12.34), "12.3초");
  assert.equal(formatSeconds(75), "1분 15초");
});

test("모르는 가지·관계 이름은 그대로 보인다", () => {
  assert.equal(branchName("recs_t2c"), "조건으로 고른 권고의 이행");
  assert.equal(branchName("new_branch"), "new_branch");
  assert.equal(relationName("NEW_REL"), "NEW_REL");
});

test("이행 상태는 백엔드 RecStatus 일곱 가지", () => {
  assert.equal(REC_STATUSES.length, 7);
  assert.ok(REC_STATUSES.includes("후속 문서 범위 확인 필요"));
  assert.ok(REC_STATUSES.includes("점검 적합(점검 범위만 확인)"));
});

test("sharedName은 비슷한 사고의 공유 속성을 풀어 쓴다", () => {
  assert.equal(sharedName("cause_type:선로"), "원인 유형 선로");
  assert.equal(sharedName("class:8500호대 기관차"), "차량 계열 8500호대 기관차");
  assert.equal(sharedName("freight"), "화물");
  assert.equal(sharedName("odd"), "odd");
});
