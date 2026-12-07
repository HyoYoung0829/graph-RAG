/**
 * 화면에 쓰는 이름표. 값(키)은 백엔드가 주는 값을 그대로 쓰고, 여기서는 사람이 읽을 이름만 붙인다.
 * 백엔드 값이 한국어인 것(사고 종류, 이행 상태, 원인 종류 등)은 따로 이름을 붙이지 않는다.
 */
import type { BadgeTone } from "@/components/ui/badge";

import type { NodeLabel, RecStatus } from "../api/client.ts";

/** 그래프 노드 라벨(백엔드 NodeLabel)의 한국어 이름. */
export const NODE_LABEL_NAME: Record<NodeLabel, string> = {
  Incident: "사고",
  Report: "보고서",
  Cause: "원인",
  Recommendation: "안전권고",
  Organization: "기관",
  Place: "장소",
  Line: "노선",
  Vehicle: "차량",
  VehicleClass: "차량 계열",
  CauseType: "원인 유형",
  InternalDoc: "사내 문서",
  Person: "사람",
  Unit: "부서",
};

export const NODE_LABEL_ORDER: NodeLabel[] = [
  "Incident", "Report", "Cause", "Recommendation", "Organization", "Place", "Line",
  "Vehicle", "VehicleClass", "CauseType", "InternalDoc", "Person", "Unit",
];

/**
 * 그래프 노드 색. 자주 보는 넷(사고·안전권고·기관·원인)은 구분이 잘 되는 색을 쓰고, 나머지는 옅은 색으로 둔다.
 * 색만으로 구분하지 않도록 항상 범례와 라벨 이름을 함께 쓴다.
 */
export const NODE_COLOR: Record<NodeLabel, string> = {
  Incident: "#2a78d6",
  Recommendation: "#eb6834",
  Organization: "#1baf7a",
  Cause: "#9b59b6",
  Report: "#8e8e99",
  Place: "#c9a227",
  Line: "#b58a1b",
  Vehicle: "#7aa6c2",
  VehicleClass: "#5c8aa8",
  CauseType: "#c39bd3",
  InternalDoc: "#e59866",
  Person: "#a3a3ad",
  Unit: "#bfbfc7",
};

export const NODE_LABEL_DESCRIPTION: Record<NodeLabel, string> = {
  Incident: "조사 대상이 된 철도사고. 보고서 여러 건을 한 사고로 묶었다",
  Report: "사고를 다룬 조사보고서(중간·최종)",
  Cause: "보고서가 밝힌 주원인·기여요인",
  Recommendation: "보고서가 기관에 요구한 개선 사항",
  Organization: "운영 기관과 권고를 받은 기관(지금 이름으로 맞춤)",
  Place: "사고 장소(역, 구간)",
  Line: "노선",
  Vehicle: "사고에 관련된 열차·차량",
  VehicleClass: "차량 계열",
  CauseType: "원인 유형(정해진 9개)",
  InternalDoc: "사내 문서(합성 자료): 이행 계획, 규정, 작업 일지, 점검표 등",
  Person: "사내 담당자(합성 자료)",
  Unit: "사내 부서·구역(합성 자료)",
};

/** 관계 이름(백엔드 그래프의 관계 타입)의 설명. */
export const RELATION_NAME: Record<string, string> = {
  ABOUT: "보고서 → 사고",
  ISSUED: "보고서 → 권고",
  TO: "권고 → 받은 기관",
  FOUND_CAUSE: "보고서 → 원인",
  ADDRESSES: "권고 → 겨냥한 원인",
  EVIDENCE: "원문 근거",
  OF_TYPE: "원인 → 원인 유형",
  AT: "사고 → 장소",
  ON_LINE: "사고 → 노선",
  INVOLVED: "사고 → 차량",
  OF_CLASS: "차량 → 차량 계열",
  OPERATED_BY: "운영 기관",
  ADDRESSES_REC: "사내 문서 → 권고",
  FOLLOWS: "사내 문서 → 앞 문서",
  BY: "작성자",
  ASSIGNED: "배치",
  COVERS: "담당 구역",
  PART_OF: "소속",
};

export function relationName(type: string) {
  return RELATION_NAME[type] ?? type;
}

/** 검색 가지(백엔드 라우터의 가지 이름)의 이름. */
export const BRANCH_NAME: Record<string, string> = {
  vector: "문서 검색",
  "metapath:causes": "사고의 원인",
  "metapath:recs": "사고의 권고와 기관",
  "metapath:rec_causes": "권고가 겨냥한 원인",
  "metapath:vehicles": "사고의 차량",
  similar: "비슷한 사고",
  aggregate: "조건별 집계",
  recs_t2c: "조건으로 고른 권고의 이행",
  recs_seed: "한 사고의 권고 이행",
  responsible: "담당자·연락처",
};

