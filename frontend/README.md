# 프론트엔드 (Rail Record Lens)

철도사고 조사보고서에 대한 한국어 질문에 **기준선(원문 하이브리드 검색)**과 **GraphRAG(관계 탐색·사건 단위 집계)**의 답변과 원문 근거를 나란히 비교하는 화면이다. Next.js(App Router)로 만들었다.

> 지금은 백엔드 API 계약이 확정되지 않아 **예시 데이터 모드**로만 동작한다. 화면의 노선·역·기관·사건·보고서와 지연·비용·채점 수치는 모두 시연용으로 지어낸 값이며, 모든 화면에 그 사실을 표시한다.

## 실행

Node.js 24가 필요하다.

```bash
cd frontend
npm ci
npm run dev        # http://localhost:3000
```

검사 명령:

```bash
npm test           # 도메인 로직·예시 데이터 정합성 (node --test)
npm run typecheck
npm run lint
npm run build
```

### Docker

```bash
docker build -t railway-graphrag-frontend ./frontend
docker run --rm -p 3000:3000 railway-graphrag-frontend
```

이미지는 Next.js `standalone` 결과물만 담는다. 글꼴(Pretendard)은 npm 패키지에서 번들하므로 빌드·실행 중 외부 네트워크 요청이 없다. 백엔드와 함께 띄우는 `docker-compose`는 백엔드 서비스 이름·포트가 정해진 뒤 추가한다.

## 화면

| 경로 | 하는 일 |
|---|---|
| `/` 질문 비교 | 질문 입력·예시 질문 선택 → 두 답변 비교. 주장마다 근거 번호를 누르면 문서명·쪽·발췌문이 열린다. 사건별 묶기, 사건 강조, 자료 시점 전환과 시점 간 변화(새로 확인·갱신·빠짐·보류 해소), 확인할 수 없는 내용, 관계 경로, 검색 과정을 본다. |
| `/documents` 수집 자료 | 수집 시점별 보고서 목록과 사건 발생일·보고서 공개일 타임라인 |
| `/documents/[id]` 문서 열람 | 쪽 단위 원문. 답변이 인용한 문단을 강조한다 (`?page=&p=`). |
| `/evaluation` 평가 결과 | 고정 조건, 유형별 성공 수, 개선·퇴보 분포, 실패 단계, 질문별 사례(필터·펼치기, 질문 화면으로 이동) |

질문과 시점은 주소(`/?q=…&at=s2`)에 남아 공유·뒤로 가기가 된다. 상단(좁은 화면) 또는 사이드바의 **응답 상황**에서 정상·느린 응답·오류를 바꿔 로딩과 오류 화면을 확인할 수 있다.

## 구조

```
src/
  domain/        화면이 쓰는 타입(types.ts), 한국어 표기, 순수 로직(시점 간 변화, 평가 집계, 질문 대응)
  data-access/   RagDataSource 인터페이스와 예시 데이터 구현. UI는 이 인터페이스만 쓴다.
  sample-data/   예시 자료 전부(문서·사건·답변·평가). 실제 자료로 바꿀 때 지우는 곳.
  features/      ask(질문 비교), documents(수집 자료·문서 열람), evaluation(평가 결과)
  components/    앱 셸, 공통 UI
```

### 실제 API로 바꾸는 방법

1. `src/data-access/data-source.ts`의 `RagDataSource`를 구현하는 API 클라이언트를 만든다. 응답이 `src/domain/types.ts`와 다르면 클라이언트 안에서 변환한다.
2. `src/data-access/index.ts`에서 `dataSource`를 그 구현으로 바꾼다. `kind: "api"`이면 예시 데이터 안내와 응답 상황 선택이 사라진다.
3. `src/sample-data/`와 예시 질문 대응 로직(`domain/question-match.ts`)은 실제 질의응답이 연결되면 제거하거나 개발용으로만 남긴다.

`domain/types.ts`의 형태는 화면에 필요한 정보를 정리한 **제안**이며 확정된 API 명세가 아니다.

## 디자인 메모

- 색은 역할로만 쓴다: 뉴트럴(본문), 인디고(링크·선택), 기준선=시안 `#0891b2`, GraphRAG=바이올렛 `#7c3aed`(색각 이상 시뮬레이션 포함 구분 검증), 상태색(확인·보류·새로 확인·갱신·오류)은 항상 아이콘·문구와 함께 쓴다.
- 텍스트 토큰은 모두 WCAG AA(4.5:1) 이상이다.
- 전환·선택은 기본 라디오 입력 위에 만들어 화살표 키로 조작된다. 근거 시트는 Radix Dialog로 포커스 가두기·Esc 닫기·포커스 복귀를 처리한다.
- 애니메이션(Motion)은 운영체제의 동작 줄이기 설정을 따른다.
