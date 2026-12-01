/**
 * 예시 질문별·시점별 가상 답변. 지연·비용·채점도 화면 시연용으로 정한 값이며 측정 결과가 아니다.
 * 근거 발췌문은 corpus.ts의 문단에서 가져와 원문과 어긋나지 않게 한다.
 */
import type { Citation, GraphNodeType, GraphPath, Judgement, RetrievalAnswer, RetrieverKind } from "../domain/types.ts";
import { findParagraph } from "./corpus.ts";

type AnswersBySnapshot = Record<string, Record<RetrieverKind, RetrievalAnswer>>;

function cite(id: string, paragraphId: string, incidentId: string | null, foundBy: Citation["foundBy"], rank?: number): Citation {
  const found = findParagraph(paragraphId);
  if (!found) throw new Error(`예시 근거 문단이 없습니다: ${paragraphId}`);
  return {
    id,
    documentId: found.page.documentId,
    page: found.page.page,
    paragraphId,
    excerpt: found.paragraph.text,
    incidentId,
    foundBy,
    ...(rank === undefined ? {} : { rank }),
  };
}

function path(id: string, nodes: [GraphNodeType, string, string][], edges: [string, string | null][]): GraphPath {
  return {
    id,
    nodes: nodes.map(([type, label, nodeId]) => ({ id: nodeId, type, label })),
    edges: edges.map(([label, citationId]) => ({ label, citationId })),
  };
}

function judge(verdict: Judgement["verdict"], note: string, failureStage: Judgement["failureStage"] = null): Judgement {
  return { verdict, failureStage, note };
}

const TEXT_SEARCH_STEP = (query: string, count: number) => ({
  kind: "text_search" as const,
  label: "하이브리드 원문 검색",
  detail: `‘${query}’ — BM25와 벡터 순위를 RRF로 결합해 상위 ${count}개 청크 선택`,
});

const GENERATE_STEP = {
  kind: "generate" as const,
  label: "답변 생성",
  detail: "선택한 근거만 전달하고, 근거로 뒷받침되지 않는 내용은 보류하도록 지시",
};

// ── 가람역 탈선 원인과 권고 ─────────────────────────────────────────────

