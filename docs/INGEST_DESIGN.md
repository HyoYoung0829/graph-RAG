# 인제스트 파이프라인 설계 초안

작성일 2026-12-03. 구현 전 설계 초안이다. 그래프 스키마와 단계 경계는 보고서 1건을 끝까지 처리해 본 뒤 고친다. 지식 모델의 근거는 [지식 모델 초안](research/knowledge_model.md)과 [실험 설계](research/experiment_design.md)에 있다.

## 목적과 범위

Supabase Storage의 철도사고 조사보고서 원본(158건)을 읽어 **Neo4j 지식 그래프와 검색 인덱스**를 만든다. 결과물은 고정된 세 가지 검색 방식이 그대로 쓸 수 있어야 한다.

| 검색 방식 | 인제스트가 만들어야 하는 것 |
|---|---|
| 벡터 검색 | `Chunk` 노드의 임베딩과 Neo4j 벡터 인덱스. 각 청크는 보고서 버전·절·PDF 페이지로 돌아갈 수 있어야 한다. |
| 키워드 검색 (벡터와 함께 쓰는 기준선) | 같은 `Chunk`의 임베딩 입력(`[보고서 제목] 절 경로` + 원문)을 Kiwi로 토큰화한 bm25s 인덱스. 결과는 `chunk_id`로 나와 벡터 결과와 RRF로 합칠 수 있다. |
| 그래프 탐색 | 사건·보고서·조사 결과·안전권고·기관 노드와 관계. 모든 도메인 노드는 근거 청크와 연결된다. |
| Text2Cypher | 고정되고 문서화된 스키마(라벨·관계·속성 이름과 값 형식). 자유 추출로 스키마가 늘어나지 않게 한다. |

글로벌 서치(커뮤니티 요약)는 이번 범위가 아니다. 필요해지면 전체 단계에 추가한다.

## 설계 원칙

1. **멱등성.** 같은 PDF(같은 SHA-256)와 같은 단계 버전으로 다시 실행하면 그래프와 인덱스가 바뀌지 않는다. 모든 쓰기는 고유 키 기반 `MERGE`다.
2. **단계별 산출물 캐시.** 각 단계 결과를 `(sha256, 단계, 단계 버전)` 키로 저장한다. 청킹 규칙만 바꾸면 파싱은 다시 하지 않고, LLM 추출 비용도 반복하지 않는다.
3. **근거 없는 사실은 적재하지 않는다.** 도메인 노드와 관계는 근거 청크와 PDF 페이지를 반드시 가진다. 근거를 확인하지 못한 추출 결과는 `needs_review`로 보류한다.
4. **규칙 우선, LLM은 필요한 곳만.** 보고서 번호·날짜·권고 목록·수신 기관처럼 문서 구조에서 결정되는 값은 규칙으로 뽑는다. LLM은 조사 결과와 권고의 연결, 과거 사건 참조처럼 문맥 판단이 필요한 관계에 쓴다.
5. **시점 정보 보존.** 사고 발생일, 보고서 표기일, 게시판 등록일, 수집 시각을 서로 다른 속성으로 둔다. 질의 시점 필터가 벡터 검색과 그래프 탐색에 똑같이 적용될 수 있어야 한다.

## 전체 구조

