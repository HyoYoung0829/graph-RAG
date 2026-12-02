/**
 * 목록·검색·그래프 화면이 수백 건 규모에서도 동작하는지 확인하기 위한 생성 자료.
 *
 * 같은 시드로 항상 같은 결과를 만든다. 노선·역·기관 이름은 모두 지어낸 것이고,
 * 예시 질문이 다루는 핵심 자료(가람선·누리선·별빛선, 가람교통공사 등)와 겹치지 않게 했다.
 */
import type { Agency, DocumentPage, Finding, Incident, Recommendation, SourceDocument } from "../domain/types.ts";

const SEED = 20260331;
const INCIDENT_COUNT = 124;
const LATEST = "2026-03-31";

function createRandom(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Random = () => number;
const pick = <T,>(random: Random, items: readonly T[]) => items[Math.floor(random() * items.length)];
const between = (random: Random, min: number, max: number) => min + Math.floor(random() * (max - min + 1));

function addDays(date: string, days: number) {
  const value = new Date(`${date}T00:00:00Z`);
  value.setUTCDate(value.getUTCDate() + days);
  return value.toISOString().slice(0, 10);
}

const OPERATORS = [
  { id: "ag-maru", name: "마루철도", lines: ["마루선", "이음선"], weight: 3 },
  { id: "ag-solbit", name: "솔빛도시철도공사", lines: ["솔빛선", "새온선"], weight: 3 },
  { id: "ag-daon", name: "다온교통", lines: ["다온선"], weight: 2 },
  { id: "ag-hangyeol", name: "한결철도운영", lines: ["한결선", "길벗선"], weight: 2 },
  { id: "ag-pureum", name: "푸름광역철도", lines: ["푸름선"], weight: 1 },
];

const SUPPORT_AGENCIES: Agency[] = [
  { id: "ag-jungang-track", name: "중앙궤도관리원", kind: "facility" },
  { id: "ag-onsae-facility", name: "온새시설공단", kind: "facility" },
  { id: "ag-ongyeol-rolling", name: "온결차량정비", kind: "rolling_stock" },
  { id: "ag-daol-safety", name: "다올철도안전원", kind: "regulator" },
];

const STATIONS = [
  "새벽역", "은하역", "구름역", "바람역", "노을역", "여울역", "이슬역", "단비역", "미리내역", "가온역", "한울역", "아라역",
  "소담역", "해솔역", "별하역", "윤슬역", "나래역", "라온역", "도담역", "하랑역", "그루역", "다빈역", "보람역", "온새미역",
];

type RecommendationTemplate = { kind: Agency["kind"]; text: string };
type Category = {
  name: string;
  short: string;
  weight: number;
  event: string;
  /** [명사구, 문장] */
  causes: [string, string][];
  contributing: [string, string][];
  recommendations: RecommendationTemplate[];
};

const CATEGORIES: Category[] = [
  {
    name: "본선 탈선", short: "탈선", weight: 3, event: "운행 중이던 열차 1량이 본선에서 탈선하였다.",
    causes: [["레일 연결부 침하에 따른 궤도 틀림", "레일 연결부가 침하하여 궤도 틀림이 생겼다"], ["차륜 플랜지 마모 한도 초과", "차륜 플랜지 마모가 한도를 넘었다"], ["선로 작업 후 레일 체결 상태 미확인", "선로 작업 후 레일 체결 상태를 확인하지 않았다"]],
    contributing: [["궤도 검측 주기 초과", "궤도 검측 주기를 넘겼다"], ["정비 기록과 현장 상태 불일치", "정비 기록과 현장 상태가 일치하지 않았다"], ["야간 작업 종료 확인 절차 생략", "야간 작업 종료 확인 절차가 생략되었다"]],
    recommendations: [
      { kind: "facility", text: "궤도 검측 결과에 따라 보수 우선순위를 정하는 기준을 마련할 것" },
      { kind: "rolling_stock", text: "차륜 플랜지 마모 측정 주기를 단축할 것" },
      { kind: "operator", text: "선로 작업 후 운행 재개 전 확인 절차를 개선할 것" },
    ],
  },
  {
    name: "분기기 탈선", short: "분기기 탈선", weight: 2, event: "열차가 분기기를 통과하던 중 1량이 탈선하였다.",
    causes: [["분기기 텅레일 밀착 불량", "분기기 텅레일이 완전히 밀착되지 않았다"], ["분기기 크로싱부 마모 한도 초과", "분기기 크로싱부 마모가 한도를 넘었다"]],
    contributing: [["정밀 점검 결과의 정비 계획 미반영", "분기기 정밀 점검 결과가 정비 계획에 반영되지 않았다"], ["전환기 조정 이력 미기록", "전환기 조정 이력이 기록되지 않았다"]],
    recommendations: [
      { kind: "facility", text: "분기기 정밀 점검 결과를 정비 계획에 반영하는 절차를 마련할 것" },
      { kind: "operator", text: "분기기 전환 후 밀착 상태 확인 절차를 마련할 것" },
    ],
  },
  {
    name: "건널목 충돌", short: "건널목 충돌", weight: 3, event: "열차가 건널목에 진입한 차량과 충돌하였다.",
    causes: [["차단기 하강 후 차량 진입", "차단기가 내려간 뒤 차량이 건널목에 진입하였다"], ["건널목 경보 시간 부족", "건널목 경보 시간이 짧아 차량이 빠져나가지 못했다"]],
    contributing: [["건널목 감시 영상 미확인", "건널목 감시 영상을 실시간으로 확인하지 않았다"], ["도로 측 안내 표지 부족", "도로 측 안내 표지가 부족했다"]],
    recommendations: [
      { kind: "operator", text: "건널목 장애물 검지 경보 시험 주기를 단축할 것" },
      { kind: "regulator", text: "건널목 경보 시간 기준을 재검토할 것" },
      { kind: "facility", text: "건널목 주변 도로 안내 표지를 정비할 것" },
    ],
  },
  {
    name: "장애물 충돌", short: "장애물 충돌", weight: 2, event: "열차가 선로 위 장애물과 충돌하였다.",
    causes: [["선로 내 낙하물 미발견", "선로 내 낙하물을 발견하지 못했다"], ["작업 차량의 유치선 이탈", "작업 차량이 유치선을 벗어나 본선에 들어섰다"]],
    contributing: [["선로 순회 점검 간격 과다", "선로 순회 점검 간격이 길었다"], ["작업 차량 유치 시 제동 확인 절차 부재", "작업 차량 유치 시 제동 확인 절차가 없었다"]],
    recommendations: [
      { kind: "operator", text: "작업 차량 유치 시 제동 상태를 확인하는 절차를 마련할 것" },
      { kind: "facility", text: "낙하물 위험 구간의 순회 점검 간격을 줄일 것" },
    ],
  },
  {
    name: "차량 화재", short: "차량 화재", weight: 2, event: "운행 중이던 열차의 하부에서 연기가 발생하였다.",
    causes: [["견인 전동기 과열", "견인 전동기가 과열되었다"], ["배선 피복 손상에 따른 단락", "배선 피복이 손상되어 단락이 생겼다"]],
    contributing: [["열화상 점검 항목 부재", "열화상 점검 항목이 없었다"], ["화재 감지기 경보 지연", "화재 감지기 경보가 늦게 전달되었다"]],
    recommendations: [
      { kind: "rolling_stock", text: "견인 전동기 온도 감시 항목을 정기 점검에 추가할 것" },
      { kind: "operator", text: "차량 화재 시 승객 대피 안내 절차를 보완할 것" },
    ],
  },
  {
    name: "출입문 끼임", short: "출입문 끼임", weight: 2, event: "승객이 출입문에 끼인 상태로 열차가 출발하였다.",
    causes: [["출입문 장애물 감지 감도 저하", "출입문 장애물 감지 감도가 떨어져 있었다"]],
    contributing: [["혼잡 시간대 승강장 감시 인력 부족", "혼잡 시간대 승강장 감시 인력이 부족했다"], ["출입문 감지 장치 점검 기준 모호", "출입문 감지 장치 점검 기준이 모호했다"]],
    recommendations: [
      { kind: "rolling_stock", text: "출입문 장애물 감지 장치의 감도 점검 기준을 정할 것" },
      { kind: "operator", text: "혼잡 시간대 승강장 안전요원 배치 기준을 마련할 것" },
    ],
  },
  {
    name: "신호 장애", short: "신호 장애", weight: 2, event: "신호가 잘못 현시되어 열차가 비상 정차하였다.",
    causes: [["궤도회로 단락 불량에 따른 신호 오현시", "궤도회로 단락 불량으로 신호가 잘못 현시되었다"], ["연동장치 설정 변경 오류", "연동장치 설정 변경에 오류가 있었다"]],
    contributing: [["설정 변경 후 시험 절차 생략", "설정 변경 후 시험 절차가 생략되었다"], ["신호 장애 시 운전 취급 교육 부족", "신호 장애 시 운전 취급 교육이 부족했다"]],
    recommendations: [
      { kind: "facility", text: "연동장치 설정 변경 시 이중 확인 절차를 마련할 것" },
      { kind: "operator", text: "신호 장애 상황의 운전 취급 교육을 시행할 것" },
    ],
  },
  {
    name: "정지위치 초과", short: "정지위치 초과", weight: 2, event: "열차가 승강장 정지위치를 지나 정차하였다.",
    causes: [["낙엽·강우에 따른 레일 점착력 저하", "낙엽과 강우로 레일 점착력이 떨어졌다"], ["정위치 정차 장치 보정 오류", "정위치 정차 장치 보정에 오류가 있었다"]],
    contributing: [["저점착 구간 정보 미공유", "저점착 구간 정보가 기관사에게 공유되지 않았다"]],
    recommendations: [
      { kind: "operator", text: "저점착 구간의 운전 취급 기준을 마련할 것" },
      { kind: "rolling_stock", text: "정위치 정차 장치 보정 주기를 정할 것" },
    ],
  },
];

function weighted<T extends { weight: number }>(random: Random, items: T[]) {
  const total = items.reduce((sum, item) => sum + item.weight, 0);
  let roll = random() * total;
  for (const item of items) {
    roll -= item.weight;
    if (roll < 0) return item;
  }
  return items[items.length - 1];
}

function koreanDateTime(date: string, random: Random) {
  const [year, month, day] = date.split("-").map(Number);
  return `${year}년 ${month}월 ${day}일 ${String(between(random, 5, 23)).padStart(2, "0")}시 ${String(between(random, 0, 59)).padStart(2, "0")}분경`;
}

export function generateCorpus(disclaimer: string) {
  const random = createRandom(SEED);
  const agencies: Agency[] = [...OPERATORS.map(({ id, name }) => ({ id, name, kind: "operator" as const })), ...SUPPORT_AGENCIES];
  const incidents: Incident[] = [];
  const documents: SourceDocument[] = [];
  const pages: DocumentPage[] = [];
  const findings: Finding[] = [];
  const recommendations: Recommendation[] = [];
  const incidentNumber = new Map<string, number>();
  const reportNumber = new Map<string, number>();
  let failedCount = 0;

  const nextIncidentCode = (year: string) => {
    const value = (incidentNumber.get(year) ?? 100) + 1;
    incidentNumber.set(year, value);
    return `INC-${year}-${value}`;
  };
  const nextReportNumber = (year: string) => {
    const value = (reportNumber.get(year) ?? 20) + 1;
    reportNumber.set(year, value);
    return `예시-${year}-${value}`;
  };

  for (let index = 0; index < INCIDENT_COUNT; index += 1) {
    const category = weighted(random, CATEGORIES);
    const operator = weighted(random, OPERATORS);
    const line = pick(random, operator.lines);
    const station = pick(random, STATIONS);
    const occurredAt = addDays("2019-01-01", between(random, 0, 2580));
    const finalAt = addDays(occurredAt, between(random, 240, 480));
    const interimAt = addDays(occurredAt, between(random, 90, 150));
    const hasFinal = finalAt <= LATEST;
    const hasInterim = interimAt <= LATEST && (!hasFinal || random() < 0.3);
    if (!hasFinal && !hasInterim) continue;

    const incidentId = `inc-g${String(index + 1).padStart(3, "0")}`;
    const year = occurredAt.slice(0, 4);
    const [causeNoun, causeSentence] = pick(random, category.causes);
    const contributing = category.contributing.filter(() => random() < 0.6);
    incidents.push({
      id: incidentId,
      code: nextIncidentCode(year),
      title: `${line} ${station} ${category.short}`,
      occurredAt,
      line,
      station,
      category: category.name,
      operatorId: operator.id,
      summary: `${station} 부근에서 ${category.event}`,
    });

    const makeDocument = (kind: SourceDocument["kind"], publishedAt: string, paragraphs: { heading: string; texts: string[] }[]) => {
      const id = `doc-g${String(documents.length + 1).padStart(3, "0")}`;
      const isRecent = publishedAt > addDays(LATEST, -20);
      const failed = !isRecent && failedCount < 3 && random() < 0.03;
      if (failed) failedCount += 1;
      const status: SourceDocument["processing"]["status"] = failed ? "failed" : isRecent ? "graph_pending" : "indexed";
      const document: SourceDocument = {
        id,
        title: `${station} ${category.short} ${kind === "interim_report" ? "중간 조사 결과" : "조사보고서"}`,
        reportNumber: nextReportNumber(publishedAt.slice(0, 4)),
        kind,
        publishedAt,
        incidentIds: [incidentId],
        pageCount: paragraphs.length,
        originUrl: null,
        processing: {
          status,
          chunkCount: failed ? 0 : paragraphs.reduce((sum, item) => sum + item.texts.length, 0),
          entityCount: 0,
          ingestedAt: addDays(publishedAt, between(random, 1, 4)),
          ...(failed ? { error: "표 영역에서 텍스트를 추출하지 못했습니다." } : {}),
        },
      };
      paragraphs.forEach((item, pageIndex) => {
        pages.push({
          documentId: id,
          page: pageIndex + 1,
          heading: item.heading,
          paragraphs: item.texts.map((text, paragraphIndex) => ({ id: `${id}-p${pageIndex + 1}-${paragraphIndex + 1}`, text })),
        });
      });
      documents.push(document);
      return document;
    };

    const overview = `${koreanDateTime(occurredAt, random)} ${line} ${station} 부근에서 ${category.event}`;

    if (hasInterim) {
      const interim = makeDocument("interim_report", interimAt, [
        { heading: "개요", texts: [disclaimer, `${overview} 이 문서는 조사 진행 중 공개한 중간 결과이다.`] },
        { heading: "중간 조사 결과", texts: [`현장 조사에서 ${causeNoun} 정황이 관찰되었으며, 위원회는 이를 유력한 원인으로 보고 추가 분석을 진행하고 있다.`] },
        { heading: "향후 조사 계획", texts: ["관련 장치의 시험 결과를 분석한 뒤 최종 보고서에서 원인과 안전권고를 제시할 예정이다."] },
      ]);
      if (interim.processing.status === "indexed") {
        findings.push({
          id: `f-${interim.id}-1`, incidentId, reportId: interim.id, kind: "observation",
          text: `${causeNoun} 정황 (유력 원인으로 추가 분석 중)`, paragraphId: `${interim.id}-p2-1`, superseded: hasFinal,
        });
        interim.processing.entityCount = 1;
      }
    }

    if (hasFinal) {
      const recommendationTemplates = category.recommendations.filter(() => random() < 0.7);
      if (recommendationTemplates.length === 0) recommendationTemplates.push(category.recommendations[0]);
      const agencyFor = (kind: Agency["kind"]) =>
        kind === "operator" ? operator.id : pick(random, SUPPORT_AGENCIES.filter((agency) => agency.kind === kind)).id;
      const recommendationAgencies = recommendationTemplates.map((template) => agencyFor(template.kind));
      const agencyName = (id: string) => agencies.find((agency) => agency.id === id)?.name ?? id;
      const report = makeDocument("final_report", finalAt, [
        { heading: "개요", texts: [disclaimer, overview] },
        { heading: "조사 결과", texts: [`${causeSentence}.`, ...contributing.map(([, sentence]) => `${sentence}.`)] },
        { heading: "원인", texts: [`위원회는 ${causeNoun}을(를) 사고의 직접 원인으로 판단하였다.`] },
        {
          heading: "안전권고",
          texts: recommendationTemplates.map((template, recIndex) => `${agencyName(recommendationAgencies[recIndex])}은(는) ${template.text}.`),
        },
      ]);
      if (report.processing.status === "indexed") {
        findings.push({
          id: `f-${report.id}-c`, incidentId, reportId: report.id, kind: "direct_cause",
          text: causeNoun, paragraphId: `${report.id}-p3-1`, superseded: false,
        });
        contributing.forEach(([noun], contributingIndex) => {
          findings.push({
            id: `f-${report.id}-k${contributingIndex + 1}`, incidentId, reportId: report.id, kind: "contributing",
            text: noun, paragraphId: `${report.id}-p2-${contributingIndex + 2}`, superseded: false,
          });
        });
        recommendationTemplates.forEach((template, recIndex) => {
          recommendations.push({
            id: `r-${report.id}-${recIndex + 1}`,
            code: `${report.reportNumber}-${recIndex + 1}`,
            incidentId,
            reportId: report.id,
            agencyId: recommendationAgencies[recIndex],
            text: template.text.replace(/ 것$/, ""),
            issuedAt: finalAt,
            implementation: random() < 0.22 ? "plan_submitted" : "no_record",
            paragraphId: `${report.id}-p4-${recIndex + 1}`,
          });
        });
        report.processing.entityCount = 1 + contributing.length + recommendationTemplates.length;
      }
    }
  }

  return { agencies, incidents, documents, pages, findings, recommendations };
}
