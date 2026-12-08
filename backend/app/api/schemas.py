"""API 응답 스키마. 프론트와의 계약은 이 파일이다(OpenAPI → frontend/src/api/schema.d.ts로 생성).

이름과 값은 그래프(Neo4j)와 파이프라인이 쓰는 것을 그대로 쓴다. 화면을 위해 지어낸 값(요약, 기관 분류, 문단 ID)은 없다.
- 날짜는 모두 'YYYY-MM-DD' 문자열. 사고는 발생일(accident_date), 보고서는 공개일(published_date)을 따로 둔다.
- 원문 위치는 청크(chunk_id)와 쪽 범위(page_start~page_end)다. 문단 단위 ID는 없다.
- 권고 이행 상태는 기준일(as_of)마다 다르다. 사내 문서(합성 자료)의 타임라인으로 정한다.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, Field

T = TypeVar("T")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _calendar_day(v: str) -> str:
    """기준일은 실제 달력 날짜 'YYYY-MM-DD'만 받는다. 빈 값을 받으면 공개일 조건이 빠져 미래 자료가 섞인다."""
    if not _DAY.match(v):
        raise ValueError("날짜는 YYYY-MM-DD 형식이어야 한다")
    date.fromisoformat(v)   # 2026-02-30 같은 없는 날은 ValueError
    return v


AsOf = Annotated[str, AfterValidator(_calendar_day), Field(examples=["2026-12-06"])]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# --- 사고·보고서·원인·권고 ---

class IncidentRow(BaseModel):
    incident_id: str = Field(description="사고 ID (I + 대표 보고서 번호)")
    title: str
    accident_date: str | None = Field(description="사고 발생일")
    accident_type: str | None = Field(description="탈선, 충돌, 화재, 사상 등")
    freight: bool | None
    line: str | None
    places: list[str]
    operator: str | None
    has_final: bool = Field(description="최종보고서가 있는지")
    first_published: str | None = Field(description="이 사고의 보고서가 처음 공개된 날")
    report_count: int
    recommendation_count: int


class ReportRow(BaseModel):
    report_id: str = Field(description="게시판 번호")
    report_no: str | None = Field(description="ARAIB/R YYYY-N")
    title: str
    report_kind: str | None = Field(description="최종, 중간")
    published_date: str | None
    published_basis: str | None = Field(description="공개일의 근거(게시판 등록일, 일괄 등록일 등)")
    accident_date: str | None
    incident_id: str | None
    page_count: int | None
    chunk_count: int


class Cause(BaseModel):
    cause_id: str
    report_id: str
    kind: str | None = Field(description="주원인, 기여요인")
    text: str
    page: int | None
    types: list[str] = Field(description="원인 유형(정해진 9개 중)")
    equipment: list[str] = Field(description="원인에 관련된 설비·부품")
    evidence_chunk_ids: list[str]


class Recipient(BaseModel):
    name: str = Field(description="지금 기관 이름")
    raw_name: str | None = Field(description="보고서에 적힌 이름")


class Recommendation(BaseModel):
    rec_id: str
    report_id: str
    number: str | None
    text: str
    page: int | None
    urgent: bool
    recipients: list[Recipient]
    addresses_cause_ids: list[str] = Field(description="이 권고가 겨냥한 원인")
    evidence_chunk_ids: list[str]


class Vehicle(BaseModel):
    vehicle_id: str
    report_id: str
    role: str | None
    train_type: str | None
    train_no: str | None
    formation: str | None
    model: str | None
    vehicle_class: str | None


class SimilarIncident(BaseModel):
    incident_id: str
    title: str
    accident_date: str | None
    score: float = Field(description="Adamic-Adar 점수")
    shared: list[str] = Field(description="공유하는 속성(장소, 노선, 종류, 차량 계열, 원인 유형)")


class IncidentDetail(BaseModel):
    incident: IncidentRow
    reports: list[ReportRow]
    causes: list[Cause]
    recommendations: list[Recommendation]
    vehicles: list[Vehicle]
    similar: list[SimilarIncident]


class Chunk(BaseModel):
    chunk_id: str
    order: int
    page_start: int | None
    page_end: int | None
    section_path: str | None
    kind: str | None = Field(description="text, table")
    text: str


class ReportDetail(BaseModel):
    report: ReportRow
    incident: IncidentRow | None
    chunks: list[Chunk] = Field(description="본문 청크(순서대로)")
    causes: list[Cause]
    recommendations: list[Recommendation]
    vehicles: list[Vehicle]


class ReportPdf(BaseModel):
    url: str = Field(description="원문 PDF 서명 URL. expires_at이 지나면 다시 받는다")
    expires_at: str = Field(description="서명 만료 시각(ISO 8601, UTC)")
    page_count: int | None


RecStatus = Literal["기록 없음", "계획만 있음", "규정 개정 있음", "작업 기록, 점검 전", "미흡 판정", "재조치 중", "점검 적합(점검 범위만 확인)"]


class TimelineDoc(BaseModel):
    date: str | None
    kind: str | None = Field(description="plan, regulation, maintenance, inspection")
    doc_no: str | None
    verdict: str | None = Field(description="점검표 판정: 적합, 미흡. 이 권고를 점검한 항목의 판정(없으면 종합 판정)")
    doc_verdict: str | None = Field(None, description="점검표 문서의 종합 판정")
    scope: str | None = Field(description="점검표의 점검 대상(범위)")
    title: str | None
    uncertain: bool = Field(False, description="계획을 이어받았지만 어느 권고를 다뤘는지 확인되지 않은 문서. 상태 판단에 넣지 않는다")


class RecommendationStatus(BaseModel):
    as_of: str | None
    status: RecStatus
    timeline: list[TimelineDoc]
    notes: list[str]


class RecommendationRow(BaseModel):
    rec_id: str
    number: str | None
    text: str
    urgent: bool
    recipients: list[Recipient]
    report_id: str
    report_no: str | None
    published_date: str | None
    incident_id: str | None
    incident_title: str | None
    accident_type: str | None
    status: RecommendationStatus | None = Field(description="as_of를 주었을 때만")


class RecommendationDetail(BaseModel):
    recommendation: RecommendationRow
    causes: list[Cause] = Field(description="이 권고가 겨냥한 원인")
    evidence_chunks: list[Chunk]


class OrganizationCount(BaseModel):
    name: str
    recommendation_count: int
    incident_count: int


# --- 목록 보조 ---

class Stats(BaseModel):
    incidents: int
    reports: int
    causes: int
    recommendations: int
    organizations: int
    internal_docs: int
    report_chunks: int
    latest_published: str | None


class Facets(BaseModel):
    accident_types: list[str]
    lines: list[str]
    operators: list[str]
    organizations: list[str]
    places: list[str]
    incident_years: list[str]
    report_years: list[str]
    report_kinds: list[str]
    cause_types: list[str]
    rec_statuses: list[str]


# --- 그래프 ---

NodeLabel = Literal["Incident", "Report", "Cause", "Recommendation", "Organization", "Place", "Line", "Vehicle",
                    "VehicleClass", "CauseType", "InternalDoc", "Person", "Unit"]


class GraphNode(BaseModel):
    id: str = Field(description="'라벨:키' (예: Incident:I268424)")
    label: NodeLabel
    name: str = Field(description="화면에 쓸 이름")
    props: dict[str, str | int | float | bool | None]


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    type: str = Field(description="관계 이름 (ABOUT, ISSUED, TO, FOUND_CAUSE, ADDRESSES 등)")
    props: dict[str, str | int | float | bool | None]


class Graph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool = Field(description="limit에 걸려 일부만 돌려줬는지")


# --- 질문하기 ---

Method = Literal["graph_auto", "vector"]


class Turn(BaseModel):
    question: str
    answer: str = Field(description="그 질문에 시스템이 낸 답 글")
    conditions: dict | None = Field(None, description="그 질문의 응답에 온 conditions를 그대로 돌려준다. 이어지는 집계 질문이 기간·기준을 이어받는다")
    as_of: AsOf | None = Field(None, description="그 질문을 물은 기준일. 이번 기준일보다 늦으면 그 답과 조건은 쓰지 않는다(미래 정보 차단)")


class AskRequest(BaseModel):
    question: str
    as_of: AsOf = Field(description="기준일 YYYY-MM-DD. 이날까지 공개된 보고서와 작성된 사내 문서만 쓴다")
    context: str = Field("", description="사용자 상황")
    history: list[Turn] = Field(default_factory=list, description="같은 대화의 앞 질문과 답")
    method: Method = "graph_auto"
    verify: bool = Field(False, description="8단계 검증기를 붙일지(기본 끔, 효과 없음이 확인됨)")


class Evidence(BaseModel):
    index: int = Field(description="답의 citations가 가리키는 번호(1부터)")
    chunk_id: str
    kind: Literal["report", "internal", "graph"]
    source_id: str = Field(description="보고서 번호(게시판), 사내 문서번호, 또는 '그래프'")
    title: str
    date: str | None = Field(description="보고서 공개일 또는 사내 문서 작성일")
    pages: str
    section: str
    text: str


class ClaimTag(BaseModel):
    kind: Literal["updated", "interim", "followup"] = Field(
        description="updated 최종보고서 근거(중간보고서가 먼저 있음), interim 중간보고서 근거(최종 미공개), followup 사내 후속 기록 근거")
    label: str = Field(description="화면 표시 글(갱신, 중간보고서 기준, 새로 확인)")
    detail: str = Field(description="마우스를 올리면 보여 줄 뜻 설명")


class Claim(BaseModel):
    text: str = Field(description="답의 문장 하나")
    citations: list[int] = Field(description="이 문장의 근거 번호(Evidence.index)")
    incident_ids: list[str] = Field(description="인용한 보고서의 사고 ID")
    tags: list[ClaimTag]


class Pending(BaseModel):
    item: str = Field(description="근거로 단정할 수 없는 내용")
    reason: str = Field(description="왜 단정할 수 없는지")
    needed: str = Field(description="확인하려면 필요한 자료")


class AskResponse(BaseModel):
    action: Literal["answer", "clarify", "invalid"]
    answer: str = Field(description="답 문장을 이은 글. claims가 있으면 claims의 text를 이은 것이다")
    claims: list[Claim] = Field(default_factory=list, description="답을 문장 단위로 나눈 것(answer-v3)")
    pending: list[Pending] = Field(default_factory=list, description="단정할 수 없어 따로 뗀 내용(answer-v3)")
    basis: str
    note: str
    clarify_question: str
    text: str = Field(description="화면에 그대로 보여 줄 답 글(답·근거·참고)")
    citations: list[int] = Field(description="인용한 근거 번호(Evidence.index)")
    evidence: list[Evidence]
    branches: list[str] = Field(description="라우터가 고른 검색 가지")
    route_reason: str
    branch_notes: dict[str, list[str]]
    conditions: dict | None = Field(None, description="집계 가지(Text2Cypher)가 정한 조건(대상·기간 기준·기간·필터). 다음 질문의 history에 그대로 넣는다")
    verify_problems: list[dict] = Field(default_factory=list)
    revised: bool = False
    seconds: float
    versions: dict[str, str]


# --- 평가 ---

class DesignItem(BaseModel):
    name: str
    description: str


class QuestionType(BaseModel):
    name: str
    description: str
    example: str


class EvaluationDesign(BaseModel):
    conclusion: str = Field(description="결론 한 줄")
    goal: str = Field(description="무엇을 알고 싶었나")
    compare: list[DesignItem] = Field(description="비교한 방식")
    questions: str = Field(description="어떤 질문으로")
    types: list[QuestionType] = Field(description="질문 유형과 예시(없으면 빈 목록)")
    scoring: str = Field(description="어떻게 채점했나")


class DecisionOption(BaseModel):
    name: str = Field(description="선택지 이름")
    value: float = Field(description="막대 길이에 쓰는 값")
    display: str = Field(description="화면에 쓰는 값(단위 포함)")
    chosen: bool = Field(description="이 선택지를 골랐나")
    note: str = Field(description="한 줄 설명(왜 골랐나·왜 안 골랐나)")


class Decision(BaseModel):
    """개발 단계의 갈림길 하나: 무엇을 두고 고민했고, 무엇으로 시험했고, 결과로 무엇을 골랐나."""
    id: str
    stage: str = Field(description="개발 단계 이름")
    title: str = Field(description="갈림길을 질문 꼴로")
    why: str = Field(description="왜 이 갈림길이 생겼나")
    test: str = Field(description="어떻게 시험했나")
    metric: str = Field(description="막대가 보이는 값의 뜻")
    lower_is_better: bool = False
    scale_max: float = Field(description="막대 축의 최댓값")
    options: list[DecisionOption]
    conclusion: str = Field(description="그래서 무엇을 골랐나")
    doc: str = Field(description="자세한 기록(저장소 경로)")


class EvaluationRun(BaseModel):
    run_id: str = Field(description="결과 파일 이름(확장자 없음)")
    date: str | None
    methods: list[str]
    prompt_version: str | None
    route_version: str | None
    judged: bool
    note: str | None
    title: str | None = Field(None, description="평가 이름(쉬운 말)")
    design: "EvaluationDesign | None" = Field(None, description="평가 설계(처음 보는 사람용): 결론, 목적, 비교 대상, 질문, 채점")


class Judgement(BaseModel):
    correct: Literal["correct", "partial", "wrong"]
    fatal: list[str]
    note: str
    score: float


class EvaluationCase(BaseModel):
    method: str
    question_id: str
    question: str
    as_of: str
    answerability: str = Field(description="A 답, B 일부 답, C 보류, D 단정 금지")
    split: str | None = Field(None, description="유형별 평가의 나눔: dev(개선용, 보며 고침) · test(봉인용). 다른 평가는 없음")
    expected_dialogue: str | None
    branches: list[str]
    first_action: str | None
    final_text: str
    judgement: Judgement | None


class MethodSummary(BaseModel):
    method: str
    score: float
    judged: int
    fatal: int


class EvaluationRunDetail(BaseModel):
    run: EvaluationRun
    summary: list[MethodSummary]
    cases: list[EvaluationCase]


class EvaluationQuestion(BaseModel):
    question_id: str
    question: str
    as_of: str
    scenario: str
    context: str
    follows: str | None
    answerability: str
