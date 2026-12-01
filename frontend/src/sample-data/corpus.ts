/**
 * 화면 시연용 가상 자료.
 *
 * 노선·역·기관·사건·보고서 번호는 모두 지어낸 것이며 실제 철도사고나 조사 결과와 관계가 없다.
 * 실제 표본 조사(docs/research/)가 끝나면 이 파일이 아니라 API 응답으로 대체한다.
 */
import type { Agency, CorpusSnapshot, DocumentPage, Incident, SourceDocument } from "../domain/types.ts";

const DISCLAIMER = "이 문서는 화면 시연을 위해 작성한 가상의 예시이며 실제 사고·기관·조사 결과와 관계가 없다.";

export const SAMPLE_AGENCIES: Agency[] = [
  { id: "ag-garam", name: "가람교통공사" },
  { id: "ag-hanbit-facility", name: "한빛철도시설단" },
  { id: "ag-hanbit-rolling", name: "한빛차량정비" },
  { id: "ag-byeolbit", name: "별빛철도" },
];

export const SAMPLE_INCIDENTS: Incident[] = [
  { id: "inc-a", marker: "A", title: "가람선 가람역 구내 탈선", occurredAt: "2023-03-14", line: "가람선", station: "가람역", category: "분기기 탈선" },
  { id: "inc-b", marker: "B", title: "누리선 누리역 정지위치 초과", occurredAt: "2024-01-09", line: "누리선", station: "누리역", category: "정지위치 초과" },
  { id: "inc-c", marker: "C", title: "가람선 다솜역 분기기 탈선", occurredAt: "2024-08-22", line: "가람선", station: "다솜역", category: "분기기 탈선" },
  { id: "inc-d", marker: "D", title: "별빛선 가람역 건널목 충돌", occurredAt: "2022-11-05", line: "별빛선", station: "가람역", category: "건널목 충돌" },
  { id: "inc-e", marker: "E", title: "누리선 하늘역 분기기 탈선", occurredAt: "2025-09-03", line: "누리선", station: "하늘역", category: "분기기 탈선" },
];

export const SAMPLE_DOCUMENTS: SourceDocument[] = [
  { id: "doc-01", title: "가람역 구내 열차 탈선 조사보고서", reportNumber: "예시-2024-01", kind: "final_report", publishedAt: "2024-02-20", incidentIds: ["inc-a"], pageCount: 4, originUrl: null },
  { id: "doc-02", title: "누리역 정지위치 초과 조사보고서", reportNumber: "예시-2024-07", kind: "final_report", publishedAt: "2024-11-15", incidentIds: ["inc-b"], pageCount: 3, originUrl: null },
  { id: "doc-03", title: "다솜역 분기기 탈선 중간 조사 결과", reportNumber: "예시-2024-11", kind: "interim_report", publishedAt: "2024-11-28", incidentIds: ["inc-c"], pageCount: 3, originUrl: null },
  { id: "doc-04", title: "가람역 건널목 충돌 조사보고서", reportNumber: "예시-2023-05", kind: "final_report", publishedAt: "2023-09-12", incidentIds: ["inc-d"], pageCount: 3, originUrl: null },
  { id: "doc-05", title: "다솜역 분기기 탈선 조사보고서(최종)", reportNumber: "예시-2025-09", kind: "final_report", publishedAt: "2025-12-10", incidentIds: ["inc-c"], pageCount: 4, originUrl: null },
  { id: "doc-06", title: "하늘역 분기기 탈선 조사보고서", reportNumber: "예시-2026-02", kind: "final_report", publishedAt: "2026-02-27", incidentIds: ["inc-e"], pageCount: 3, originUrl: null },
];

export const SAMPLE_SNAPSHOTS: CorpusSnapshot[] = [
  {
    id: "s1",
    label: "1차 수집",
    description: "2025년 6월 말까지 공개된 보고서 4건",
    asOf: "2025-06-30",
    documentIds: ["doc-04", "doc-01", "doc-02", "doc-03"],
  },
  {
    id: "s2",
    label: "후속 보고서 추가",
    description: "다솜역 최종 보고서와 하늘역 보고서를 더한 6건",
    asOf: "2026-03-31",
    documentIds: ["doc-04", "doc-01", "doc-02", "doc-03", "doc-05", "doc-06"],
  },
];

function page(documentId: string, pageNumber: number, heading: string, paragraphs: string[]): DocumentPage {
  return {
    documentId,
    page: pageNumber,
    heading,
    paragraphs: paragraphs.map((text, index) => ({ id: `${documentId}-p${pageNumber}-${index + 1}`, text })),
  };
}

export const SAMPLE_PAGES: DocumentPage[] = [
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

export function findParagraph(paragraphId: string) {
  for (const item of SAMPLE_PAGES) {
    const paragraph = item.paragraphs.find((candidate) => candidate.id === paragraphId);
    if (paragraph) return { page: item, paragraph };
  }
  return null;
}
