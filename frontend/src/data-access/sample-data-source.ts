import { matchExampleQuestion } from "@/domain/question-match";
import type { AskResult, RetrievalAnswer } from "@/domain/types";
import { SAMPLE_ANSWERS } from "@/sample-data/answers";
import { SAMPLE_DOCUMENTS, SAMPLE_INCIDENTS, SAMPLE_SNAPSHOTS } from "@/sample-data/corpus";
import { SAMPLE_EVALUATION_RUN } from "@/sample-data/evaluation";
import {
  buildKnowledgeGraph,
  getCorpusStats,
  getFacets,
  getIncidentDetail,
  getReportDetail,
  listIncidents,
  listRecommendations,
  listReports,
  recommendationCountsByAgency,
} from "@/sample-data/knowledge-base";
import { SAMPLE_QUESTIONS } from "@/sample-data/questions";

import { DataSourceError, type RagDataSource, type RequestOptions } from "./data-source";

const DELAY_MS = { fast: 120, normal: 450, slow: 2600 } as const;

/** 네트워크 요청처럼 지연·취소·오류를 흉내 낸다. 실제 요청은 보내지 않는다. */
function respond<T>(produce: () => T, options: RequestOptions = {}, baseDelay: number = DELAY_MS.normal): Promise<T> {
  const scenario = options.scenario ?? "normal";
  const delay = scenario === "slow" ? DELAY_MS.slow : baseDelay;

  return new Promise<T>((resolve, reject) => {
    if (options.signal?.aborted) {
      reject(new DOMException("요청을 취소했습니다.", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      if (scenario === "error") {
        reject(new DataSourceError("예시 오류: 응답을 받지 못했습니다. 사이드바의 ‘응답 상황’을 정상으로 바꾸면 다시 불러옵니다."));
        return;
      }
      try {
        resolve(produce());
      } catch (error) {
        reject(error);
      }
    }, delay);
    options.signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new DOMException("요청을 취소했습니다.", "AbortError"));
    }, { once: true });
  });
}

function collectReferences(answers: RetrievalAnswer[]) {
  const incidentIds = new Set<string>();
  const documentIds = new Set<string>();
  for (const answer of answers) {
    for (const claim of answer.claims) claim.incidentIds.forEach((id) => incidentIds.add(id));
    for (const citation of answer.citations) {
      documentIds.add(citation.documentId);
      if (citation.incidentId) incidentIds.add(citation.incidentId);
    }
  }
  return {
    incidents: SAMPLE_INCIDENTS.filter((incident) => incidentIds.has(incident.id)),
    documents: SAMPLE_DOCUMENTS.filter((document) => documentIds.has(document.id)),
  };
}

// 그래프는 한 번만 만든다.
let graphCache: ReturnType<typeof buildKnowledgeGraph> | null = null;

export const sampleDataSource: RagDataSource = {
  kind: "sample",

  listSnapshots: (options) => respond(() => SAMPLE_SNAPSHOTS, options, DELAY_MS.fast),
  listExampleQuestions: (options) => respond(() => SAMPLE_QUESTIONS, options, DELAY_MS.fast),

  ask({ text, snapshotId }, options) {
    return respond(() => {
      const question = matchExampleQuestion(text, SAMPLE_QUESTIONS);
      if (!question) return { status: "out_of_scope" as const, text };
      const answers = SAMPLE_ANSWERS[question.id]?.[snapshotId];
      if (!answers) throw new DataSourceError(`이 기준일(${snapshotId})의 예시 답변이 없습니다.`);
      const result: AskResult = {
        question,
        snapshotId,
        answers,
        ...collectReferences([answers.baseline, answers.graphrag]),
      };
      return { status: "answered" as const, result };
    }, options);
  },

  getCorpusStats: (options) => respond(getCorpusStats, options, DELAY_MS.fast),
  getFacets: (options) => respond(getFacets, options, DELAY_MS.fast),
  listIncidents: (query, options) => respond(() => listIncidents(query), options, 220),
  getIncident: (id, options) => respond(() => getIncidentDetail(id), options, 220),
  listRecommendations: (query, options) => respond(() => listRecommendations(query), options, 220),
  getRecommendationCountsByAgency: (options) => respond(recommendationCountsByAgency, options, DELAY_MS.fast),
  listReports: (query, options) => respond(() => listReports(query), options, 220),
  getReport: (id, options) => respond(() => getReportDetail(id), options, 220),
  getKnowledgeGraph: (options) => respond(() => (graphCache ??= buildKnowledgeGraph()), options, 300),

  getEvaluationRun: (options) => respond(() => SAMPLE_EVALUATION_RUN, options, 300),
};
