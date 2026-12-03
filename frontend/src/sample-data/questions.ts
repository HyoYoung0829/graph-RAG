import type { ExampleQuestion } from "../domain/types.ts";

/** 예시 데이터 모드에서 답변을 보여줄 수 있는 질문. 자유 입력은 이 목록에 대응할 때만 답한다. */
export const SAMPLE_QUESTIONS: ExampleQuestion[] = [
  {
    id: "q-cause",
    text: "가람역 탈선 사고의 원인과 안전권고는?",
    type: "single_incident",
    keywords: ["가람역", "탈선", "원인"],
    purpose: "역 이름이 같은 다른 사건(D)을 섞지 않고 한 사건의 근거만 인용하는지",
  },
  {
    id: "q-agency",
    text: "가람역 탈선 사고에서 권고를 받은 기관이 다른 사고에서 받은 권고는?",
    type: "agency_relation",
    keywords: ["가람역", "기관", "다른"],
    purpose: "사건 → 권고 → 기관 → 다른 권고로 이어지는 근거를 빠짐없이 찾는지",
  },
  {
    id: "q-recur",
    text: "가람교통공사 노선에서 2022년 이후 반복된 사고 유형은?",
    type: "recurrence",
    keywords: ["가람교통공사", "반복"],
    purpose: "보고서 수가 아니라 사건 수로 세는지, 한 사건의 중간·최종 보고서를 중복 집계하지 않는지",
  },
  {
    id: "q-followup",
    text: "다솜역 탈선 사고에 대해 후속 보고서로 새로 확인된 사실은?",
    type: "follow_up",
    keywords: ["다솜역", "후속"],
    purpose: "중간 추정과 최종 결론을 구분하고, 후속 보고서가 없을 때는 확인할 수 없다고 답하는지",
  },
  {
    id: "q-cutoff",
    text: "2024년 말 기준으로 다솜역 탈선 원인에 대해 알 수 있었던 내용은?",
    type: "time_cutoff",
    keywords: ["2024", "다솜역"],
    purpose: "기준일 이후 공개된 보고서를 쓰지 않는지",
  },
  {
    id: "q-impl",
    text: "가람역 탈선 사고의 안전권고는 이행되었나?",
    type: "insufficient",
    keywords: ["가람역", "이행"],
    purpose: "이행 계획 제출을 이행 완료로 바꿔 말하지 않고 보류하는지",
  },
];
