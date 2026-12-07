# API 계약

프론트와 백엔드의 계약 원본은 **백엔드 스키마**다([`backend/app/api/schemas.py`](../../backend/app/api/schemas.py)). 이 파일에서 OpenAPI([`openapi.json`](openapi.json))를 만들고, 프론트 타입([`frontend/src/api/schema.d.ts`](../../frontend/src/api/schema.d.ts))은 OpenAPI에서 생성한다. 프론트 타입은 손으로 고치지 않는다.

```
backend/app/api/schemas.py  →  docs/api/openapi.json  →  frontend/src/api/schema.d.ts  →  frontend/src/api/client.ts
        (Pydantic)               (export_openapi)          (npm run api:types)              (openapi-fetch)
```

## 실행과 갱신

```powershell
cd backend; uv run --env-file ../.env uvicorn app.api.main:app --port 8000   # http://localhost:8000/docs
```
```powershell
cd backend; uv run python -m app.api.export_openapi                          # 스키마를 바꾼 뒤 계약 갱신
```
```powershell
cd frontend; npm run api:types                                              # 프론트 타입 재생성
```

프론트 주소는 `CORS_ORIGINS`(기본 `http://localhost:3000`), API 주소는 프론트의 `NEXT_PUBLIC_API_BASE_URL`(기본 `http://localhost:8000`)로 바꾼다.

## 원칙

- 이름과 값은 그래프와 파이프라인이 쓰는 것을 그대로 쓴다(snake_case, 한국어 값). 화면을 위해 지어낸 값(사고 요약, 기관 분류, 문단 ID)은 없다.
- 날짜는 'YYYY-MM-DD'. 사고는 발생일(`accident_date`), 보고서는 공개일(`published_date`)을 따로 둔다.
- 원문 위치는 청크(`chunk_id`)와 쪽 범위(`page_start`~`page_end`), 절 경로(`section_path`)다.
- 권고 이행 상태는 기준일(`as_of`)마다 다르다. 상태 7가지는 `RecStatus`, 근거는 사내 문서(합성 자료) 타임라인이다. "점검 적합(점검 범위만 확인)"은 권고 전체의 이행 완료가 아니다. 여러 권고를 다루는 계획의 후속 문서가 이 권고를 다루는지 불명확하면 "후속 문서 범위 확인 필요"로 보류한다.
- 질문하기(`POST /api/ask`)는 평가에 쓴 경로 그대로다: 라우터(route-auto-v2) → 가지 → 근거 → 답(answer-v3). 답은 문장 목록(`claims`: 문장, 인용 번호, 관련 사고 ID, 표시)과 단정할 수 없는 항목(`pending`: 내용, 이유, 확인하려면)으로 오고, `answer`·`basis`·`text`는 이것을 이어 붙인 글이다. 답은 되묻기(`action: "clarify"`)일 수 있고, 대화를 이으려면 앞 질문과 답, 그 응답의 `conditions`(집계 조건)를 `history`로 보낸다. 이어진 집계 질문이 기간 기준·기간·필터를 이어받는다. 답 생성은 Codex CLI라 10~30초, 서버를 띄운 뒤 첫 질문은 색인 준비로 1분쯤 걸린다.

## 엔드포인트

| 메서드·경로 | 응답 | 용도 |
|---|---|---|
| GET `/api/stats`, `/api/facets` | `Stats`, `Facets` | 건수, 필터 값 목록 |
| GET `/api/incidents` | `Page[IncidentRow]` | 사고 목록 (q, accident_type, line, operator, place, year, freight, has_final, sort, order, page, page_size) |
| GET `/api/incidents/{incident_id}` | `IncidentDetail` | 보고서·원인·권고·차량·비슷한 사고(Adamic-Adar) |
| GET `/api/reports` | `Page[ReportRow]` | 보고서 목록 (q, report_kind, year, incident_id, sort) |
| GET `/api/reports/{report_id}` | `ReportDetail` | 본문 청크(순서대로)와 추출 결과 |
| GET `/api/recommendations` | `Page[RecommendationRow]` | 권고 목록 (q, organization, urgent, year, incident_id, report_id, as_of, status). as_of를 주면 이행 상태를 붙인다 |
| GET `/api/recommendations/{rec_id}` | `RecommendationDetail` | 겨냥한 원인, 근거 청크, 기준일 상태와 타임라인 |
| GET `/api/organizations` | `OrganizationCount[]` | 기관별 권고·사고 수 |
| GET `/api/graph/neighborhood` | `Graph` | 노드(`라벨:키`) 주변 1~2단계 |
| GET `/api/graph/overview` | `Graph` | 고른 라벨의 노드와 그 사이 관계 |
| POST `/api/ask` | `AskResponse` | 질문 → 답, 근거 목록, 고른 가지 |
| GET `/api/evaluation/runs`, `/runs/{run_id}` | `EvaluationRun[]`, `EvaluationRunDetail` | 평가 결과 파일과 채점 |
| GET `/api/evaluation/questions` | `EvaluationQuestion[]` | 최종 평가 질문 21개(질문하기 예시로 쓸 수 있음) |

## 프론트 연결 상태

- [x] 계약(스키마·OpenAPI)과 엔드포인트, 프론트 타입 생성과 클라이언트(`frontend/src/api/`).
- [x] 화면을 이 타입으로 바꾼다. 여섯 화면이 생성된 타입과 클라이언트만 쓰고, 예시 데이터와 손으로 쓴 타입은 지웠다(시안은 커밋 `cfae04f`에 남아 있다). 백엔드에 없는 개념(문장별 주장, 문단 ID, 기관 분류, 사고 요약, 기준선 대 GraphRAG 고정 비교)은 화면에서 빼고, 백엔드에만 있는 것(되묻기와 대화, 기준일 입력, 이행 타임라인, 고른 가지, 사내 문서)을 더했다. 뺀 것과 바꾼 것, 그 업무 가치와 되살리는 방법은 [frontend_gaps.md](frontend_gaps.md)에 둔다.