```mermaid
flowchart LR
  subgraph SRC[원본]
    ST[(Supabase Storage<br/>reports/게시물ID/sha256.pdf)]
    MF[[manifests/railway_archive.json]]
  end

  subgraph RUN[일괄 실행기 · Python]
    DS[대상 선정<br/>manifest ↔ 처리 기록 비교]
    Q[문서 큐<br/>동시 실행 수 제한]
    LG[(처리 기록<br/>SQLite)]
  end

  subgraph DOC[문서 1건 처리 · LangGraph]
    direction TB
    F[가져오기·해시 검증] --> I{텍스트 층 검사<br/>pypdfium2}
    I -->|텍스트 PDF| P[Docling 파싱]
    I -->|글자 없는 쪽 포함| O[Docling + RapidOCR<br/>한국어, 팽창·방향 분류기 끔]
    P --> K{글자 깨짐 검사<br/>pypdfium2}
    K -->|정상| S[구조화<br/>절·머리글·표·페이지]
    K -->|깨짐| P2[Docling 재파싱<br/>pypdfium2 백엔드]
    P2 --> S
    O --> S
    S --> C[청킹]
    C --> E[임베딩 · KURE]
    S --> R[규칙 추출<br/>표지·권고·수신 기관]
    C --> X[LLM 추출 · LangChain<br/>조사 결과·연결·참조]
    R --> V{검증<br/>스키마·근거 인용}
    X --> V
    V -->|실패, 재시도 횟수 남음| X
    V -->|실패, 횟수 초과| HR[검토 대기]
    V -->|통과| W[그래프 적재<br/>MERGE]
    E --> W
  end

  subgraph GLB[전체 단계 · Python]
    ER[개체 해소<br/>기관 별칭·사건 병합 후보]
    IX[인덱스·제약 생성]
    QA[적재 점검 보고서]
  end

  subgraph STORE[저장소]
    N4[(Neo4j<br/>그래프 + 벡터 인덱스)]
    AR[(단계 산출물<br/>data/processed/ingest)]
  end

  MF --> DS
  DS --> Q --> F
  ST --> F
  F -. 상태 .-> LG
  W -. 상태 .-> LG
  W --> N4
  S & C & E & R & X -. 캐시 .-> AR
  N4 --> ER --> N4
  N4 --> IX
  N4 --> QA
```

역할 분담은 다음과 같다.

| 구성 | 담당 | 쓰는 도구 | 이유 |
|---|---|---|---|
| PDF 검사 | OCR 대상 판별, 파싱 결과의 글자 깨짐 검사 | pypdfium2 | 내용은 뽑지 않는 검사 전용. 아래 "파서 역할" 참고 |
| 일괄 실행기 | 대상 선정, 동시 실행, 실패 문서 재실행, 처리 기록 | Python (`asyncio`), SQLite | 문서 목록을 다루는 일은 LangGraph 그래프 하나의 실행 단위와 맞지 않는다. |
| 문서 1건 처리 | 가져오기부터 그래프 적재까지 | LangGraph | OCR 분기와 "추출 → 검증 → 재추출" 반복 루프가 실제로 있다. |
| LLM 추출 | 구조화 출력, 모델 교체 | LangChain (`with_structured_output`) | 추출 모델을 바꿔 가며 비교하는 실험을 같은 코드로 한다. |
| 전체 단계 | 개체 해소, 인덱스, 점검 | Python + Cypher | 모든 문서가 적재된 뒤에만 할 수 있는 작업이다. |

각 단계의 로직은 LangGraph를 import하지 않는 일반 함수로 둔다. LangGraph 노드는 그 함수를 호출하고 상태를 갱신하는 얇은 래퍼다.

### 파서 역할: Docling과 pypdfium2

**문서 내용을 뽑는 도구는 Docling 하나다.** 청크·표·절 구조는 모두 Docling 결과에서 나온다. pypdfium2는 Docling 앞뒤에서 검사만 하고, 그 텍스트는 청크나 그래프에 들어가지 않는다.

| 시점 | 검사 | 왜 Docling만으로 안 되는가 |
|---|---|---|
| 파싱 전 | 쪽별 글자 수로 OCR 대상 판별 (30자 미만인 쪽이 절반 이상이면 이미지 PDF) | 이미지 PDF는 글자가 수십 개 조각 이미지로 쪼개져 있어 Docling의 이미지 면적 기준 OCR이 걸릴지 보장이 없다. 반대로 텍스트 PDF의 사진에까지 OCR이 돌면 느려지고 잡음이 섞인다. |
| 파싱 전 | 텍스트 층 한글 비율이 0.5 미만이면 깨진 텍스트 층으로 보고 OCR | 글자 수가 정상이어도 글꼴 대응표가 깨져 엉뚱한 문자가 나오거나(228710) 한글만 빠지는(264913) PDF가 있다. 텍스트 층 자체가 틀렸으므로 백엔드를 바꿔도 소용없다. |
| 파싱 후 | Docling 결과와 pypdfium2 텍스트의 한글 비율 비교. 크게 낮으면 Docling을 pypdfium2 백엔드로 재파싱 | 깨진 결과도 글자 수는 정상이라 Docling 출력만 봐서는 알 수 없다. 원본과 비교해야 한다. |

