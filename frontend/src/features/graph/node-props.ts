/** 그래프 상세 칸에 보일 노드 속성: 한국어 이름, 보이는 순서, 숨길 칸. */

type PropValue = string | number | boolean | null | undefined;

/** 보이는 순서대로. 여기 없는 칸은 원래 이름으로 맨 뒤에 보인다. */
export const PROP_NAME: Record<string, string> = {
  number: "번호",
  kind: "종류",
  urgent: "긴급",
  types: "원인 유형",
  equipment: "설비",
  page: "쪽",
  title: "제목",
  report_no: "보고서 번호",
  report_kind: "보고서 종류",
  accident_type: "사고 종류",
  accident_date: "발생일",
  accident_date_source: "발생일 근거",
  published_date: "공개일",
  published_basis: "공개일 근거",
  first_published: "첫 공개일",
  has_final: "최종 보고서",
  freight: "화물열차",
  line: "노선",
  places: "장소",
  operator: "운영기관",
  role: "역할",
  train_no: "열차 번호",
  train_type: "열차 종류",
  model: "형식",
  formation: "편성",
  doc_no: "문서 번호",
  date: "날짜",
  org: "기관",
  hq: "본부",
  verdict: "판정",
  scope: "범위",
  source: "출처",
  name: "이름",
};

/** 내부 ID·추출 기록·화면용 요약·본문(제목 아래 따로 보임)은 칸으로 보이지 않는다. */
const HIDDEN = new Set([
  "incident_id", "report_id", "cause_id", "rec_id", "line_id", "vehicle_id", "doc_id", "person_key", "unit_key",
  "extractor", "short_name", "short_name_version", "text", "parts", "report_no_raw", "file",
]);

export function formatProp(key: string, value: PropValue): string {
  if (typeof value === "boolean") return value ? "예" : "아니요";
  if (key === "page" && value !== null && value !== undefined) return `p.${value}`;
  return String(value);
}

/** 상세 칸에 보일 [이름, 값] 목록. 빈 값과 제목(노드 이름)과 같은 값은 뺀다. */
export function visibleProps(props: Record<string, PropValue>, nodeName: string): [string, string][] {
  const order = Object.keys(PROP_NAME);
  return Object.entries(props)
    .filter(([key, value]) => !HIDDEN.has(key) && value !== null && value !== undefined && value !== "" && value !== nodeName)
    .sort(([a], [b]) => (order.indexOf(a) + 1 || order.length + 1) - (order.indexOf(b) + 1 || order.length + 1))
    .map(([key, value]) => [PROP_NAME[key] ?? key, formatProp(key, value)]);
}

/** 캔버스 글자: 그래도 길면 말줄임. */
export function canvasLabel(name: string, max = 34): string {
  return name.length > max ? `${name.slice(0, max - 1)}…` : name;
}