export function branchName(branch: string) {
  return BRANCH_NAME[branch] ?? branch;
}

/** 이행 상태(백엔드 RecStatus)의 색과 뜻. */
export const REC_STATUS_TONE: Record<RecStatus, BadgeTone> = {
  "후속 문서 범위 확인 필요": "warning",
  "기록 없음": "neutral",
  "계획만 있음": "outline",
  "작업 기록, 점검 전": "info",
  "미흡 판정": "danger",
  "재조치 중": "warning",
  "점검 적합(점검 범위만 확인)": "success",
};

export const REC_STATUS_DESCRIPTION: Record<RecStatus, string> = {
  "후속 문서 범위 확인 필요": "후속 문서가 있으나 이 권고에 적용되는 내용인지 확인되지 않았다",
  "기록 없음": "기준일까지 이 권고를 다룬 사내 문서가 없다",
  "계획만 있음": "이행 계획이나 규정 개정은 있으나 작업 기록은 없다",
  "작업 기록, 점검 전": "작업 기록은 있으나 점검표가 없다",
  "미흡 판정": "가장 최근 점검표가 미흡으로 판정했다",
  "재조치 중": "미흡 판정 뒤 다시 작업한 기록이 있고 재점검 전이다",
  "점검 적합(점검 범위만 확인)": "점검표가 적합으로 판정했다. 점검 범위만 확인한 것으로, 권고 전체의 이행 완료는 아니다",
};

export const REC_STATUSES = Object.keys(REC_STATUS_TONE) as RecStatus[];

export const TIMELINE_KIND_NAME: Record<string, string> = {
  plan: "이행 계획",
  regulation: "규정",
  maintenance: "작업 일지",
  inspection: "점검표",
};

/** 평가 판정(백엔드 Judgement.correct). */
export const CORRECT_NAME: Record<string, string> = { correct: "정답", partial: "부분 정답", wrong: "오답" };
export const CORRECT_TONE: Record<string, BadgeTone> = { correct: "success", partial: "warning", wrong: "danger" };

/** 평가 질문의 분류(answerability). 이름은 backend/app/answer/score.py의 GRADE와 같다. */
export const ANSWERABILITY_NAME: Record<string, string> = { A: "답", B: "일부 답", C: "보류", D: "단정 금지" };

export function answerabilityName(code: string) {
  return `분류 ${code}${ANSWERABILITY_NAME[code] ? ` · ${ANSWERABILITY_NAME[code]}` : ""}`;
}

/** 'YYYY-MM-DD' → '2024. 3. 5.'. 값이 없으면 '날짜 없음'. */
export function formatDate(value: string | null | undefined) {
  if (!value) return "날짜 없음";
  const [year, month, day] = value.split("-");
  if (!month) return year;
  return day ? `${year}. ${Number(month)}. ${Number(day)}.` : `${year}. ${Number(month)}.`;
}

export function formatSeconds(seconds: number) {
  return seconds >= 60 ? `${Math.floor(seconds / 60)}분 ${Math.round(seconds % 60)}초` : `${seconds.toFixed(1)}초`;
}

/** 쪽 범위 표시. */
export function formatPages(start: number | null | undefined, end: number | null | undefined) {
  if (start == null) return "쪽 정보 없음";
  return end != null && end !== start ? `${start}~${end}쪽` : `${start}쪽`;
}

/** 오늘 날짜(YYYY-MM-DD, 사용자 시간대). 질문 기준일의 기본값이다. */
export function today() {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

const SHARED_PREFIX: Record<string, string> = {
  place: "장소",
  line: "노선",
  class: "차량 계열",
  cause_type: "원인 유형",
  type: "사고 종류",
};

/** 비슷한 사고가 공유하는 속성(백엔드 similar의 'cause_type:선로' 같은 값)을 읽기 쉽게. */
export function sharedName(feature: string) {
  if (feature === "freight") return "화물";
  const at = feature.indexOf(":");
  if (at < 0) return feature;
  const prefix = SHARED_PREFIX[feature.slice(0, at)];
  return prefix ? `${prefix} ${feature.slice(at + 1)}` : feature;
}

/** 기준일이 오늘보다 앞인가. 과거 시점 질문은 그날까지 공개된 자료만 쓴다. */
export function isPastAsOf(asOf: string | null | undefined) {
  return Boolean(asOf) && asOf! < today();
}

/** 기준일을 사람이 읽는 말로: 오늘이면 "오늘 기준", 아니면 "2025. 11. 6. 시점". */
export function asOfLabel(asOf: string | null | undefined) {
  if (!asOf) return "기준일 없음";
  return asOf === today() ? "오늘 기준" : `${formatDate(asOf)} 시점`;
}