근거 (2026-12-03 측정, [Docling 비교](research/docling_parsing_comparison.md)):

- Docling 기본 백엔드는 `Acrobat Distiller with ezUniHFT`로 만든 텍스트 PDF 5건에서 한글을 전부 깨뜨렸다(한글 비율 0). 같은 5건을 pypdfium2는 정상으로 읽는다(0.75~0.86).
- pypdfium2로 158건 7,164쪽의 쪽별 글자 수를 다시 세었더니 이미지 PDF 판정이 PyMuPDF와 28건 모두 같았다. 걸린 시간은 36초(쪽당 약 5ms)다. Docling은 쪽당 약 1.15초다.
- 158건 전체 적재 중(2026-12-04) 텍스트 PDF 2건의 본문 한글 비율이 0.08·0.10으로 나왔다(나머지 중앙값 0.82, 최저 0.72). 텍스트 층 한글 비율은 이 두 건이 0.04·0.23이고, 나머지 텍스트 PDF는 모두 0.89 이상이라 기준 0.5로 두 건만 갈린다. 264913은 1단계 조사([확장 조사](research/extended_survey.md))에서 이미 쪽별 한글 부족이 확인됐지만 판정에 반영되지 않았었다. 기준을 넣은 뒤 두 건을 OCR로 다시 읽은 결과 한글 비율은 0.92·0.86이고, 절 구조도 사실정보·분석·결론·안전권고로 복원됐다.

PyMuPDF가 아니라 pypdfium2를 쓰는 이유:

- **라이선스.** PyMuPDF는 AGPL-3.0(또는 유료 상용)이다. 네트워크 서비스로 제공하면 소스 공개 의무가 생길 수 있어 사내 시스템에서는 피하는 편이다. pypdfium2는 Apache-2.0/BSD 계열이다.
- **의존성.** pypdfium2는 Docling을 설치할 때 이미 함께 들어온다. 새 의존성이 없다.
- PyMuPDF는 `docs/research/` 분석 스크립트에서만 쓰고 인제스트 코드에는 넣지 않는다.

## 그래프 스키마

```mermaid
flowchart LR
  R[Report] -->|HAS_VERSION| RV[ReportVersion]
  RV -->|HAS_SECTION| SE[Section]
  SE -->|HAS_SUBSECTION| SE
  SE -->|HAS_CHUNK| CH[Chunk]
  CH -->|NEXT| CH
  R -->|ABOUT| IN[Incident]
  R -->|REFERENCES| IN
  FI[Finding] -->|STATED_IN| R
  FI -->|ABOUT| IN
  RE[Recommendation] -->|ISSUED_IN| R
  RE -->|ADDRESSED_TO| OR[Organization]
  RE -->|BASED_ON| FI
  FI -->|EVIDENCED_BY| CH
  RE -->|EVIDENCED_BY| CH
  CH -->|MENTIONS| IN
  CH -->|MENTIONS| OR
```

### 문서 계층 (규칙으로 생성, LLM 불필요)

| 라벨 | 고유 키 | 주요 속성 |
|---|---|---|
| `Report` | `report_id` (게시물 ID) | `title`, `report_no_raw`(원문 표기, 예: `ARAIB/ R '08 - 08`), `report_no`(정규화, 예: `ARAIB/R 2008-8`. 중간보고서 등 없으면 null), `stage`(`preliminary`·`final`), `board_registered_on`, `report_dated_on` |
| `ReportVersion` | `sha256` | `storage_path`, `collected_at`, `page_count`, `parse_status`, `parser_backend`(`docling_parse`·`pypdfium2`), `ocr_pages` |
| `Section` | `section_id` (sha256 + 구조화 버전 + 문서 내 순번) | `number`(예: `1.6.1`, 번호 없으면 null), `heading`, `level`(최상위 1), `path`(예: `2.분석 > 2.3 신호`), `kind`(`overview`·`facts`·`analysis`·`conclusion`·`recommendation`·`appendix`·`other`), `order` |
| `Chunk` | `chunk_id` (sha256 + 순번 + 청커 버전) | `text`(원문만), `kind`(`text`·`table`·`figure`), `page_start`, `page_end`(1부터 시작하는 PDF 페이지), `printed_pages`, `header_text`, `from_ocr`, `embedding`, `embedding_model`, `embed_format_version`, `chunker_version` |

