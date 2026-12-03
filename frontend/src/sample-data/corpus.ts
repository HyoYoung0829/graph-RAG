/**
 * 화면 시연용 가상 자료.
 *
 * 노선·역·기관·사건·보고서 번호는 모두 지어낸 것이며 실제 철도사고나 조사 결과와 관계가 없다.
 * 실제 표본 조사(docs/research/)가 끝나면 이 파일이 아니라 API 응답으로 대체한다.
 */
import type { Agency, CorpusSnapshot, DocumentPage, Finding, Incident, Recommendation, SourceDocument } from "../domain/types.ts";
import { generateCorpus } from "./generated.ts";

export const DISCLAIMER = "이 문서는 화면 시연을 위해 작성한 가상의 예시이며 실제 사고·기관·조사 결과와 관계가 없다.";

// ── 예시 질문의 답변이 직접 다루는 핵심 자료 ──────────────────────────────

const CORE_AGENCIES: Agency[] = [
  { id: "ag-garam", name: "가람교통공사", kind: "operator" },
  { id: "ag-hanbit-facility", name: "한빛철도시설단", kind: "facility" },
  { id: "ag-hanbit-rolling", name: "한빛차량정비", kind: "rolling_stock" },
  { id: "ag-byeolbit", name: "별빛철도", kind: "operator" },
];

const CORE_INCIDENTS: Incident[] = [
  { id: "inc-a", code: "INC-2023-014", marker: "A", title: "가람선 가람역 구내 탈선", occurredAt: "2023-03-14", line: "가람선", station: "가람역", category: "분기기 탈선", operatorId: "ag-garam", summary: "회송 중이던 전동열차가 21번 분기기를 통과하던 중 1량이 탈선했다. 인명 피해는 없었다." },
  { id: "inc-b", code: "INC-2024-002", marker: "B", title: "누리선 누리역 정지위치 초과", occurredAt: "2024-01-09", line: "누리선", station: "누리역", category: "정지위치 초과", operatorId: "ag-garam", summary: "강설로 젖은 레일에서 열차가 정지위치를 약 18m 지나 정차했다." },
  { id: "inc-c", code: "INC-2024-031", marker: "C", title: "가람선 다솜역 분기기 탈선", occurredAt: "2024-08-22", line: "가람선", station: "다솜역", category: "분기기 탈선", operatorId: "ag-garam", summary: "7번 분기기에서 열차 1량이 탈선했다. 중간 조사 결과와 최종 보고서가 따로 공개되었다." },
  { id: "inc-d", code: "INC-2022-027", marker: "D", title: "별빛선 가람역 건널목 충돌", occurredAt: "2022-11-05", line: "별빛선", station: "가람역", category: "건널목 충돌", operatorId: "ag-byeolbit", summary: "가람역 인근 건널목에서 열차가 차단기 안쪽에 멈춰 있던 화물차와 충돌했다." },
  { id: "inc-e", code: "INC-2025-019", marker: "E", title: "누리선 하늘역 분기기 탈선", occurredAt: "2025-09-03", line: "누리선", station: "하늘역", category: "분기기 탈선", operatorId: "ag-garam", summary: "3번 분기기에서 전환 장치 밀착 불량으로 열차 1량이 탈선했다." },
];

const indexed = (chunkCount: number, entityCount: number, ingestedAt: string): SourceDocument["processing"] => ({ status: "indexed", chunkCount, entityCount, ingestedAt });

