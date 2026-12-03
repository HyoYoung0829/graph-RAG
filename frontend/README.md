# 프론트엔드 · 철도사고 Graph RAG

철도사고 조사보고서를 근거로 답하는 사내 Graph RAG의 화면이다. 질문에 답하고, 답의 근거가 된 보고서 문단과 지식 그래프의 연결을 함께 보여준다. Next.js(App Router)로 만들었다.

> 백엔드 API 계약이 확정되지 않아 지금은 **예시 데이터 모드**로만 동작한다. 노선·역·기관·사건·보고서와 지연·비용·채점 수치는 모두 지어낸 값이며, 모든 화면에 그 사실을 표시한다.

## 화면과 목적

| 메뉴 | 경로 | 이 화면에서 하는 일 |
|---|---|---|
| 질문하기 | `/` | 질문을 입력하면 GraphRAG 답변을 보여준다. 문장마다 근거 번호가 있고, 오른쪽에서 보고서·쪽·발췌문을 확인한다. 자료로 확인할 수 없는 내용은 따로 표시한다. **자료 기준일**을 바꾸면 그날까지 공개된 보고서로만 답하고, 달라진 점을 표시한다. **기준선과 비교** 탭은 원문 검색(기준선)과 GraphRAG 답변을 나란히 놓는 실험 화면이다. |
| 지식 그래프 | `/graph` | 보고서에서 추출한 사건·조사 결과·안전권고·기관과 관계를 탐색한다. 노드를 고르면 연결과 관계의 근거 문단을 보고, 주변 1·2단계만 좁혀 볼 수 있다. |
| 사건 | `/incidents`, `/incidents/[id]` | 사건 목록(검색·유형·운영 기관·연도·보고서 단계 필터, 정렬, 페이지). 상세에서 보고서 이력, 조사 결과(중간 추정과 최종 판단 구분), 안전권고, 관련 사건을 본다. |
| 안전권고 | `/recommendations` | 기관별 권고 수와 권고 목록. 이행 기록은 ‘기록 유무’만 나타낸다. |
| 보고서 | `/reports`, `/reports/[id]` | 수집한 보고서와 처리 상태(반영 완료·그래프 반영 대기·처리 실패). 상세는 본문과 함께 그 보고서에서 추출한 항목을 보여주고, 항목을 누르면 근거 문단으로 이동한다. |
| 검색 품질 평가 | `/evaluation` | 평가 질문마다 기준선과 GraphRAG를 채점한 실험 기록. 정답률·보류 정확도·질문별 변화, 유형별 성공률, 실패 원인, 질문별 결과를 지표 정의와 함께 보여준다. |

목록·필터·선택 상태는 모두 주소(쿼리 문자열)에 남아 새로고침·공유·뒤로 가기가 된다. 어디서든 `Ctrl K`(맥은 `⌘K`)로 사건·보고서·권고를 찾아 이동할 수 있다.

## 실행

Node.js 24가 필요하다.

```bash
cd frontend
npm ci
npm run dev        # http://localhost:3000
```

검사:

```bash
npm test           # 도메인 로직·예시 데이터·지식 베이스 조회 (node --test)
npm run typecheck
npm run lint
npm run build
```

Docker:

```bash
docker build -t railway-graphrag-frontend ./frontend
docker run --rm -p 3000:3000 railway-graphrag-frontend
```

이미지는 Next.js `standalone` 결과물만 담는다. 글꼴(Pretendard)은 npm 패키지에서 번들하므로 빌드·실행 중 외부 네트워크 요청이 없다.

## 구조

```
src/
  domain/          화면이 쓰는 타입(types.ts, knowledge-types.ts), 표기, 순수 로직
                   (기준일 간 변화, 평가 집계, 목록 조회, 그래프 부분 추출)
  data-access/     RagDataSource 인터페이스와 예시 데이터 구현. UI는 이 인터페이스만 쓴다.
  sample-data/     예시 자료 전부. 핵심 사례 5건(답변이 다룸) + 규모 확인용 생성 자료(사건 120여 건, 보고서 170여 건)
  features/        ask · graph · knowledge(사건·권고·보고서) · evaluation
  components/      앱 셸, ⌘K 검색, 공통 UI(표, 필터, 전환 버튼 등)
```

### 규모에 대한 전제

- 목록 조회(`listIncidents`·`listRecommendations`·`listReports`)는 **서버가 검색·필터·정렬·페이지를 처리**한다고 가정하고 `{ items, total, page, pageSize }`를 받는다. 화면은 한 페이지만 그린다.
- 지식 그래프는 브라우저에서 WebGL(Sigma.js)로 그린다. 처음에는 사건·권고·기관만 보여주고, 보고서·조사 결과는 켜서 보거나 노드 주변으로 좁혀 본다. 수천 노드 이상이면 `getKnowledgeGraph`를 범위(노드 주변·기관) 단위 조회로 바꾸는 것이 좋다.

### 실제 API로 바꾸는 방법

1. `src/data-access/data-source.ts`의 `RagDataSource`를 구현하는 API 클라이언트를 만든다. 응답이 `domain/types.ts`·`domain/knowledge-types.ts`와 다르면 클라이언트 안에서 변환한다.
2. `src/data-access/index.ts`에서 `dataSource`를 그 구현으로 바꾼다. `kind: "api"`이면 예시 데이터 안내와 응답 상황 선택이 사라진다.
3. `src/sample-data/`와 예시 질문 대응(`domain/question-match.ts`)은 제거하거나 개발용으로만 남긴다.

타입은 화면에 필요한 정보를 정리한 **제안**이며 확정된 API 명세가 아니다.

## 사용 라이브러리

| 용도 | 라이브러리 |
|---|---|
| 지식 그래프 | Sigma.js + graphology(ForceAtlas2 배치), `@react-sigma/core` |
| 답변의 관계 경로 그림 | React Flow (`@xyflow/react`) |
| 목록 표 | TanStack Table |
| 차트 | Recharts |
| 접근성 있는 기본 부품 | Radix UI (Dialog, Select, Tabs) |
| 빠른 검색 | cmdk |
| 애니메이션 | Motion (운영체제의 동작 줄이기 설정을 따름) |
| 글꼴·스타일 | Pretendard, Tailwind CSS 4 |

## 디자인 원칙

- 그라디언트를 쓰지 않는다. 바탕은 밝은 회녹색, 링크와 선택한 근거는 청록색이다. 질문 화면에서는 기준일별 검색 대상 건수와 전체 보유 자료 수를 구분한다.
- 기준선=시안, GraphRAG=바이올렛. 그래프 노드는 사건=파랑·권고=주황·기관=청록(색각 이상 시뮬레이션까지 구분 검증), 보고서·조사 결과는 회색. 색만으로 구분하지 않도록 범례·이름을 함께 쓴다.
- 텍스트 대비는 WCAG AA(4.5:1) 이상. 전환 버튼은 기본 라디오 위에 만들어 화살표 키로 조작된다. 그래프 그림은 마우스 전용이므로 같은 일을 노드 찾기와 연결 목록(키보드)으로도 할 수 있다.