- `section_id`에 절 제목을 쓰지 않는다. 제목은 OCR 오타·띄어쓰기에 따라 달라지고, 부록에서 같은 제목이 반복될 수 있다.
- 절 트리는 번호 체계로 다시 만든다. 번호가 이어지는 후보를 앞에서부터 하나씩 받지 않고 문서 전체에서 가장 길게 이어지는 사슬을 고른다. 하나씩 받으면 본문에 인용된 다른 문서의 번호가 우연히 이어질 때 그 뒤 진짜 제목이 전부 거부된다(structure-v1, 269328). 본문에 인용된 상위 번호 제목(225623 `2.안전관리조직`)은 그 앞 제목을 더 깊은 수준으로 잇는 제목(1.6 → 1.7)이 먼저 나오면 건너뛴다(structure-v4). 번호를 새로 매기는 부록은 `[붙임]`·`부록` 표지로 끊어 `appendix` 절 하나로 묶는다. 표지 없이 붙은 부록(259542, 261010)은 아직 가려내지 못한다.
- 최상위 절만 `ReportVersion -[:HAS_SECTION]->`로, 하위 절은 `Section -[:HAS_SUBSECTION]->`로 잇는다.
- 청크는 가장 깊은 절에만 `HAS_CHUNK`로 붙는다. `NEXT`는 절 경계와 상관없이 문서 전체 읽기 순서로 잇는다. 앞뒤 문맥 확장이 절 경계에서 끊기지 않게 한다.
- `figure` 청크는 그림 캡션과 위치만 담는다. 회전된 쪽처럼 캡션이 그림 안 글자로 들어간 경우 `[그림N]`으로 시작하는 줄을 캡션으로 본다.
- 줄 단위 좌표와 표 셀 구조는 넣지 않는다. 필요해지면 Docling JSON 캐시에서 다시 만든다.

### 도메인 계층 (규칙 + LLM 추출)

| 라벨 | 고유 키 | 주요 속성 | 추출 방법 |
|---|---|---|---|
| `Incident` | `incident_id` (내부 ID) | `occurred_on`, `line`, `location`, `train_no`, `incident_type`, `date_conflict` | 표지·사고 개요에서 규칙 추출. 사건 병합은 전체 단계에서 |
| `Finding` | `finding_id` (sha256 + 순번) | `text`, `kind`(`cause`·`contributing_factor`·`fact`), `review_status` | LLM, 결론 절 대상 |
| `Recommendation` | `recommendation_id` (sha256 + 권고 번호) | `number`, `text`, `kind`(`urgent`·`final`), `review_status` | 권고 절에서 규칙 추출, 실패하면 LLM |
| `Organization` | `org_id` (정규화 이름) | `name`, `aliases` | 권고 수신자에서 규칙 추출, 별칭은 전체 단계에서 정리 |

### 관계 규칙

- `Recommendation -[:BASED_ON]-> Finding`은 **원문이 명시적으로 연결할 때만** 만든다. 같은 보고서에 있다는 이유만으로 연결하지 않는다.
- `Report -[:REFERENCES]-> Incident`는 다른 사건을 명시적으로 언급한 경우다(예: 북영천–화산 보고서 표 29의 영천삼각선 사고).
- `EVIDENCED_BY` 관계는 `page`와 `quote`(근거 인용 원문) 속성을 가진다.
- 모든 도메인 노드와 관계는 `extractor`(규칙·모델 이름)와 `extract_version`을 가진다. 다시 추출할 때 덮어쓰지 않고 버전을 구분할 수 있게 한다.