const CORE_DOCUMENTS: SourceDocument[] = [
  { id: "doc-01", title: "가람역 구내 열차 탈선 조사보고서", reportNumber: "예시-2024-01", kind: "final_report", publishedAt: "2024-02-20", incidentIds: ["inc-a"], pageCount: 4, originUrl: null, processing: indexed(8, 4, "2024-02-21") },
  { id: "doc-02", title: "누리역 정지위치 초과 조사보고서", reportNumber: "예시-2024-07", kind: "final_report", publishedAt: "2024-11-15", incidentIds: ["inc-b"], pageCount: 3, originUrl: null, processing: indexed(6, 4, "2024-11-16") },
  { id: "doc-03", title: "다솜역 분기기 탈선 중간 조사 결과", reportNumber: "예시-2024-11", kind: "interim_report", publishedAt: "2024-11-28", incidentIds: ["inc-c"], pageCount: 3, originUrl: null, processing: indexed(5, 2, "2024-11-29") },
  { id: "doc-04", title: "가람역 건널목 충돌 조사보고서", reportNumber: "예시-2023-05", kind: "final_report", publishedAt: "2023-09-12", incidentIds: ["inc-d"], pageCount: 3, originUrl: null, processing: indexed(5, 2, "2023-09-13") },
  { id: "doc-05", title: "다솜역 분기기 탈선 조사보고서(최종)", reportNumber: "예시-2025-09", kind: "final_report", publishedAt: "2025-12-10", incidentIds: ["inc-c"], pageCount: 4, originUrl: null, processing: indexed(8, 4, "2025-12-11") },
  { id: "doc-06", title: "하늘역 분기기 탈선 조사보고서", reportNumber: "예시-2026-02", kind: "final_report", publishedAt: "2026-02-27", incidentIds: ["inc-e"], pageCount: 3, originUrl: null, processing: indexed(6, 2, "2026-02-28") },
];

const CORE_FINDINGS: Finding[] = [
  { id: "f-a1", incidentId: "inc-a", reportId: "doc-01", kind: "direct_cause", text: "21번 분기기 첨단레일 마모로 차륜이 다른 방향으로 진입", paragraphId: "doc-01-p3-1", superseded: false },
  { id: "f-a2", incidentId: "inc-a", reportId: "doc-01", kind: "contributing", text: "분기기 정밀 점검 주기(3개월) 미준수", paragraphId: "doc-01-p2-2", superseded: false },
  { id: "f-b1", incidentId: "inc-b", reportId: "doc-02", kind: "direct_cause", text: "습윤 레일에서 평소와 같은 제동 개시", paragraphId: "doc-02-p2-1", superseded: false },
  { id: "f-b2", incidentId: "inc-b", reportId: "doc-02", kind: "contributing", text: "습윤 레일 제동 취급 기준 부재", paragraphId: "doc-02-p2-2", superseded: false },
  { id: "f-c1", incidentId: "inc-c", reportId: "doc-03", kind: "observation", text: "7번 분기기 첨단레일 마모를 유력한 원인으로 추정", paragraphId: "doc-03-p2-1", superseded: true },
  { id: "f-c3", incidentId: "inc-c", reportId: "doc-03", kind: "observation", text: "분기기 정비 이력 일부 누락", paragraphId: "doc-03-p2-2", superseded: true },
  { id: "f-c2", incidentId: "inc-c", reportId: "doc-05", kind: "direct_cause", text: "체결장치 볼트 이완에 따른 궤간 확대", paragraphId: "doc-05-p3-1", superseded: false },
  { id: "f-c4", incidentId: "inc-c", reportId: "doc-05", kind: "contributing", text: "체결장치 점검 결과의 정비 이력 미입력", paragraphId: "doc-05-p2-3", superseded: false },
  { id: "f-d1", incidentId: "inc-d", reportId: "doc-04", kind: "direct_cause", text: "장애물 검지 경보 전송 장치 고장", paragraphId: "doc-04-p2-2", superseded: false },
  { id: "f-e1", incidentId: "inc-e", reportId: "doc-06", kind: "direct_cause", text: "전환 장치 밀착 검지 조정 불량", paragraphId: "doc-06-p2-2", superseded: false },
];

