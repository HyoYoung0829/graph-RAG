import { matchExampleQuestion } from "@/domain/question-match";
import type { AskResult, RetrievalAnswer } from "@/domain/types";
import { SAMPLE_ANSWERS } from "@/sample-data/answers";
import { SAMPLE_AGENCIES, SAMPLE_DOCUMENTS, SAMPLE_INCIDENTS, SAMPLE_PAGES, SAMPLE_SNAPSHOTS } from "@/sample-data/corpus";
import { SAMPLE_EVALUATION_RUN } from "@/sample-data/evaluation";
import { SAMPLE_QUESTIONS } from "@/sample-data/questions";

import { DataSourceError, type RagDataSource, type RequestOptions } from "./data-source";

const DELAY_MS = { normal: 450, slow: 2600 } as const;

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
        reject(new DataSourceError("예시 오류: 응답을 받지 못했습니다. (상단 ‘응답 상황’에서 정상으로 바꿀 수 있습니다.)"));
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

export const sampleDataSource: RagDataSource = {
  kind: "sample",

  getCorpusOverview(options) {
    return respond(() => ({
      snapshots: SAMPLE_SNAPSHOTS,
      documents: SAMPLE_DOCUMENTS,
      incidents: SAMPLE_INCIDENTS,
      agencies: SAMPLE_AGENCIES,
    }), options, 200);
  },

  listExampleQuestions(options) {
    return respond(() => SAMPLE_QUESTIONS, options, 150);
  },

  ask({ text, snapshotId }, options) {
    return respond(() => {
      const question = matchExampleQuestion(text, SAMPLE_QUESTIONS);
      if (!question) return { status: "out_of_scope" as const, text };
      const answers = SAMPLE_ANSWERS[question.id]?.[snapshotId];
      if (!answers) throw new DataSourceError(`이 시점(${snapshotId})의 예시 답변이 없습니다.`);
      const result: AskResult = {
        question,
        snapshotId,
        answers,
        ...collectReferences([answers.baseline, answers.graphrag]),
      };
      return { status: "answered" as const, result };
    }, options);
  },

  getDocument(documentId, options) {
    return respond(() => {
      const document = SAMPLE_DOCUMENTS.find((item) => item.id === documentId);
      if (!document) return null;
      return {
        document,
        pages: SAMPLE_PAGES.filter((item) => item.documentId === documentId).sort((a, b) => a.page - b.page),
        incidents: SAMPLE_INCIDENTS.filter((incident) => document.incidentIds.includes(incident.id)),
      };
    }, options, 200);
  },

  getEvaluationRun(options) {
    return respond(() => SAMPLE_EVALUATION_RUN, options, 300);
  },
};