### 지식 모델 초안과의 차이

[지식 모델 초안](research/knowledge_model.md)은 모든 사실을 일반화된 `Claim`·`Evidence` 노드로 표현한다. 이 설계는 `Finding`·`Recommendation`처럼 **구체적인 라벨이 곧 주장**이 되도록 바꿨다.

이유는 Text2Cypher 때문이다. `(:Claim {type:'recommendation'})`처럼 한 단계 감싼 스키마는 생성되는 Cypher가 길어지고 틀리기 쉽다. 대신 출처와 검토 상태는 각 노드의 속성과 `EVIDENCED_BY` 관계로 유지한다. 사고일처럼 원문끼리 충돌하는 속성만 예외로 둔다. 충돌이 있으면 `Incident.date_conflict = true`로 표시하고, 각 표기를 `(:DateClaim)-[:EVIDENCED_BY]->(:Chunk)`로 보존한다.

## 단계별 입출력

| 단계 | 입력 | 출력 (캐시) | 실패 처리 |
|---|---|---|---|
| 1. 가져오기 | Storage 경로, 기대 해시 | 로컬 PDF | 해시가 다르면 중단하고 기록 |
| 2. 텍스트 층 검사 (pypdfium2) | PDF | 쪽별 글자 수, OCR 대상 쪽 | 텍스트가 없는 페이지 목록을 다음 분기에 넘김 |
| 3. 파싱 | PDF, OCR 대상 페이지 | Docling 문서 JSON | 한글 비율이 pypdfium2 텍스트보다 크게 낮으면 `pypdfium2` 백엔드로 다시 파싱([Docling 비교](research/docling_parsing_comparison.md)). OCR 결과도 한글 비율을 검사한다(언어 설정이 빠지면 에러 없이 중국어로 읽음). OCR 실패 페이지는 `ocr_failed`로 표시하고 계속 진행 |
| 4. 구조화 | Docling JSON | 절 트리(번호 체계로 복원, 2007~2009년 양식은 로마 숫자 장 아래 장별 번호), 페이지 매핑, 반복 머리글·바닥글, 표, 표지 머리글의 보고서 번호. 같은 줄에서 번호와 제목이 쪼개진 제목(`Ⅳ .` + `조사결론`)은 합치고, 원문에 제목 글자가 없는 최상위 장은 표준 장 이름(1 사실정보, 2 분석, 3 결론, 4 안전권고)으로 채움 | 절을 인식하지 못하면 페이지 단위로 대체. 행이 0개인 표는 그림처럼 캡션과 위치만 남김. 머리글에 보고서 번호가 없으면 `report_metadata.csv`(표지 텍스트에서 뽑은 번호)로 채움. 결함과 수정 결과는 [처리 품질 기록](research/ingest_quality.md) |
| 5. 청킹 | 구조화 결과 | 청크 목록(JSONL) | — |
| 6. 임베딩 | 청크 텍스트 | 벡터 | 요청당 입력 8개(API 한도). 429·5xx·연결 오류는 지수 백오프로 재시도 |
| 7. 규칙 추출 | 구조화 결과 | 보고서·사건 메타데이터, 권고 목록, 수신 기관 | 필수 값이 없으면 LLM 추출 대상으로 넘김 |
| 8. LLM 추출 | 결론·권고 절 청크, 스키마 | 조사 결과, 권고–조사 결과 연결, 사건 참조 | — |
| 9. 검증 | 추출 결과, 청크 | 통과·실패 사유 | 실패하면 사유를 넣어 8단계 재시도(최대 2회), 그래도 실패하면 검토 대기 |
| 10. 적재 | 위 산출물 전체 | Neo4j 노드·관계 | 트랜잭션 단위는 문서 1건. 실패하면 문서 전체를 롤백하고 기록 |

### 청킹 규칙