const CORE_RECOMMENDATIONS: Recommendation[] = [
  { id: "r-a1", code: "예시-2024-01-1", incidentId: "inc-a", reportId: "doc-01", agencyId: "ag-garam", text: "분기기 정밀 점검 주기 준수 여부를 월 단위로 확인하는 관리 절차 마련", issuedAt: "2024-02-20", implementation: "plan_submitted", paragraphId: "doc-01-p4-1" },
  { id: "r-a2", code: "예시-2024-01-2", incidentId: "inc-a", reportId: "doc-01", agencyId: "ag-hanbit-facility", text: "첨단레일 마모 판정 기준에 측정 위치와 허용 한도 명시", issuedAt: "2024-02-20", implementation: "no_record", paragraphId: "doc-01-p4-2" },
  { id: "r-b1", code: "예시-2024-07-1", incidentId: "inc-b", reportId: "doc-02", agencyId: "ag-garam", text: "습윤·강설 조건의 제동 취급 기준 반영과 기관사 교육", issuedAt: "2024-11-15", implementation: "no_record", paragraphId: "doc-02-p3-1" },
  { id: "r-b2", code: "예시-2024-07-2", incidentId: "inc-b", reportId: "doc-02", agencyId: "ag-hanbit-rolling", text: "활주 방지 장치 정기 점검에 응답 시간 측정 추가", issuedAt: "2024-11-15", implementation: "no_record", paragraphId: "doc-02-p3-2" },
  { id: "r-d1", code: "예시-2023-05-1", incidentId: "inc-d", reportId: "doc-04", agencyId: "ag-byeolbit", text: "건널목 장애물 검지 경보 전송 상태를 매일 시험하는 절차 마련", issuedAt: "2023-09-12", implementation: "no_record", paragraphId: "doc-04-p3-1" },
  { id: "r-c1", code: "예시-2025-09-1", incidentId: "inc-c", reportId: "doc-05", agencyId: "ag-garam", text: "분기기 체결장치 점검 결과를 정비 이력에 입력하고 누락을 확인하는 체계", issuedAt: "2025-12-10", implementation: "no_record", paragraphId: "doc-05-p4-1" },
  { id: "r-c2", code: "예시-2025-09-2", incidentId: "inc-c", reportId: "doc-05", agencyId: "ag-hanbit-facility", text: "분기기 체결장치 점검 항목과 토크 기준을 정비 지침에 명시", issuedAt: "2025-12-10", implementation: "no_record", paragraphId: "doc-05-p4-2" },
  { id: "r-e1", code: "예시-2026-02-1", incidentId: "inc-e", reportId: "doc-06", agencyId: "ag-garam", text: "전환 장치 밀착 검지 조정 결과를 정비 후 확인하는 절차 마련", issuedAt: "2026-02-27", implementation: "no_record", paragraphId: "doc-06-p3-1" },
];

function page(documentId: string, pageNumber: number, heading: string, paragraphs: string[]): DocumentPage {
  return {
    documentId,
    page: pageNumber,
    heading,
    paragraphs: paragraphs.map((text, index) => ({ id: `${documentId}-p${pageNumber}-${index + 1}`, text })),
  };
}

