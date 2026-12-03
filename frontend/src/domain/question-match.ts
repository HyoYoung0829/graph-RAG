import type { ExampleQuestion } from "./types.ts";

export function normalizeQuestion(text: string) {
  return text.replace(/[\s?？.!,·"'“”‘’]/g, "").toLowerCase();
}

/**
 * 자유 입력을 예시 질문에 대응시킨다. 실제 답변 생성이 없으므로
 * 예시 질문 문장과 같거나 핵심어를 모두 포함할 때만 대응한다.
 */
export function matchExampleQuestion(text: string, questions: ExampleQuestion[]): ExampleQuestion | null {
  const normalized = normalizeQuestion(text);
  if (!normalized) return null;

  const exact = questions.find((question) => normalizeQuestion(question.text) === normalized);
  if (exact) return exact;

  const candidates = questions
    .filter((question) => question.keywords.every((keyword) => normalized.includes(normalizeQuestion(keyword))))
    .sort((a, b) => b.keywords.length - a.keywords.length);
  return candidates[0] ?? null;
}
