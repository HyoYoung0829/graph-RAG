// 평가 탭의 계산. 화면 없이 테스트할 수 있게 컴포넌트와 나눈다.

type Judgement = { correct: "correct" | "partial" | "wrong"; fatal: string[]; note: string; score: number };
type CaseLike = { method: string; question_id: string; question: string; answerability: string; split?: string | null; judgement: Judgement | null };
type SummaryLike = { method: string; score: number; judged: number; fatal: number };

/** 같은 답도 판정 회차에 따라 이만큼 흔들린다(docs/ROADMAP.md 8단계 기록). */
export const JUDGE_NOISE = 1.5;

/** 칸 하나의 판정. 치명 오류가 있으면 정답 여부와 관계없이 치명으로 본다. */
export type Verdict = "correct" | "partial" | "wrong" | "fatal" | "none";

export const VERDICTS: Exclude<Verdict, "none">[] = ["correct", "partial", "wrong", "fatal"];

export function verdictOf(item: { judgement: Judgement | null }): Verdict {
  const j = item.judgement;
  if (!j) return "none";
  if (j.fatal.length > 0) return "fatal";
  return j.correct;
}

/** 질문 ID 앞부분(s1-3 → s1, mh-04 → mh). 형식이 다르면 '기타'. */
export function scenarioOf(questionId: string) {
  const m = /^(s\d+)-/.exec(questionId) ?? /^[nxf]?(mh|gl|ag|cn)-/.exec(questionId);
  return m?.[1] ?? "기타";
}

/** 방식 이름을 처음 보는 사람이 읽는 말로. 결과 파일의 이름(vector 등)은 작은 글씨로 함께 보인다. */
export const METHOD_NAME: Record<string, string> = {
  vector: "일반 RAG",
  graph_auto: "그래프 RAG",
  graph_before: "그래프 RAG (튜닝 전)",
  graph_tuned: "그래프 RAG (튜닝 후)",
  graph_manual: "그래프 RAG (사람이 경로 지정)",
  bm25: "낱말 검색",
  rrf: "낱말+뜻 검색",
  gold: "정답 근거 제공",
};

export function methodName(method: string) {
  return METHOD_NAME[method] ?? method;
}

/** 묶음이 질문 유형(유형별 평가)인지 업무 상황인지. */
export function groupKind(groups: string[]) {
  return groups.some((g) => TYPE_NAME[g]) ? "질문 유형" : "업무 상황";
}

/** 평가 세트(evaluation/datasets/rail_scenario_final_context.json)의 업무 상황. */
export const SCENARIO_NAME: Record<string, string> = { s1: "새 사고 대응", s2: "장치 도입 검토", s3: "안전회의 준비" };

/** 유형별 평가(evaluation/datasets/rail_typeset_v1.jsonl)의 네 유형. 질문 ID 앞부분이 유형이다. */
export const TYPE_NAME: Record<string, string> = { mh: "① 여러 단계", gl: "② 전체 요약", ag: "③ 집계", cn: "④ 관계 조건" };

export function scenarioName(code: string) {
  if (TYPE_NAME[code]) return TYPE_NAME[code];
  return SCENARIO_NAME[code] ? `${code.toUpperCase()} ${SCENARIO_NAME[code]}` : code;
}


/** 점수 ÷ 채점 문항 수를 0~100 정수로. 채점 문항이 없으면 null. */
export function percent(score: number, judged: number) {
  if (judged <= 0) return null;
  return Math.round((score / judged) * 100);
}

/** 판정 흔들림 1.5점을 이 결과의 문항 수로 환산한 퍼센트 포인트(소수 한 자리). */
export function noisePoints(judged: number) {
  if (judged <= 0) return null;
  return Math.round((JUDGE_NOISE / judged) * 1000) / 10;
}

export type MethodStat = SummaryLike & {
  percent: number | null;
  counts: Record<Exclude<Verdict, "none">, number>;
  best: boolean;
};

/** 방식별 요약에 판정 갯수와 1위 표시를 붙인다. 같은 점수면 모두 1위다. */
export function methodStats(summary: SummaryLike[], cases: CaseLike[]): MethodStat[] {
  const top = Math.max(...summary.map((item) => item.score));
  return summary.map((item) => {
    const counts = { correct: 0, partial: 0, wrong: 0, fatal: 0 };
    for (const c of cases) {
      if (c.method !== item.method) continue;
      const v = verdictOf(c);
      if (v !== "none") counts[v] += 1;
    }
    return { ...item, percent: percent(item.score, item.judged), counts, best: summary.length > 1 && item.score === top };
  });
}

/** 1위와 2위 점수 차가 판정 흔들림보다 큰지. 방식이 하나면 null. */
export function leadOverNoise(summary: SummaryLike[]) {
  if (summary.length < 2) return null;
  const scores = summary.map((item) => item.score).sort((a, b) => b - a);
  const gap = scores[0] - scores[1];
  return { gap, beyondNoise: gap > JUDGE_NOISE };
}

export type MatrixRow<C extends CaseLike> = {
  questionId: string;
  question: string;
  scenario: string;
  answerability: string;
  cells: Record<string, C | undefined>;
  /** 채점된 방식끼리 판정이 다르다. */
  split: boolean;
};

/** 질문 × 방식 표. 질문 순서는 들어온 순서를 지킨다. */
export function buildMatrix<C extends CaseLike>(cases: C[]): MatrixRow<C>[] {
  const rows = new Map<string, MatrixRow<C>>();
  for (const item of cases) {
    let row = rows.get(item.question_id);
    if (!row) {
      row = {
        questionId: item.question_id,
        question: item.question,
        scenario: scenarioOf(item.question_id),
        answerability: item.answerability,
        cells: {},
        split: false,
      };
      rows.set(item.question_id, row);
    }
    row.cells[item.method] = item;
  }
  for (const row of rows.values()) {
    const verdicts = new Set(
      Object.values(row.cells)
        .map((c) => (c ? verdictOf(c) : "none"))
        .filter((v) => v !== "none"),
    );
    row.split = verdicts.size > 1;
  }
  return [...rows.values()];
}

export type MatrixFilter = { scenario: string | null; answerability: string | null; splitOnly: boolean };

export function filterRows<C extends CaseLike>(rows: MatrixRow<C>[], filter: MatrixFilter) {
  return rows.filter(
    (row) =>
      (!filter.scenario || row.scenario === filter.scenario) &&
      (!filter.answerability || row.answerability === filter.answerability) &&
      (!filter.splitOnly || row.split),
  );
}

export type GroupScore = { group: string; total: number; scores: Record<string, { score: number; judged: number }> };

/** 묶음(시나리오·유형) × 방식 점수. 점수 규칙은 방식별 요약과 같다(치명이면 0). 채점 안 된 칸은 세지 않는다. */
export function groupScores<C extends CaseLike>(rows: MatrixRow<C>[], methods: string[]): GroupScore[] {
  const out = new Map<string, GroupScore>();
  for (const row of rows) {
    let g = out.get(row.scenario);
    if (!g) {
      g = { group: row.scenario, total: 0, scores: Object.fromEntries(methods.map((m) => [m, { score: 0, judged: 0 }])) };
      out.set(row.scenario, g);
    }
    g.total += 1;
    for (const m of methods) {
      const c = row.cells[m];
      if (!c?.judgement || !g.scores[m]) continue;
      g.scores[m].score += c.judgement.score;
      g.scores[m].judged += 1;
    }
  }
  return [...out.values()];
}