const CORE_PAGES: DocumentPage[] = [
  page("doc-01", 1, "개요", [
    DISCLAIMER,
    "2023년 3월 14일 09시 12분경 가람선 가람역 구내에서 회송 중이던 전동열차가 21번 분기기를 통과하던 중 1량이 탈선하였다. 인명 피해는 없었다.",
  ]),
  page("doc-01", 2, "조사 결과", [
    "21번 분기기 첨단레일 끝부분에서 기준을 넘는 마모가 확인되었다.",
    "해당 분기기의 정밀 점검은 내부 기준 주기(3개월)를 넘겨 5개월 동안 시행되지 않았다.",
  ]),
  page("doc-01", 3, "원인", [
    "위원회는 첨단레일 마모로 차륜이 분기기 안에서 다른 방향으로 진입한 것을 사고의 직접 원인으로, 정밀 점검 주기 미준수를 기여 요인으로 판단하였다.",
  ]),
  page("doc-01", 4, "안전권고", [
    "가람교통공사는 분기기 정밀 점검 주기 준수 여부를 월 단위로 확인하는 관리 절차를 마련할 것. (권고 예시-2024-01-1)",
    "한빛철도시설단은 첨단레일 마모 판정 기준에 측정 위치와 허용 한도를 구체적으로 명시할 것. (권고 예시-2024-01-2)",
    "가람교통공사는 권고 이행 계획을 위원회에 제출하였다.",
  ]),

  page("doc-02", 1, "개요", [
    DISCLAIMER,
    "2024년 1월 9일 07시 40분경 누리선 누리역에 진입하던 열차가 정지위치를 약 18m 지나 정차하였다.",
  ]),
  page("doc-02", 2, "조사 결과", [
    "강설로 레일 표면이 젖은 상태였으나 제동 개시 시점은 평소와 같았다.",
    "습윤 레일 조건의 제동 취급 기준이 운전 취급 규정에 반영되어 있지 않았다.",
  ]),
  page("doc-02", 3, "안전권고", [
    "가람교통공사는 습윤·강설 조건의 제동 취급 기준을 운전 취급 규정에 반영하고 기관사 교육을 시행할 것. (권고 예시-2024-07-1)",
    "한빛차량정비는 활주 방지 장치의 정기 점검 항목에 응답 시간 측정을 추가할 것. (권고 예시-2024-07-2)",
  ]),

  page("doc-03", 1, "개요", [
    DISCLAIMER,
    "2024년 8월 22일 14시 05분경 가람선 다솜역 구내 7번 분기기에서 열차 1량이 탈선하였다. 이 문서는 조사 진행 중 공개한 중간 결과이다.",
  ]),
  page("doc-03", 2, "중간 조사 결과", [
    "현장 조사에서 7번 분기기 첨단레일 마모가 관찰되었으며, 위원회는 마모를 유력한 원인으로 보고 추가 분석을 진행하고 있다.",
    "분기기 정비 이력 일부가 전산 기록에서 확인되지 않았다.",
  ]),
  page("doc-03", 3, "향후 조사 계획", [
    "체결장치와 궤간 측정 결과를 분석한 뒤 최종 보고서에서 원인과 안전권고를 제시할 예정이다.",
  ]),

  page("doc-04", 1, "개요", [
    DISCLAIMER,
    "2022년 11월 5일 18시 20분경 별빛선 가람역 인근 2번 건널목에서 열차가 차단기 안쪽에 멈춰 있던 화물차와 충돌하였다.",
  ]),
  page("doc-04", 2, "조사 결과 및 원인", [
    "건널목 차단기가 내려간 뒤 화물차가 진입하였으며, 장애물 검지 장치의 경보가 기관사에게 전달되지 않았다.",
    "위원회는 장애물 검지 경보 전송 장치의 고장을 사고의 원인으로 판단하였다.",
  ]),
  page("doc-04", 3, "안전권고", [
    "별빛철도는 건널목 장애물 검지 경보의 전송 상태를 매일 시험하는 절차를 마련할 것. (권고 예시-2023-05-1)",
  ]),

  page("doc-05", 1, "개요", [
    DISCLAIMER,
    "이 보고서는 2024년 11월 공개한 중간 조사 결과(예시-2024-11)에 이은 최종 조사 결과이다.",
  ]),
  page("doc-05", 2, "조사 결과", [
    "7번 분기기 상판 체결장치 볼트 4개가 풀려 있었고, 이로 인해 열차 통과 중 궤간이 기준보다 넓어졌다.",
    "중간 결과에서 관찰된 첨단레일 마모는 허용 한도 이내였다.",
    "체결장치 점검 결과가 정비 이력 시스템에 입력되지 않아 이상을 추적하지 못하였다.",
  ]),
  page("doc-05", 3, "원인", [
    "위원회는 체결장치 볼트 이완에 따른 궤간 확대를 직접 원인으로, 정비 이력 관리 미흡을 기여 요인으로 판단하였다.",
  ]),
  page("doc-05", 4, "안전권고", [
    "가람교통공사는 분기기 체결장치 점검 결과를 정비 이력 시스템에 입력하고 누락 여부를 확인하는 체계를 갖출 것. (권고 예시-2025-09-1)",
    "한빛철도시설단은 분기기 체결장치 점검 항목과 토크 기준을 정비 지침에 명시할 것. (권고 예시-2025-09-2)",
  ]),

  page("doc-06", 1, "개요", [
    DISCLAIMER,
    "2025년 9월 3일 11시 30분경 누리선 하늘역 구내 3번 분기기에서 열차 1량이 탈선하였다.",
  ]),
  page("doc-06", 2, "조사 결과 및 원인", [
    "3번 분기기 전환 장치의 밀착 검지 조정이 기준을 벗어나 첨단레일이 완전히 밀착되지 않았다.",
    "위원회는 전환 장치 조정 불량을 사고의 직접 원인으로 판단하였다.",
  ]),
  page("doc-06", 3, "안전권고", [
    "가람교통공사는 분기기 전환 장치의 밀착 검지 조정 결과를 정비 후 확인하는 절차를 마련할 것. (권고 예시-2026-02-1)",
  ]),
];