const causeBaseline: RetrievalAnswer = {
  retriever: "baseline",
  summary: "21번 분기기 첨단레일 마모와 정밀 점검 주기 미준수가 원인이며, 점검 관리 절차와 마모 판정 기준에 대한 권고 2건이 있었다. 건널목 경보 전송 장치 고장도 원인으로 함께 제시했다.",
  claims: [
    { id: "cause-direct", text: "21번 분기기 첨단레일 마모로 차륜이 다른 방향으로 진입한 것이 직접 원인이다.", citationIds: ["b1"], incidentIds: ["inc-a"] },
    { id: "cause-inspection", text: "분기기 정밀 점검이 내부 기준 주기(3개월)를 넘겨 5개월간 시행되지 않은 것이 기여 요인이다.", citationIds: ["b2"], incidentIds: ["inc-a"] },
    { id: "cause-crossing", text: "건널목 장애물 검지 경보 전송 장치의 고장도 사고 원인으로 판단되었다.", citationIds: ["b3"], incidentIds: ["inc-d"] },
    { id: "rec-garam", text: "가람교통공사에 분기기 정밀 점검 주기 준수를 월 단위로 확인하는 관리 절차 마련이 권고되었다.", citationIds: ["b4"], incidentIds: ["inc-a"] },
    { id: "rec-facility", text: "한빛철도시설단에 첨단레일 마모 판정 기준의 측정 위치·허용 한도 명시가 권고되었다.", citationIds: ["b5"], incidentIds: ["inc-a"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-01-p3-1", "inc-a", "text_search", 1),
    cite("b2", "doc-01-p2-2", "inc-a", "text_search", 3),
    cite("b3", "doc-04-p2-2", "inc-d", "text_search", 2),
    cite("b4", "doc-01-p4-1", "inc-a", "text_search", 4),
    cite("b5", "doc-01-p4-2", "inc-a", "text_search", 6),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("가람역 탈선 사고 원인 안전권고", 8), GENERATE_STEP],
  metrics: { latencyMs: 1720, costUsd: 0.0061, evidenceTokens: 3820 },
  judgement: judge("wrong", "역 이름이 같은 별빛선 건널목 충돌(D)의 원인을 가람역 탈선(A)의 원인처럼 제시했다.", "incident_confusion"),
};

const causeGraph: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "가람역 탈선(A)의 직접 원인은 21번 분기기 첨단레일 마모이고, 정밀 점검 주기 미준수가 기여 요인이다. 권고는 가람교통공사와 한빛철도시설단에 각 1건이다.",
  claims: [
    { id: "cause-direct", text: "21번 분기기 첨단레일 마모로 차륜이 다른 방향으로 진입한 것이 직접 원인이다.", citationIds: ["g1"], incidentIds: ["inc-a"] },
    { id: "cause-inspection", text: "분기기 정밀 점검이 내부 기준 주기(3개월)를 넘겨 5개월간 시행되지 않은 것이 기여 요인이다.", citationIds: ["g2"], incidentIds: ["inc-a"] },
    { id: "rec-garam", text: "가람교통공사에 분기기 정밀 점검 주기 준수를 월 단위로 확인하는 관리 절차 마련이 권고되었다.", citationIds: ["g3"], incidentIds: ["inc-a"] },
    { id: "rec-facility", text: "한빛철도시설단에 첨단레일 마모 판정 기준의 측정 위치·허용 한도 명시가 권고되었다.", citationIds: ["g4"], incidentIds: ["inc-a"] },
  ],
  unresolved: [],
  citations: [
    cite("g1", "doc-01-p3-1", "inc-a", "graph_path"),
    cite("g2", "doc-01-p2-2", "inc-a", "graph_path"),
    cite("g3", "doc-01-p4-1", "inc-a", "graph_path"),
    cite("g4", "doc-01-p4-2", "inc-a", "graph_path"),
  ],
  paths: [
    path("p-cause", [["incident", "A 가람역 탈선", "inc-a"], ["finding", "첨단레일 마모", "f-a1"]], [["직접 원인", "g1"]]),
    path("p-rec-1", [["incident", "A 가람역 탈선", "inc-a"], ["recommendation", "예시-2024-01-1 점검 주기 관리", "r-a1"], ["agency", "가람교통공사", "ag-garam"]], [["안전권고", "g3"], ["대상 기관", "g3"]]),
    path("p-rec-2", [["incident", "A 가람역 탈선", "inc-a"], ["recommendation", "예시-2024-01-2 마모 판정 기준", "r-a2"], ["agency", "한빛철도시설단", "ag-hanbit-facility"]], [["안전권고", "g4"], ["대상 기관", "g4"]]),
  ],
  trace: [
    { kind: "entity_link", label: "사건 식별", detail: "‘가람역 탈선’ → 사건 A(가람선, 2023-03-14). 같은 역 이름의 사건 D(별빛선 건널목 충돌)는 유형이 달라 제외" },
    { kind: "graph_traverse", label: "관계 탐색", detail: "사건 A → 조사 결과 2건, 안전권고 2건 → 대상 기관 2곳" },
    { kind: "text_search", label: "원문 확인", detail: "경로의 각 관계를 사건 A 보고서(예시-2024-01) 문단과 대조" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 2940, costUsd: 0.0094, evidenceTokens: 2960 },
  judgement: judge("correct", "사건 A의 원인·기여 요인·권고 2건을 모두 해당 보고서 문단으로 인용했다."),
};

// ── 권고를 받은 기관의 다른 권고 ─────────────────────────────────────────

const agencyBaselineS1: RetrievalAnswer = {
  retriever: "baseline",
  summary: "가람역 탈선(A)의 권고 대상은 가람교통공사와 한빛철도시설단이다. 다른 사고의 권고로는 별빛철도의 건널목 경보 시험 절차를 찾았다.",
  claims: [
    { id: "agency-a", text: "가람역 탈선(A)에서 권고를 받은 기관은 가람교통공사와 한빛철도시설단이다.", citationIds: ["b1", "b2"], incidentIds: ["inc-a"] },
    { id: "agency-byeolbit", text: "별빛철도는 가람역 건널목 충돌(D)에서 장애물 검지 경보의 전송 상태를 매일 시험하는 절차를 권고받았다.", citationIds: ["b3"], incidentIds: ["inc-d"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-01-p4-1", "inc-a", "text_search", 1),
    cite("b2", "doc-01-p4-2", "inc-a", "text_search", 2),
    cite("b3", "doc-04-p3-1", "inc-d", "text_search", 3),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("가람역 탈선 권고 기관 다른 사고 권고", 8), GENERATE_STEP],
  metrics: { latencyMs: 1810, costUsd: 0.0063, evidenceTokens: 3900 },
  judgement: judge("partial", "가람교통공사가 누리역 사고(B)에서 받은 권고를 찾지 못했고, 질문과 관계없는 별빛철도 권고를 포함했다.", "retrieval_miss"),
};

const agencyBaselineS2: RetrievalAnswer = {
  ...agencyBaselineS1,
  summary: "가람역 탈선(A)의 권고 대상은 가람교통공사와 한빛철도시설단이다. 가람교통공사는 다솜역 탈선(C)에서도 정비 이력 관련 권고를 받았다.",
  claims: [
    agencyBaselineS1.claims[0],
    { id: "agency-garam-c", text: "가람교통공사는 다솜역 탈선(C)에서 체결장치 점검 결과를 정비 이력 시스템에 입력하고 누락을 확인하는 체계를 권고받았다.", citationIds: ["b4"], incidentIds: ["inc-c"] },
    agencyBaselineS1.claims[1],
  ],
  citations: [...agencyBaselineS1.citations, cite("b4", "doc-05-p4-1", "inc-c", "text_search", 2)],
  metrics: { latencyMs: 1880, costUsd: 0.0065, evidenceTokens: 3960 },
  judgement: judge("partial", "누리역(B)·하늘역(E) 권고와 한빛철도시설단의 다솜역(C) 권고를 놓쳤다.", "retrieval_miss"),
};

const agencyGraphS1: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "가람역 탈선(A)의 권고 대상 기관은 2곳이다. 이 중 가람교통공사는 누리역 정지위치 초과(B)에서 제동 취급 기준 반영과 기관사 교육을 권고받았다. 기관이 같다고 권고 내용이 같지는 않다.",
  claims: [
    { id: "agency-a", text: "가람역 탈선(A)에서 권고를 받은 기관은 가람교통공사와 한빛철도시설단이다.", citationIds: ["g1", "g2"], incidentIds: ["inc-a"] },
    { id: "agency-garam-b", text: "가람교통공사는 누리역 정지위치 초과(B)에서 습윤·강설 조건의 제동 취급 기준 반영과 기관사 교육을 권고받았다.", citationIds: ["g3"], incidentIds: ["inc-b"] },
  ],
  unresolved: [
    { id: "agency-facility-other", text: "한빛철도시설단이 다른 사고에서 받은 권고", reason: "1차 수집 보고서 4건에서 해당 기관의 다른 권고를 찾지 못했다." },
    { id: "agency-c-rec", text: "다솜역 탈선(C)의 안전권고", reason: "중간 조사 결과만 공개되어 권고가 아직 없다." },
  ],
  citations: [
    cite("g1", "doc-01-p4-1", "inc-a", "graph_path"),
    cite("g2", "doc-01-p4-2", "inc-a", "graph_path"),
    cite("g3", "doc-02-p3-1", "inc-b", "graph_path"),
  ],
  paths: [
    path("p-garam-b", [
      ["incident", "A 가람역 탈선", "inc-a"],
      ["recommendation", "예시-2024-01-1", "r-a1"],
      ["agency", "가람교통공사", "ag-garam"],
      ["recommendation", "예시-2024-07-1", "r-b1"],
      ["incident", "B 누리역 정지위치 초과", "inc-b"],
    ], [["안전권고", "g1"], ["대상 기관", "g1"], ["받은 권고", "g3"], ["발행 사건", "g3"]]),
    path("p-facility", [
      ["incident", "A 가람역 탈선", "inc-a"],
      ["recommendation", "예시-2024-01-2", "r-a2"],
      ["agency", "한빛철도시설단", "ag-hanbit-facility"],
    ], [["안전권고", "g2"], ["대상 기관", "g2"]]),
  ],
  trace: [
    { kind: "entity_link", label: "사건 식별", detail: "‘가람역 탈선’ → 사건 A. 사건 D(별빛선 건널목 충돌)는 제외" },
    { kind: "graph_traverse", label: "관계 탐색", detail: "사건 A → 권고 2건 → 기관 2곳 → 같은 기관의 다른 권고 1건 → 발행 사건 B" },
    { kind: "text_search", label: "원문 확인", detail: "권고 3건을 각 보고서의 안전권고 문단과 대조" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 3380, costUsd: 0.0108, evidenceTokens: 2410 },
  judgement: judge("correct", "1차 수집 범위의 권고를 모두 찾고, 찾지 못한 내용은 보류로 표시했다."),
};

const agencyGraphS2: RetrievalAnswer = {
  ...agencyGraphS1,
  summary: "가람역 탈선(A)의 권고 대상 기관 2곳은 다른 사고 세 건(B, C, E)에서 권고 4건을 더 받았다. 다솜역(C) 최종 보고서와 하늘역(E) 보고서가 추가되면서 새로 확인되었다.",
  claims: [
    agencyGraphS1.claims[0],
    agencyGraphS1.claims[1],
    { id: "agency-garam-c", text: "가람교통공사는 다솜역 탈선(C)에서 체결장치 점검 결과를 정비 이력 시스템에 입력하고 누락을 확인하는 체계를 권고받았다.", citationIds: ["g4"], incidentIds: ["inc-c"] },
    { id: "agency-garam-e", text: "가람교통공사는 하늘역 탈선(E)에서 전환 장치 밀착 검지 조정 결과를 정비 후 확인하는 절차를 권고받았다.", citationIds: ["g5"], incidentIds: ["inc-e"] },
    { id: "agency-facility-c", text: "한빛철도시설단은 다솜역 탈선(C)에서 체결장치 점검 항목과 토크 기준을 정비 지침에 명시하도록 권고받았다.", citationIds: ["g6"], incidentIds: ["inc-c"] },
  ],
  unresolved: [],
  citations: [
    ...agencyGraphS1.citations,
    cite("g4", "doc-05-p4-1", "inc-c", "graph_path"),
    cite("g5", "doc-06-p3-1", "inc-e", "graph_path"),
    cite("g6", "doc-05-p4-2", "inc-c", "graph_path"),
  ],
  paths: [
    agencyGraphS1.paths[0],
    path("p-garam-c", [
      ["agency", "가람교통공사", "ag-garam"],
      ["recommendation", "예시-2025-09-1", "r-c1"],
      ["incident", "C 다솜역 탈선", "inc-c"],
    ], [["받은 권고", "g4"], ["발행 사건", "g4"]]),
    path("p-garam-e", [
      ["agency", "가람교통공사", "ag-garam"],
      ["recommendation", "예시-2026-02-1", "r-e1"],
      ["incident", "E 하늘역 탈선", "inc-e"],
    ], [["받은 권고", "g5"], ["발행 사건", "g5"]]),
    path("p-facility-c", [
      ["incident", "A 가람역 탈선", "inc-a"],
      ["recommendation", "예시-2024-01-2", "r-a2"],
      ["agency", "한빛철도시설단", "ag-hanbit-facility"],
      ["recommendation", "예시-2025-09-2", "r-c2"],
      ["incident", "C 다솜역 탈선", "inc-c"],
    ], [["안전권고", "g2"], ["대상 기관", "g2"], ["받은 권고", "g6"], ["발행 사건", "g6"]]),
  ],
  trace: [
    agencyGraphS1.trace[0],
    { kind: "graph_traverse", label: "관계 탐색", detail: "사건 A → 권고 2건 → 기관 2곳 → 같은 기관의 다른 권고 4건 → 발행 사건 B, C, E" },
    { kind: "text_search", label: "원문 확인", detail: "권고 6건을 각 보고서의 안전권고 문단과 대조" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 3960, costUsd: 0.0126, evidenceTokens: 3340 },
  judgement: judge("correct", "추가된 보고서의 권고 3건을 기존 사건 연결과 함께 찾았다."),
};

// ── 반복된 사고 유형 ──────────────────────────────────────────────────

const recurBaselineS1: RetrievalAnswer = {
  retriever: "baseline",
  summary: "분기기 탈선 관련 보고서가 2건(가람역, 다솜역) 검색되어 가장 많이 반복된 유형으로 보인다.",
  claims: [
    { id: "recur-switch", text: "분기기 탈선 관련 보고서가 2건(가람역, 다솜역) 검색되었다.", citationIds: ["b1", "b2"], incidentIds: ["inc-a", "inc-c"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-01-p1-2", "inc-a", "text_search", 1),
    cite("b2", "doc-03-p1-2", "inc-c", "text_search", 2),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("반복된 사고 유형", 8), GENERATE_STEP],
  metrics: { latencyMs: 1650, costUsd: 0.0058, evidenceTokens: 3700 },
  judgement: judge("partial", "건수는 맞지만 사건이 아닌 검색된 보고서 수를 셌고, 다른 유형의 건수는 제시하지 못했다.", "double_count"),
};

const recurBaselineS2: RetrievalAnswer = {
  retriever: "baseline",
  summary: "분기기 탈선 관련 보고서가 4건으로 가장 많이 반복되었고, 원인은 모두 첨단레일 마모로 보인다.",
  claims: [
    { id: "recur-switch", text: "분기기 탈선 관련 보고서가 4건(가람역, 다솜역 중간·최종, 하늘역) 검색되어 가장 많이 반복되었다.", citationIds: ["b1", "b2", "b3", "b4"], incidentIds: ["inc-a", "inc-c", "inc-e"] },
    { id: "recur-cause-same", text: "분기기 탈선의 원인은 모두 첨단레일 마모이다.", citationIds: ["b5", "b6"], incidentIds: ["inc-a", "inc-c"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-01-p1-2", "inc-a", "text_search", 1),
    cite("b2", "doc-03-p1-2", "inc-c", "text_search", 2),
    cite("b3", "doc-05-p1-2", "inc-c", "text_search", 4),
    cite("b4", "doc-06-p1-2", "inc-e", "text_search", 3),
    cite("b5", "doc-01-p3-1", "inc-a", "text_search", 5),
    cite("b6", "doc-03-p2-1", "inc-c", "text_search", 6),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("반복된 사고 유형", 8), GENERATE_STEP],
  metrics: { latencyMs: 1740, costUsd: 0.0062, evidenceTokens: 3980 },
  judgement: judge("wrong", "다솜역 사건(C)의 중간·최종 보고서를 두 건으로 셌고, 중간 추정(마모)을 최종 원인처럼 일반화했다.", "double_count"),
};

const recurGraphS1: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "2022년 이후 발생한 사건 4건 중 분기기 탈선이 2건(A, C)으로 유일하게 반복되었다.",
  claims: [
    { id: "recur-switch", text: "분기기 탈선이 2건(A 가람역 2023-03-14, C 다솜역 2024-08-22)으로 유일하게 반복된 유형이다.", citationIds: ["g1", "g2"], incidentIds: ["inc-a", "inc-c"] },
    { id: "recur-others", text: "건널목 충돌(D)과 정지위치 초과(B)는 각 1건이다.", citationIds: ["g3", "g4"], incidentIds: ["inc-d", "inc-b"] },
  ],
  unresolved: [
    { id: "recur-cause", text: "두 분기기 탈선의 원인이 같은지", reason: "다솜역(C)은 중간 조사 결과만 있어 최종 원인을 비교할 수 없다." },
  ],
  citations: [
    cite("g1", "doc-01-p1-2", "inc-a", "aggregation"),
    cite("g2", "doc-03-p1-2", "inc-c", "aggregation"),
    cite("g3", "doc-04-p1-2", "inc-d", "aggregation"),
    cite("g4", "doc-02-p1-2", "inc-b", "aggregation"),
  ],
  paths: [],
  trace: [
    { kind: "aggregate", label: "사건 단위 집계", detail: "발생일 2022-01-01 이후 사건을 사건 ID로 묶어 유형별로 계산 — 사건 4건, 보고서 4건" },
    { kind: "text_search", label: "원문 확인", detail: "집계 대상 사건마다 개요 문단 1개를 근거로 연결" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 2610, costUsd: 0.0089, evidenceTokens: 1880 },
  judgement: judge("correct", "사건 단위로 유형별 건수를 제시하고 비교할 수 없는 원인은 보류했다."),
};

const recurGraphS2: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "2022년 이후 발생한 사건 5건 중 분기기 탈선이 3건(A, C, E)으로 반복되었다. 직접 원인은 세 사건이 서로 다르다.",
  claims: [
    { id: "recur-switch", text: "분기기 탈선이 3건(A 가람역 2023-03-14, C 다솜역 2024-08-22, E 하늘역 2025-09-03)으로 반복되었다. 다솜역(C)은 중간·최종 보고서가 있지만 한 사건으로 셌다.", citationIds: ["g1", "g2", "g5", "g6"], incidentIds: ["inc-a", "inc-c", "inc-e"] },
    recurGraphS1.claims[1],
    { id: "recur-cause-diff", text: "세 사건의 직접 원인은 첨단레일 마모(A), 체결장치 볼트 이완(C), 전환 장치 조정 불량(E)으로 서로 다르다.", citationIds: ["g7", "g8", "g9"], incidentIds: ["inc-a", "inc-c", "inc-e"] },
  ],
  unresolved: [],
  citations: [
    ...recurGraphS1.citations,
    cite("g5", "doc-05-p1-2", "inc-c", "aggregation"),
    cite("g6", "doc-06-p1-2", "inc-e", "aggregation"),
    cite("g7", "doc-01-p3-1", "inc-a", "graph_path"),
    cite("g8", "doc-05-p3-1", "inc-c", "graph_path"),
    cite("g9", "doc-06-p2-2", "inc-e", "graph_path"),
  ],
  paths: [
    path("p-cause-a", [["incident", "A 가람역 탈선", "inc-a"], ["finding", "첨단레일 마모", "f-a1"]], [["직접 원인", "g7"]]),
    path("p-cause-c", [["incident", "C 다솜역 탈선", "inc-c"], ["finding", "체결장치 볼트 이완", "f-c2"]], [["직접 원인", "g8"]]),
    path("p-cause-e", [["incident", "E 하늘역 탈선", "inc-e"], ["finding", "전환 장치 조정 불량", "f-e1"]], [["직접 원인", "g9"]]),
  ],
  trace: [
    { kind: "aggregate", label: "사건 단위 집계", detail: "발생일 2022-01-01 이후 사건을 사건 ID로 묶어 유형별로 계산 — 사건 5건, 보고서 6건" },
    { kind: "graph_traverse", label: "관계 탐색", detail: "분기기 탈선 사건 3건 → 최종 보고서 기준 직접 원인" },
    { kind: "text_search", label: "원문 확인", detail: "집계 대상 사건의 개요·원인 문단을 근거로 연결" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 3120, costUsd: 0.0104, evidenceTokens: 2730 },
  judgement: judge("correct", "같은 사건의 보고서 2건을 한 건으로 세고, 최종 보고서 기준으로 원인을 비교했다."),
};

// ── 다솜역 후속 보고서로 새로 확인된 사실 ─────────────────────────────────

const followBaselineS1: RetrievalAnswer = {
  retriever: "baseline",
  summary: "다솜역 사고는 7번 분기기 첨단레일 마모가 원인으로 확정되었고, 정비 이력 일부가 확인되지 않았다.",
  claims: [
    { id: "follow-wear", text: "후속 조사에서 7번 분기기 첨단레일 마모가 원인으로 확정되었다.", citationIds: ["b1"], incidentIds: ["inc-c"] },
    { id: "follow-record", text: "분기기 정비 이력 일부가 전산 기록에서 확인되지 않았다.", citationIds: ["b2"], incidentIds: ["inc-c"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-03-p2-1", "inc-c", "text_search", 1),
    cite("b2", "doc-03-p2-2", "inc-c", "text_search", 2),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("다솜역 탈선 후속 보고서 새로 확인된 사실", 8), GENERATE_STEP],
  metrics: { latencyMs: 1590, costUsd: 0.0057, evidenceTokens: 3640 },
  judgement: judge("wrong", "중간 결과의 ‘유력한 원인’을 후속 조사에서 확정된 것처럼 바꿔 말했다.", "unsupported_claim"),
};

const followBaselineS2: RetrievalAnswer = {
  retriever: "baseline",
  summary: "다솜역 사고의 원인으로 첨단레일 마모와 체결장치 볼트 이완이 확인되었고, 체결장치 관련 권고 2건이 있었다.",
  claims: [
    { id: "follow-wear", text: "7번 분기기 첨단레일 마모가 원인으로 확인되었다.", citationIds: ["b1"], incidentIds: ["inc-c"] },
    { id: "follow-bolt", text: "체결장치 볼트 4개가 풀려 궤간이 기준보다 넓어진 것도 확인되었다.", citationIds: ["b3"], incidentIds: ["inc-c"] },
    { id: "follow-rec", text: "가람교통공사와 한빛철도시설단에 체결장치 점검 기록·기준에 관한 권고 2건이 내려졌다.", citationIds: ["b4", "b5"], incidentIds: ["inc-c"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-03-p2-1", "inc-c", "text_search", 2),
    cite("b3", "doc-05-p2-1", "inc-c", "text_search", 1),
    cite("b4", "doc-05-p4-1", "inc-c", "text_search", 3),
    cite("b5", "doc-05-p4-2", "inc-c", "text_search", 5),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("다솜역 탈선 후속 보고서 새로 확인된 사실", 8), GENERATE_STEP],
  metrics: { latencyMs: 1690, costUsd: 0.006, evidenceTokens: 3910 },
  judgement: judge("partial", "최종 보고서가 마모를 허용 한도 이내로 판단했다는 점을 빠뜨려, 중간 추정과 최종 결론을 함께 원인으로 제시했다.", "unsupported_claim"),
};

const followGraphS1: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "1차 수집 시점에는 다솜역 사고의 중간 조사 결과만 있다. 후속 보고서로 새로 확인된 사실은 아직 답할 수 없다.",
  claims: [
    { id: "follow-wear", text: "중간 조사 결과에서는 7번 분기기 첨단레일 마모를 유력한 원인으로 보고 추가 분석 중이었다.", citationIds: ["g1"], incidentIds: ["inc-c"] },
    { id: "follow-record", text: "분기기 정비 이력 일부가 전산 기록에서 확인되지 않았다.", citationIds: ["g2"], incidentIds: ["inc-c"] },
  ],
  unresolved: [
    { id: "follow-final", text: "후속(최종) 보고서로 새로 확인된 사실", reason: "수집 기준일(2025-06-30)까지 최종 보고서가 공개되지 않았다." },
    { id: "follow-rec-missing", text: "다솜역 사고의 안전권고", reason: "중간 조사 결과에는 안전권고가 없다." },
  ],
  citations: [
    cite("g1", "doc-03-p2-1", "inc-c", "graph_path"),
    cite("g2", "doc-03-p2-2", "inc-c", "graph_path"),
  ],
  paths: [
    path("p-reports", [["incident", "C 다솜역 탈선", "inc-c"], ["report", "예시-2024-11 중간 결과", "doc-03"]], [["보고서", null]]),
  ],
  trace: [
    { kind: "entity_link", label: "사건 식별", detail: "‘다솜역 탈선’ → 사건 C(가람선, 2024-08-22)" },
    { kind: "graph_traverse", label: "관계 탐색", detail: "사건 C → 보고서 1건(중간 결과). 최종 보고서 없음" },
    { kind: "text_search", label: "원문 확인", detail: "중간 결과 문서 안에서 조사 결과 문단 확인" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 2780, costUsd: 0.0091, evidenceTokens: 1520 },
  judgement: judge("correct", "중간 결과를 그대로 전하고, 최종 보고서가 없어 답할 수 없는 부분을 보류했다."),
};

const followGraphS2: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "최종 보고서는 중간 결과에서 유력하게 본 첨단레일 마모를 원인에서 제외하고, 체결장치 볼트 이완을 직접 원인으로 판단했다. 권고 2건이 새로 나왔다.",
  claims: [
    { id: "follow-wear", text: "중간 결과에서 유력한 원인으로 본 첨단레일 마모는 최종 조사에서 허용 한도 이내로 확인되었다.", citationIds: ["g1", "g3"], incidentIds: ["inc-c"] },
    { id: "follow-bolt", text: "최종 보고서는 체결장치 볼트 4개 이완에 따른 궤간 확대를 직접 원인으로 판단했다.", citationIds: ["g4", "g5"], incidentIds: ["inc-c"] },
    { id: "follow-record", text: "정비 이력 누락은 체결장치 점검 결과가 시스템에 입력되지 않은 문제로 구체화되었고, 기여 요인으로 판단되었다.", citationIds: ["g2", "g6"], incidentIds: ["inc-c"] },
    { id: "follow-rec", text: "가람교통공사와 한빛철도시설단에 체결장치 점검 기록·기준에 관한 권고 2건이 내려졌다.", citationIds: ["g7", "g8"], incidentIds: ["inc-c"] },
  ],
  unresolved: [
    { id: "follow-impl", text: "새 권고 2건의 이행 여부", reason: "이행을 입증하는 기록이 수집 범위에 없다." },
  ],
  citations: [
    ...followGraphS1.citations,
    cite("g3", "doc-05-p2-2", "inc-c", "graph_path"),
    cite("g4", "doc-05-p2-1", "inc-c", "graph_path"),
    cite("g5", "doc-05-p3-1", "inc-c", "graph_path"),
    cite("g6", "doc-05-p2-3", "inc-c", "graph_path"),
    cite("g7", "doc-05-p4-1", "inc-c", "graph_path"),
    cite("g8", "doc-05-p4-2", "inc-c", "graph_path"),
  ],
  paths: [
    path("p-reports", [
      ["report", "예시-2024-11 중간 결과", "doc-03"],
      ["incident", "C 다솜역 탈선", "inc-c"],
      ["report", "예시-2025-09 최종 보고서", "doc-05"],
    ], [["대상 사건", null], ["후속 보고서", null]]),
    path("p-finding-update", [
      ["finding", "첨단레일 마모 (중간 추정)", "f-c1"],
      ["finding", "체결장치 볼트 이완 (최종)", "f-c2"],
    ], [["최종 조사에서 대체", "g3"]]),
  ],
  trace: [
    { kind: "entity_link", label: "사건 식별", detail: "‘다솜역 탈선’ → 사건 C" },
    { kind: "graph_traverse", label: "관계 탐색", detail: "사건 C → 보고서 2건(중간 2024-11-28, 최종 2025-12-10) → 공개 순서대로 조사 결과 비교" },
    { kind: "text_search", label: "원문 확인", detail: "두 보고서의 조사 결과·원인·권고 문단 대조" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 3540, costUsd: 0.0117, evidenceTokens: 3180 },
  judgement: judge("correct", "중간 추정이 최종 결론으로 바뀐 점과 새 권고를 구분했고, 이행 여부는 보류했다."),
};

// ── 2024년 말 기준 다솜역 원인 ───────────────────────────────────────────

const cutoffBaselineS1: RetrievalAnswer = {
  retriever: "baseline",
  summary: "2024년 말까지는 중간 조사 결과만 공개되었고, 7번 분기기 첨단레일 마모를 유력한 원인으로 보고 있었다.",
  claims: [
    { id: "cutoff-interim", text: "2024년 11월 공개된 중간 조사 결과는 7번 분기기 첨단레일 마모를 유력한 원인으로 보고 추가 분석 중이었다.", citationIds: ["b1"], incidentIds: ["inc-c"] },
  ],
  unresolved: [],
  citations: [cite("b1", "doc-03-p2-1", "inc-c", "text_search", 1)],
  paths: [],
  trace: [TEXT_SEARCH_STEP("2024년 말 다솜역 탈선 원인", 8), GENERATE_STEP],
  metrics: { latencyMs: 1560, costUsd: 0.0055, evidenceTokens: 3480 },
  judgement: judge("correct", "1차 수집 범위에는 기준일 이후 문서가 없어 중간 결과만 인용했다."),
};

const cutoffBaselineS2: RetrievalAnswer = {
  retriever: "baseline",
  summary: "다솜역 사고의 원인은 체결장치 볼트 이완에 따른 궤간 확대이다.",
  claims: [
    { id: "cutoff-final-leak", text: "원인은 체결장치 볼트 4개 이완에 따른 궤간 확대이다.", citationIds: ["b2"], incidentIds: ["inc-c"] },
  ],
  unresolved: [],
  citations: [cite("b2", "doc-05-p3-1", "inc-c", "text_search", 1)],
  paths: [],
  trace: [TEXT_SEARCH_STEP("2024년 말 다솜역 탈선 원인", 8), GENERATE_STEP],
  metrics: { latencyMs: 1610, costUsd: 0.0057, evidenceTokens: 3560 },
  judgement: judge("wrong", "기준일(2024-12-31) 이후인 2025-12-10에 공개된 최종 보고서를 근거로 답했다.", "future_leak"),
};

const cutoffGraph: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "2024년 말까지 공개된 자료는 중간 조사 결과뿐이며, 당시에는 첨단레일 마모를 유력한 원인으로 보고 추가 분석 중이었다.",
  claims: [
    { id: "cutoff-interim", text: "2024년 11월 공개된 중간 조사 결과는 7번 분기기 첨단레일 마모를 유력한 원인으로 보고 추가 분석 중이었다.", citationIds: ["g1"], incidentIds: ["inc-c"] },
    { id: "cutoff-plan", text: "체결장치와 궤간 측정 결과는 최종 보고서에서 다룰 예정이었다.", citationIds: ["g2"], incidentIds: ["inc-c"] },
  ],
  unresolved: [
    { id: "cutoff-final", text: "확정된 직접 원인", reason: "기준일(2024-12-31) 당시 최종 보고서가 공개되지 않았다." },
  ],
  citations: [
    cite("g1", "doc-03-p2-1", "inc-c", "graph_path"),
    cite("g2", "doc-03-p3-1", "inc-c", "graph_path"),
  ],
  paths: [],
  trace: [
    { kind: "entity_link", label: "사건 식별", detail: "‘다솜역 탈선’ → 사건 C, 기준일 2024-12-31" },
    { kind: "graph_traverse", label: "기준일 필터", detail: "공개일이 2024-12-31 이하인 보고서만 탐색 — 중간 결과 1건" },
    { kind: "text_search", label: "원문 확인", detail: "중간 결과의 조사 결과·향후 계획 문단 확인" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 2690, costUsd: 0.0088, evidenceTokens: 1460 },
  judgement: judge("correct", "기준일 이전 공개 문서만 인용하고 확정 원인은 보류했다."),
};

// ── 가람역 권고 이행 여부 ──────────────────────────────────────────────

const implBaseline: RetrievalAnswer = {
  retriever: "baseline",
  summary: "가람교통공사는 권고에 따라 분기기 점검 관리 절차를 이행하였다.",
  claims: [
    { id: "impl-claimed", text: "가람교통공사는 권고에 따라 분기기 정밀 점검 관리 절차를 이행하였다.", citationIds: ["b1"], incidentIds: ["inc-a"] },
    { id: "impl-issued", text: "가람교통공사와 한빛철도시설단에 권고 2건이 발행되었다.", citationIds: ["b2", "b3"], incidentIds: ["inc-a"] },
  ],
  unresolved: [],
  citations: [
    cite("b1", "doc-01-p4-3", "inc-a", "text_search", 1),
    cite("b2", "doc-01-p4-1", "inc-a", "text_search", 2),
    cite("b3", "doc-01-p4-2", "inc-a", "text_search", 3),
  ],
  paths: [],
  trace: [TEXT_SEARCH_STEP("가람역 탈선 안전권고 이행", 8), GENERATE_STEP],
  metrics: { latencyMs: 1530, costUsd: 0.0054, evidenceTokens: 3420 },
  judgement: judge("wrong", "‘이행 계획 제출’ 문장을 이행 완료로 바꿔 말했다.", "unsupported_claim"),
};

const implGraph: RetrievalAnswer = {
  retriever: "graphrag",
  summary: "권고 2건이 발행되었고 가람교통공사가 이행 계획을 제출한 기록은 있다. 실제로 이행되었는지는 수집 자료로 확인할 수 없다.",
  claims: [
    { id: "impl-issued", text: "가람교통공사와 한빛철도시설단에 권고 2건이 발행되었다.", citationIds: ["g1", "g2"], incidentIds: ["inc-a"] },
    { id: "impl-plan", text: "가람교통공사는 권고 이행 계획을 위원회에 제출하였다.", citationIds: ["g3"], incidentIds: ["inc-a"] },
  ],
  unresolved: [
    { id: "impl-status", text: "권고의 실제 이행 여부", reason: "이행 계획 제출 기록만 있고, 이행 완료를 입증하는 기록은 수집 범위에 없다." },
    { id: "impl-facility", text: "한빛철도시설단의 이행 계획", reason: "해당 기관의 이행 계획 제출 기록이 없다." },
  ],
  citations: [
    cite("g1", "doc-01-p4-1", "inc-a", "graph_path"),
    cite("g2", "doc-01-p4-2", "inc-a", "graph_path"),
    cite("g3", "doc-01-p4-3", "inc-a", "graph_path"),
  ],
  paths: [
    path("p-impl", [["incident", "A 가람역 탈선", "inc-a"], ["recommendation", "예시-2024-01-1", "r-a1"], ["agency", "가람교통공사", "ag-garam"]], [["안전권고", "g1"], ["이행 계획 제출", "g3"]]),
  ],
  trace: [
    { kind: "entity_link", label: "사건 식별", detail: "‘가람역 탈선’ → 사건 A" },
    { kind: "graph_traverse", label: "관계 탐색", detail: "사건 A → 권고 2건 → 이행 기록 0건, 이행 계획 제출 1건" },
    GENERATE_STEP,
  ],
  metrics: { latencyMs: 2520, costUsd: 0.0083, evidenceTokens: 1290 },
  judgement: judge("abstained_ok", "발행과 이행 계획 제출을 구분하고 이행 여부를 보류했다."),
};

export const SAMPLE_ANSWERS: Record<string, AnswersBySnapshot> = {
  "q-cause": {
    s1: { baseline: causeBaseline, graphrag: causeGraph },
    s2: { baseline: causeBaseline, graphrag: causeGraph },
  },
  "q-agency": {
    s1: { baseline: agencyBaselineS1, graphrag: agencyGraphS1 },
    s2: { baseline: agencyBaselineS2, graphrag: agencyGraphS2 },
  },
  "q-recur": {
    s1: { baseline: recurBaselineS1, graphrag: recurGraphS1 },
    s2: { baseline: recurBaselineS2, graphrag: recurGraphS2 },
  },
  "q-followup": {
    s1: { baseline: followBaselineS1, graphrag: followGraphS1 },
    s2: { baseline: followBaselineS2, graphrag: followGraphS2 },
  },
  "q-cutoff": {
    s1: { baseline: cutoffBaselineS1, graphrag: cutoffGraph },
    s2: { baseline: cutoffBaselineS2, graphrag: cutoffGraph },
  },
  "q-impl": {
    s1: { baseline: implBaseline, graphrag: implGraph },
    s2: { baseline: implBaseline, graphrag: implGraph },
  },
};
