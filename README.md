# 철도사고 조사 기록을 활용한 GraphRAG 실험

철도 운영사가 사고 조사 기록을 모아 쓰는 **사내 Graph RAG**를 가정한다. 안전·품질 담당자가 분기별 재발 검토 회의를 준비하며 “지난 3년간 검토한 사고 중 비슷한 권고가 반복된 사례는 무엇이고, 각 권고는 어떤 조사 결과에서 나왔나?”라고 물으면, 한국어로 답하고 답변에서 원문 근거까지 확인할 수 있게 한다. 이 환경에서 검색 방식을 비교하는 개인 포트폴리오 프로젝트다.

## 왜 이 문제인가

사고 하나가 여러 문서에 등장하고, 비슷한 증상의 사고라도 원인은 다를 수 있다. 관련 문단을 찾은 뒤에도 담당자는 같은 사건을 두 번 세지 않았는지, 인용한 권고가 바로 그 사건에 내려진 것인지 확인해야 한다. 이 프로젝트는 같은 한국어 질문에 원문 검색, 사건 단위 집계, 관계를 따라가는 검색을 적용해 **어떤 질문에서 어느 방식이 근거를 갖춘 답을 주는지** 비교한다.

## 지금까지 한 일

- 선행 팀 프로젝트 ‘Job 지식’의 업로드·카드 생성·하이브리드 검색·근거 표시 경로를 분석하고, 10개 프로젝트의 지식카드와 연결된 원문 청크를 대조했다. 여러 문서를 읽는 수고를 덜어 주는 카드도, 한 문서의 설명을 반복하는 카드도 있었다.
- V2의 첫 자료 후보로 국내 철도사고 조사보고서를 선정하고, 자료 조사·검색 구현·평가를 같은 버전으로 관리할 모노레포를 구성했다.
- 국내 보고서 24건으로 표본 조사를 하고, 공식 게시판의 보고서 PDF 원본 158건을 확보해 해시를 검증했다. [자료 채택 판단](docs/research/dataset_decision.md) · [원본 보관](docs/research/archive_summary.md)
- **현재는 개발 단계다.** 조사 단계를 따로 두지 않고, 원본을 처리·청크화하는 파이프라인을 만들면서 자료를 구축하고 범위를 확인한다. 지금은 백엔드 환경을 구성하고 문서 구조 추출을 검증하고 있다. 실행 명령과 성능 측정값은 구현과 실험이 진행되는 대로 추가한다.

시연 목표는 동일 질문의 기준선 답변과 GraphRAG 답변을 나란히 보여주고, 각 답변에서 조사보고서의 해당 페이지를 열 수 있게 하는 것이다. 그래프 DB는 로컬 Neo4j Desktop, 화면은 Next.js, 검색과 평가는 Python으로 계획했다. 시연 때는 백엔드·화면만 Docker로 띄운다.

[프로젝트 기획](docs/PROJECT_BRIEF.md) · [작업 체크리스트](docs/ROADMAP.md) · [작업 방식](CONTRIBUTING.md)

## 백엔드 개발 환경

질문하기의 문서 검색은 BM25와 벡터 순위를 가중 RRF(BM25 0.5, 벡터 1)로 합친다. 첫 문서 검색 때 실제·합성 문서의 키워드 색인을 만들어 초기 응답이 느릴 수 있다. 기존 평가 결과는 변경 전 검색 설정에서 측정한 값이다.

저장소 루트에서 Python 3.12용 의존성을 설치한다.

```powershell
uv sync --project backend --locked
```

새 클론에서는 `.env.example`을 루트 `.env`로 복사한다.

그래프 DB는 **Neo4j Desktop**의 로컬 DB를 쓴다(2026.10.2). Desktop에서 DB를 만들어 실행하고, `.env`의 `NEO4J_URI`에 `bolt://127.0.0.1:7687`, `NEO4J_USER`에 `neo4j`, `NEO4J_PASSWORD`에 그 DB의 비밀번호를 넣는다. 적재 결과는 Desktop에서 그 DB의 Query 화면(Neo4j Browser)을 열어 확인한다. 시연 때 Docker로 띄우는 백엔드는 `bolt://host.docker.internal:7687`로 같은 DB에 접속한다. 운영 방식은 [인제스트 설계](docs/INGEST_DESIGN.md#neo4j-운영-방식)에 있다.

질문에 답하는 조회 서버(API)를 다른 사람이 쓰는 곳에 둘 때는 **읽기 권한만 있는 DB 계정**으로 연결한다. 코드도 읽기 트랜잭션, 쓰기 절 막기, 시간 제한, 조건 값의 매개변수 전달로 쓰기를 막지만, 마지막 보장은 DB 권한이다. 역할을 나눌 수 있는 판이면 읽기 역할(`reader`)만 준 계정을 만들어 `NEO4J_USER`에 넣고, 적재(인제스트)만 쓰기 계정으로 돌린다. 역할을 나눌 수 없는 판이면 조회 서버를 공개망에 두지 않는다.

`compose.yaml`의 Neo4j 서비스는 Desktop이 없는 PC에서만 쓰는 선택형이다. 같은 포트(7474, 7687)를 쓰므로 Desktop DB를 끈 뒤 띄운다. 이때 `NEO4J_PASSWORD`는 8자 이상이어야 하고, Docker Compose는 따옴표 없는 값의 `$`를 변수로 해석하므로 `NEO4J_PASSWORD='비밀번호'`처럼 작은따옴표로 감싼다.

```powershell
docker compose up -d neo4j
```

KURE v3 API를 연결할 때는 `KURE_API_URL`에 임베딩 요청을 보낼 전체 주소, `KURE_API_KEY`에 발급 키, `KURE_MODEL`에 제공처의 모델 ID를 넣는다. 백엔드 스크립트는 루트에서 `uv run --project backend --env-file .env python ...`으로 실행할 수 있다.

FastAPI와 Uvicorn은 Next.js가 호출할 Python API에 사용한다. API는 `cd backend; uv run --env-file ../.env uvicorn app.api.main:app --port 8000`으로 띄우고(첫 질문 때 보고서·사내 문서·조각 목록을 읽어 둔다. 자료 수가 바뀌면 다음 질문에서 다시 읽지만, 같은 수로 내용만 바꿔 다시 넣었으면 API를 다시 켠다), 계약(스키마·OpenAPI·프론트 타입 생성)은 [API 계약](docs/api/README.md)에 있다. 질문 경로의 모델 호출(라우터·T2C 조건 채우기·답 쓰기·검사)은 `.env`의 `LLM_GENERATOR`로 고른다. `codex`(기본, 개발용 Codex CLI)와 `openai`(`OPENAI_API_KEY` 필요, 최종 비교·시연)가 있다. 바꿀 때는 `.\scripts\switch-llm.ps1 openai` 또는 `codex`(인자 없이 실행하면 지금 값)를 쓰고 백엔드를 다시 켠다. 키워드 검색 기준선은 Kiwi로 한국어를 형태소 단위로 나눈 뒤 bm25s로 BM25 점수를 계산한다. 개발 환경에는 pytest도 설치된다.

기존 보고서 수집과 PDF 검증에 필요한 조사 패키지는 다음 명령으로 설치하고 표본을 검증한다.

```powershell
uv sync --project backend --locked --group research
uv run --project backend --locked --group research python docs/research/validate_corpus.py
```