- 절 경계를 넘지 않는다. 절이 길면 문단 단위로 나누고, 앞 청크와 일부를 겹친다.
- 각 청크에 보고서 제목과 절 경로를 앞에 붙여 임베딩한다. 본문에 역 이름이 없는 청크도 어느 사고인지 알 수 있게 하려는 것이다. 초기 형식은 `[보고서 제목] 절 경로` 한 줄 뒤에 본문이다. 원문 텍스트는 따로 저장해 근거 표시에 쓴다.
- **KURE v3에는 `input_type`을 넣는다.** 청크는 `document`, 질의는 `query`다. 넣지 않으면 서버가 학습 때 쓴 접두어를 붙이지 않는다. 1단계 개발 질문 4개에서 정답 청크 순위가 `input_type` 없이 24·78·60·7위, 넣으면 3·2·4·6위였다. 제목·절 경로 접두어를 빼고 `input_type`만 넣으면 78·2·3·7위라 접두어도 유지한다.
- 표는 표 단위로 청크를 만들고, 표 제목과 표 밖 단위 표기를 함께 넣는다.
- **반복 머리글은 본문에서 떼어 `header_text` 속성으로 보관한다.** 서울역 보고서의 잘못된 머리글이 도안–증평 검색을 오염시킨 사례가 있다([추가 조사](research/extended_survey.md)).
- 청크 크기와 겹침은 기준선 실험에서 정한다. 초기값은 한국어 기준 약 500~800자다.

### 키워드 검색

- **bm25s**(기본 Lucene 방식 점수)를 쓴다. rank-bm25(BM25Okapi)는 청크 절반 이상에 나오는 단어("사고", "열차")의 IDF를 음수 대신 임의의 작은 값으로 바꾸는데, 보고서 1건 안에서는 이런 단어가 많다. Lucene 방식을 쓰면 2단계에서 Neo4j 전문 검색(Lucene)과 비교할 때 점수 방식이 같아 토큰화 차이만 남는다.
- 토큰화는 Kiwi 형태소 분석이다. 일반·고유 명사, 동사·형용사 어간, 외국어, 숫자, 한자를 남기고 조사·어미는 뺀다. 규칙은 `tokenizer_version`으로 기록한다.
- 보고서 제목에서 규칙으로 뽑은 역·노선 이름을 Kiwi 사용자 사전에 넣어 고유명사가 쪼개지지 않게 한다. 넣지 않으면 같은 `도담역`이 문맥에 따라 `도담역` 또는 `도담`+`역`으로 나뉘어 질의와 문서가 어긋났다.
- 색인 입력은 임베딩과 같은 `[보고서 제목] 절 경로` + 원문이다. 원문만 색인하면 절 제목에만 있는 말(`4.2 (주) 성신양회에 대하여` 아래 권고 문장의 `성신양회`)로 찾지 못했다.
- Kiwi `space_tolerance=1`로 원문 줄바꿈 자리의 공백(`사 고`)을 일부 복원한다. `화 차`처럼 복원되지 않는 경우가 남는다. Kiwi의 띄어쓰기 교정(`space()`)은 `도 담 역`처럼 오히려 나빠져 쓰지 않는다.
- 인덱스는 메모리에 두고 청크 JSONL에서 다시 만든다. 약 7천 청크 규모라 질의당 수십 ms 안쪽이다.
- 청크마다 LLM으로 키워드·분류를 붙이지 않는다. 2단계 기준선에서 그것으로만 풀리는 검색 실패가 확인되면 비교 실험으로 추가한다.

### 검증 규칙

- 출력이 스키마(Pydantic)를 통과하는가?
- 추출 항목마다 `quote`가 해당 청크 원문에 실제로 있는가? 공백만 정규화하고 비교한다.
- `BASED_ON` 연결이 같은 보고서 안의 항목끼리인가?
- 권고 번호가 중복되거나 누락되지 않았는가? 규칙 추출 결과와 개수를 대조한다.

## 사람 검토 (HITL)

검증을 통과하지 못한 추출 결과와 개체 해소의 `POSSIBLY_SAME` 후보는 사람이 판단한다. 구체적인 방식은 2단계(도메인 계층 추가)에서 정한다. 후보는 두 가지다.