// ── 목록·그래프 화면의 규모를 확인하기 위한 생성 자료와 합친 전체 ─────────────

const generated = generateCorpus(DISCLAIMER);

export const SAMPLE_AGENCIES: Agency[] = [...CORE_AGENCIES, ...generated.agencies];
export const SAMPLE_INCIDENTS: Incident[] = [...CORE_INCIDENTS, ...generated.incidents];
export const SAMPLE_DOCUMENTS: SourceDocument[] = [...CORE_DOCUMENTS, ...generated.documents];
export const SAMPLE_PAGES: DocumentPage[] = [...CORE_PAGES, ...generated.pages];
export const SAMPLE_FINDINGS: Finding[] = [...CORE_FINDINGS, ...generated.findings];
export const SAMPLE_RECOMMENDATIONS: Recommendation[] = [...CORE_RECOMMENDATIONS, ...generated.recommendations];

/** 답변에 쓸 수 있는 보고서. 처리에 실패한 보고서는 검색 대상이 아니다. */
function searchableIdsUntil(asOf: string) {
  return SAMPLE_DOCUMENTS
    .filter((document) => document.publishedAt <= asOf && document.processing.status !== "failed")
    .sort((a, b) => a.publishedAt.localeCompare(b.publishedAt))
    .map((document) => document.id);
}

export const LATEST_AS_OF = "2026-03-31";
const EARLIER_AS_OF = "2025-06-30";

/** 자료 기준일. 앞에서부터 오래된 순서다. */
export const SAMPLE_SNAPSHOTS: CorpusSnapshot[] = [
  { id: "s1", label: "2025. 6. 30. 기준", description: "이날까지 공개된 보고서만 사용해 답합니다.", asOf: EARLIER_AS_OF, documentIds: searchableIdsUntil(EARLIER_AS_OF) },
  { id: "s2", label: "최신", description: "수집한 보고서 전체를 사용해 답합니다.", asOf: LATEST_AS_OF, documentIds: searchableIdsUntil(LATEST_AS_OF) },
];

const PARAGRAPH_INDEX = new Map<string, { page: DocumentPage; paragraph: DocumentPage["paragraphs"][number] }>();
for (const item of SAMPLE_PAGES) {
  for (const paragraph of item.paragraphs) PARAGRAPH_INDEX.set(paragraph.id, { page: item, paragraph });
}

export function findParagraph(paragraphId: string) {
  return PARAGRAPH_INDEX.get(paragraphId) ?? null;
}
