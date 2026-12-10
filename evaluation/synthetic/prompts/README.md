# 합성 후속 문서 생성 프롬프트 (synthetic-v0)

[합성 후속 문서 실험 계획](../../../docs/SYNTHETIC_FOLLOWUP_PLAN.md)의 담당자별 생성 프롬프트다. 생성 모델은 GPT Astra(Codex CLI). v0에서는 한도에 걸린 11건을 Claude Opus 5.5가 대신 썼다([v0 실행 결과](../../../docs/SYNTHETIC_FOLLOWUP_PLAN.md#v0-실행-결과-2026-12-04)).

## 실행 순서

```powershell
python evaluation/synthetic/scripts/extract_recommendations.py   # 권고 원문 → v0/recommendations.json
python evaluation/synthetic/scripts/make_config.py               # 연쇄·흠·날짜·판정 고정 → v0/config.json
python evaluation/synthetic/scripts/fill_prompts.py 01           # 계획서 프롬프트
python evaluation/synthetic/scripts/run_codex.py 01_plan         # 생성 (5시간 한도 95%에서 멈춤)
python evaluation/synthetic/scripts/check_responses.py 01_plan   # 검사 → v0/docs, v0/handoff
python evaluation/synthetic/scripts/fill_prompts.py next         # 앞 문서가 준비된 02·03·04 프롬프트
# 02_regulation·03_maintenance·04_inspection에 run_codex → check_responses → fill next를 되풀이
python evaluation/synthetic/scripts/fill_prompts.py 05           # 정답 작성 프롬프트
python evaluation/synthetic/scripts/run_codex.py 05_answer --effort high answers
python evaluation/synthetic/scripts/check_answers.py             # 형식·근거 검사 → v0/answers.jsonl
python evaluation/synthetic/scripts/make_review.py              # 사람 검수 페이지 → v0/review.html (커밋 안 함)
python evaluation/synthetic/scripts/build_eval_set.py           # 검수·수정 반영 → evaluation/datasets/rail_scenario_final_synthetic_v0.jsonl
```

v1 조직 기본 정보(2026-12-05 추가):

```powershell
cd backend; uv run python -m app.graph.places; cd ..          # 사고 제목의 장소·노선·운영기관 → data/reference/place_table.csv
python evaluation/synthetic/scripts/make_org_config.py         # 본부·단위·사람·바뀜·문서·흠 고정 → v1/config.json
python evaluation/synthetic/scripts/fill_org_prompts.py        # 06 프롬프트
$env:SYNTHETIC_SET = "v1"; python evaluation/synthetic/scripts/run_codex.py 06_org
python evaluation/synthetic/scripts/check_org.py               # 검사 → v1/docs, v1/checks/06_org.json
```

## 파일

| 파일 | 역할 | 받는 것 | 만드는 것 |
|---|---|---|---|
| `00_common.md` | 모든 생성 역할의 공통 규칙 (시스템 프롬프트 앞부분) | — | — |
| `01_plan.md` | 안전관리 담당 | 실제 보고서의 권고 원문 | 개선조치 계획서 + 인계 목록 |
| `02_regulation.md` | 규정 담당 | 인계 목록 중 규정 항목만 | 규정 개정 공문 |
| `03_maintenance.md` | 정비 담당 | 작업 지시 요약만 | 정비 작업 기록 |
| `04_inspection.md` | 점검 담당 | 정비 작업 기록 | 후속 점검 보고서 |
| `06_org.md` | 인사·총무 담당 (v1) | 설정이 정한 단위·관할·사람·연락처·바뀜 | 업무분장표, 비상연락망, 인사발령 |
| `05_answer.md` | 정답 작성자 | 완성된 합성 문서 전체, 평가 질문 | 실제+합성 기준 정답 |

## 지키는 것

- 생성 역할(01~04)에는 평가 질문, 그래프 스키마, 검색 방식, 실험 목적을 넣지 않는다. 각 역할은 표의 "받는 것"만 받는다.
- 일의 진행 모양(완료·끊김·실패 후 재조치·규정 개정·두 사고 묶음), 흠, 날짜, 판정은 모델이 고르지 않는다. 생성 전에 설정 파일에서 정하고 `{{업무지시}}`로 넣는다.
- `{{...}}` 자리는 스크립트가 채운다. 채운 프롬프트, 모델 이름, 응답 원문을 문서마다 그대로 저장한다.
- 모든 문서 첫 줄은 합성 자료 표시다. 실제 기관 이름이 나오더라도 실제 기록으로 오인되지 않게 한다.