| 방식 | 동작 | 장단점 |
|---|---|---|
| LangGraph `interrupt` | 문서 처리 흐름이 검토 지점에서 멈추고, 체크포인트(SQLite)에 상태를 저장한다. 사람이 결정하면 `Command(resume=...)`로 이어서 적재한다. | 흐름이 코드에 그대로 드러난다. 대신 검토가 끝날 때까지 그 문서 전체가 그래프에 들어가지 않는다. |
| 비동기 검토 대기열 | 통과한 항목은 먼저 적재하고, 실패 항목만 `review_status = 'needs_review'`로 대기열에 넣는다. 승인하면 별도 적재 작업이 반영한다. | 파이프라인이 멈추지 않는다. 대신 검토 반영 경로를 따로 만들어야 한다. |

어느 쪽이든 판정자, 판정, 사유, 시각을 기록하고, 이후 판정이 바뀌어도 이력을 지우지 않는다([지식 모델 초안](research/knowledge_model.md)의 정규화 정책 5번).

## 전체 단계

1. **개체 해소.** 기관은 별칭 사전과 정규화 규칙으로 합친다(예: "한국철도공사", "코레일"). 사건은 발생일·노선·위치·열차 번호가 모두 일치할 때만 자동으로 합친다. 일부만 일치하면 `POSSIBLY_SAME` 후보 관계를 만들고 사람이 판단한다. 북영천–금호와 북영천–화산처럼 비슷하지만 다른 사건은 자동 병합하면 안 된다.
2. **인덱스와 제약.** 고유 키 제약, `Chunk.embedding` 벡터 인덱스, 날짜 속성 인덱스를 만든다.
3. **점검 보고서.** 문서별 페이지·청크·노드 수, OCR 페이지 수, 검토 대기 항목, 근거 없는 노드 수(0이어야 함)를 남긴다.

## Neo4j 운영 방식

- **개발과 시연 모두 Neo4j Desktop의 DB 하나를 쓴다.** 2026.10.2 Enterprise(Desktop 기본 포함, 로컬 개발용), `bolt://127.0.0.1:7687`. 적재 결과를 Desktop 화면에서 직접 확인한다.
- **시연은 Docker로 백엔드·프론트만 띄운다.** 컨테이너는 `bolt://host.docker.internal:7687`로 Desktop DB에 접속한다. Desktop DB가 localhost 접속만 받으면 접속 주소 설정을 연다(시연 구성 때 확인).
- **`compose.yaml`의 Neo4j 서비스는 선택형으로 남긴다.** 다른 PC에서 실행할 때만 함께 띄운다. 이때 이미지는 Desktop과 같은 버전의 Community로 맞추고, 호스트 포트는 Desktop과 겹치지 않게 바꾼다.
- **코드는 Community에서도 되는 기능만 쓴다.** 여러 DB, 세부 권한(RBAC), 병렬 런타임 같은 Enterprise 전용 기능에 의존하지 않는다. APOC·GDS 플러그인은 현재 설치돼 있지 않다.
- 임베딩은 KURE v3(`kure-v3-20261016`) **2048차원**이다. 벡터 인덱스 차원은 이 값으로 만든다.
- Neo4j는 2026.10.2다. 벡터 검색은 Cypher 25의 `SEARCH` 절로 한다(`db.index.vector.queryNodes`는 폐기 예정 경고가 난다).

## 처리 기록과 재실행

SQLite 처리 기록(`data/processed/ingest/ledger.sqlite`)에 문서별·단계별 상태, 단계 버전, 소요 시간, 오류를 남긴다.

- 기본 실행은 기록에 없거나 실패한 문서만 처리한다.
- 특정 단계의 버전을 올리면 그 단계부터 다시 처리한다.
- LangGraph 상태에는 문서 ID와 산출물 경로만 담는다. 청크 본문과 벡터 같은 큰 데이터는 넣지 않는다.

Neo4j 적재는 성공했는데 처리 기록 갱신이 실패할 수 있다. 이때 다시 실행해도 `MERGE` 덕분에 결과가 같으므로, 처리 기록이 아니라 그래프를 기준으로 복구할 수 있다.

