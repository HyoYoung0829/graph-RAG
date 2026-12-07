# 프론트엔드 · 철도사고 Graph RAG

ARAIB 철도사고 조사보고서와 사내 문서(합성 자료)로 만든 지식 그래프·검색·답변 API의 화면이다. Next.js(App Router)로 만들었다.

**기준은 백엔드다.** 화면이 쓰는 타입은 백엔드 스키마([`backend/app/api/schemas.py`](../backend/app/api/schemas.py))에서 생성한 것만 쓴다. 이름과 값도 백엔드 그대로다(snake_case, 한국어 값). 계약과 엔드포인트는 [API 계약](../docs/api/README.md)에 있다. 백엔드 기준으로 맞추면서 시안에서 뺀 기능과 그 업무 가치는 [뺀 것과 바꾼 것](../docs/api/frontend_gaps.md)에 남겼다.

## 화면

| 메뉴 | 경로 | 쓰는 API | 이 화면에서 하는 일 |
|---|---|---|---|
| 챗봇 에이전트 | `/` | `POST /api/ask`, `/api/evaluation/questions`, `/api/stats` | 질문, 기준일, 사용자 상황, 방식(그래프 자동 라우팅 / 문서 검색만), 검증기를 정해 묻는다. 답·근거·참고와 인용 번호, 모델에게 준 근거 목록, 라우터가 고른 가지와 이유를 보인다. 되묻기면 이어서 답하고, 다음 질문에는 앞 질문과 답, 그 답의 집계 조건이 `history`로 간다. 최종 평가 질문을 눌러 바로 물어볼 수 있다. |
| 지식 그래프 | `/graph` | `/api/graph/overview`, `/api/graph/neighborhood` | 고른 라벨의 노드와 그 사이 관계를 그린다. 노드를 고르면 속성과 연결을 보고, 주변 1·2단계만 좁혀 본다(`?node=라벨:키`). |
| 사고 | `/incidents`, `/incidents/[id]` | `/api/incidents`, `/api/facets` | 사고 목록(종류·노선·운영 기관·연도·최종 보고서·화물). 상세는 보고서, 원인, 권고, 차량, 비슷한 사고(Adamic-Adar). |
| 안전권고 | `/recommendations`, `/recommendations/[id]` | `/api/recommendations`, `/api/organizations` | 기관별 권고 수와 목록. 기준일을 정하면 이행 상태(6가지)가 붙고 상태로 거를 수 있다. 상세는 기준일 상태와 사내 문서 타임라인, 겨냥한 원인, 원문 근거. |
| 보고서 | `/reports`, `/reports/[id]` | `/api/reports` | 보고서 목록. 상세는 본문 청크를 절 순서대로 보이고, 원인·권고가 근거로 삼은 청크에 표시를 단다. `?chunk=청크ID`로 열면 그 청크로 이동해 강조한다. |
| 검색 품질 평가 | `/evaluation` | `/api/evaluation/runs` | 평가 결과 파일을 골라 방식별 점수·치명 오류와 질문별 답·채점 메모를 본다. |

목록의 검색·필터·정렬·페이지는 주소에 백엔드 매개변수 이름 그대로 남아(`?accident_type=탈선&sort=accident_date&order=desc`) 새로고침·공유·뒤로 가기가 된다. 어디서든 `Ctrl K`(맥은 `⌘K`)로 사고·보고서·권고를 찾는다.

## 실행

Node.js 24가 필요하다. 먼저 API를 띄운다([API 계약](../docs/api/README.md#실행과-갱신)).

```bash
cd frontend
npm ci
npm run dev        # http://localhost:3000, API는 NEXT_PUBLIC_API_BASE_URL(기본 http://localhost:8000)
```

API를 다른 주소에 띄웠다면 `NEXT_PUBLIC_API_BASE_URL`을, 프론트를 3000이 아닌 포트에 띄웠다면 API 쪽 `CORS_ORIGINS`를 바꾼다.

백엔드 스키마가 바뀌면 타입을 다시 만든다. 타입이 바뀌어 화면이 깨지면 `npm run typecheck`가 알려 준다.

```bash
cd backend && uv run python -m app.api.export_openapi
cd frontend && npm run api:types
```

검사:

```bash
npm test           # 클라이언트·표기 (node --test)
npm run typecheck
npm run lint
npm run build
```

Docker(`NEXT_PUBLIC_` 값은 빌드할 때 들어간다):

```bash
docker build --build-arg NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 -t railway-graphrag-frontend ./frontend
docker run --rm -p 3000:3000 railway-graphrag-frontend
```

## 구조

```
src/
  api/             schema.d.ts(생성, 손으로 고치지 않음), client.ts(openapi-fetch 클라이언트와 타입 별칭)
  domain/          labels.ts: 백엔드 값에 붙이는 표시 이름(노드 라벨, 관계, 가지, 이행 상태)과 날짜·쪽 표기
  features/        ask · graph · knowledge(사고·권고·보고서) · evaluation
  components/      앱 셸, API 연결 상태, ⌘K 검색, 공통 UI(표, 필터, 전환 버튼 등), useResource·useListQuery
```

## 알아 둘 점

- 질문 하나는 10~30초, API를 띄운 뒤 첫 질문은 색인 준비로 1분쯤 걸린다. 그동안 다른 API 응답도 늦어질 수 있다.
- 목록은 백엔드가 걸러 페이지로 준다. 지금 규모(사고 142, 보고서 158, 권고 766)에서는 백엔드가 전체를 읽고 거른다.
- 전체 그래프 기본 보기(사고·보고서·권고·기관)는 노드 1,000개 남짓이다. 라벨을 더 켜면 무거워지므로 노드 주변 보기로 좁힌다.

## 사용 라이브러리

| 용도 | 라이브러리 |
|---|---|
| API 타입과 호출 | openapi-typescript(생성), openapi-fetch |
| 지식 그래프 | Sigma.js + graphology(ForceAtlas2 배치), `@react-sigma/core` |
| 목록 표 | TanStack Table |
| 접근성 있는 기본 부품 | Radix UI (Dialog, Select) |
| 빠른 검색 | cmdk |
| 애니메이션 | Motion (운영체제의 동작 줄이기 설정을 따름) |
| 글꼴·스타일 | Pretendard, Tailwind CSS 4 |

## 디자인 원칙

- 그라디언트를 쓰지 않는다. 바탕은 밝은 회청색, 링크와 선택한 근거는 인디고이다. 질문 화면에서는 기준일까지 쓸 수 있는 보고서 수와 전체 보유 자료 수를 구분한다.
- 그래프 노드는 사고=파랑·권고=주황·기관=청록·원인=보라, 나머지는 옅은 색. 색만으로 구분하지 않도록 범례·이름을 함께 쓴다.
- 텍스트 대비는 WCAG AA(4.5:1) 이상. 그래프 그림은 마우스 전용이므로 같은 일을 노드 찾기와 연결 목록(키보드)으로도 할 수 있다.