## 코드 배치 (예정)

```
backend/app/
  ingest/
    stages/        단계별 순수 함수 (fetch, inspect, parse, structure, chunk, embed, extract_rules, extract_llm, validate, load)
    flow.py        문서 1건 처리 LangGraph 구성
    runner.py      일괄 실행기와 처리 기록
    resolve.py     개체 해소
    indexes.py     제약·인덱스 생성
  graph/
    schema.py      노드·관계·추출 출력의 Pydantic 모델 (Text2Cypher 스키마 설명의 단일 출처)
    schema.cypher  제약·인덱스 정의
```

## 구현 순서

1. **보고서 1건, 문서 계층만:** 가져오기 → 파싱 → 구조화 → 청킹 → 임베딩 → 적재. 벡터 검색과 키워드 검색(bm25s)으로 원문 페이지가 돌아오는지 확인한다. 이 단계의 흐름은 분기가 거의 없어 단계 함수와 단순 실행기로 만들고, LangGraph는 재시도·검토가 들어가는 2단계에서 붙인다.
2. **같은 1건에 도메인 계층 추가:** 규칙 추출 → LLM 추출 → 검증. 사람이 만든 정답 목록과 대조한다.
3. **시간 쌍과 참조 사례 포함 5건 안팎:** 개체 해소와 `REFERENCES` 관계를 확인한다.
4. **텍스트 PDF 전체**, 그다음 **스캔 PDF(OCR) 포함 158건 전체**.
5. 이 그래프 위에서 벡터 검색, 그래프 탐색, Text2Cypher 검색을 구현한다.

## 결정이 필요한 항목

| 항목 | 현재 상태 | 결정 기준 |
|---|---|---|
| 추출용 LLM | 미정 | 한국어 구조화 출력 품질과 비용. 2단계에서 2개 이상 비교 |
| 임베딩 | KURE v3 (`kure-v3-20261016`), 2048차원 확인 | 앞에 붙일 형식은 `[보고서 제목] 절 경로`로 시작하고, 1단계 검색 결과를 보고 조정 |
| OCR 엔진 | **결정 (2026-12-03): Docling + RapidOCR.** `RapidOcrOptions(lang=["korean"], force_full_page_ocr=True, use_cls=False, detect_orientation=True, rapidocr_params={"Det.use_dilation": False})`. 10쪽 정답 비교에서 본문 줄 유실 2.8%. 스캔본 1건(45쪽) 전체 점검에서 본문 유실 0줄, 쪽당 3.4초. 글자 방향 분류기(`use_cls`)는 바로 선 줄을 잘못 뒤집어 버리므로 끈다([OCR 비교](research/ocr_engine_comparison.md)) | 텍스트 PDF와 같은 Docling 흐름을 유지하려고 PaddleOCR(유실 0%, 쪽당 40초, 구조 정보 없음) 대신 택함. 평가 질문의 근거가 이미지 PDF에서 빠진 것이 확인되면 Docling OCR 플러그인으로 PaddleOCR를 연결하는 방안으로 올린다 |
| 키워드 검색 위치 | **결정 (2026-12-03): Kiwi + bm25s (메모리).** 1단계부터 포함 | Neo4j 전문 검색 인덱스에는 한국어 형태소 분석기가 없다(`cjk`는 두 글자 단위). 2단계에서 비교 후보로만 둔다 |
| Text2Cypher 읽기 전용 보장 | 개발 DB(Desktop)는 Enterprise라 권한 설정이 가능하지만, Community로 옮길 여지를 남기려고 쓰지 않는다 | 읽기 트랜잭션(`execute_read`) 강제와 쓰기 절 차단 검사를 함께 쓴다 |
| `neo4j-graphrag` 패키지 | 미검토 | 1단계 보고서로 스키마 기반 추출과 출처 연결이 이 설계대로 되는지 비교. 부분 채택 가능 |
| 원문 재배포 | 공개 저장소에 PDF·본문을 올리지 않음 | 산출물 캐시(`data/processed/`)도 Git에서 제외 |
