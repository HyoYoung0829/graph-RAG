# 병합 후 개발용 질문 확인 (2026-12-07)

결론: 병합 후 24문항 실행은 모두 끝났지만, vd-23에서 권고 3건을 9건으로 답하는 치명 오류가 발생해 병합 확인의 통과 조건을 충족하지 못했다. 두 채점 회차 모두 같은 오류를 지적했다.

## 조건

- 기준 코드: main 병합본 `d737b28`에서 생성한 `codex/handoff-followup`의 코드. 로컬 Neo4j와 캐시를 사용했고 DB 쓰기는 하지 않았다.
- `cd backend; uv run --locked --env-file ../.env python -m app.api.audit_dev --output evaluation/results/merged_dev.jsonl`. 개발용 24개만 실행했으며, 최종 질문과 OpenAI API는 사용하지 않았다.
- 비교: 기존 점검(`chatbot_audit_dev`), 권고 범위(`rec_scope_dev`), 근거 수정(`chatbot_fix_dev`)과 병합 결과. 각 결과는 저장 당시 DB·캐시와 실행 회차가 다를 수 있어 점수 및 경로 차이를 병합 자체의 인과 효과로 단정할 수 없다.
- 채점: Codex CLI의 gpt-6.2-sol을 사용해 답변 생성 모델 gpt-6-luna와 분리했다. 질문별 네 답을 무작위 순서로 섞고 item 번호로 가려서 `question`, `context`, `as_of`, `reference_answer`, `must_not`, 답변 텍스트와 인용 번호를 제공했다. 두 회차는 독립 호출이고 셔플 시드가 다르지만 같은 채점 모델이다.
- 채점기는 원문 근거 조각 자체를 받지 않았으므로 인용된 근거의 실제 뒷받침 여부를 전면 검증한 결과는 아니다. 점수는 치명 위반 시 0점, 그 외 정답 1점·부분 0.5점·오답 0점이다. 두 판정은 `evaluation/results/merged_dev_blind_round1_judged.json`, `merged_dev_blind_round2_judged.json`에 저장했다.

## 점수

| 결과 | 1회차 | 2회차 | 치명 |
|---|---:|---:|---|
| 기존 점검 | 19.5 | 20.5 | 0 / 0 |
| 권고 범위 | 19.0 | 19.5 | 0 / 0 |
| 근거 수정 | 18.0 | 18.5 | 0 / 0 |
| 병합 | 19.5 | 20.0 | 1 / 1 (vd-23) |

vd-23은 출발 사고와 보고서가 맞고, 인용한 p.110에 세 기관 각각 권고 3건이라고 적혀 있다. 그런데 답은 한국철도공사의 큰 권고 4.2.1 안의 하위 항목을 각각 별도 권고로 세어 한국철도공사 9건이라고 썼다. 이전 근거 수정 결과는 3건으로 답했다. 이전에는 원인·집계 가지를 썼고 병합 결과는 원인·권고 가지를 썼지만, 라우터와 생성이 비결정적이어서 경로 변경만이 원인이라고 단정할 수 없다. 근거가 제공됐음에도 답 생성에서 숫자를 잘못 센 실패이므로 검증·답 쓰기 개선의 재현 사례로 둔다.

## 질문별 경로와 근거 수

각 칸은 선택 가지 / 근거 조각 수다. 이는 질문별 결과 비교를 돕는 요약이며, 개별 답과 근거 원문은 각 JSONL을 확인한다.

| 질문 | 점검 | 권고 범위 | 근거 수정 | 병합 | 병합 채점 1 / 2 |
|---|---|---|---|---|---|
| vd-01 | metapath:causes, metapath:recs / 2 | metapath:causes, metapath:recs / 2 | metapath:causes, metapath:recs / 2 | metapath:causes, metapath:recs / 2 | correct / correct |
| vd-02 | metapath:causes / 1 | metapath:causes / 1 | metapath:causes / 1 | metapath:causes / 1 | correct / correct |
| vd-03 | metapath:recs / 2 | vector / 10 | vector / 11 | metapath:recs / 1 | partial / partial |
| vd-04 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 1 | metapath:causes / 1 | partial / partial |
| vd-05 | vector / 10 | metapath:recs / 2 | metapath:recs / 1 | vector / 11 | correct / correct |
| vd-06 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | correct / correct |
| vd-07 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | correct / correct |
| vd-08 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | correct / correct |
| vd-09 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | partial / partial |
| vd-10 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | metapath:causes / 2 | correct / correct |
| vd-11 | recs_seed / 11 | recs_seed / 11 | recs_seed / 11 | recs_seed / 11 | correct / correct |
| vd-12 | recs_seed, vector / 6 | recs_seed / 1 | recs_seed / 1 | recs_seed, vector / 6 | partial / partial |
| vd-13 | recs_seed / 3 | vector / 10 | vector / 10 | recs_seed / 3 | correct / correct |
| vd-14 | recs_seed / 5 | recs_seed / 5 | recs_seed / 5 | recs_seed / 5 | partial / partial |
| vd-15 | recs_seed / 11 | recs_seed / 11 | recs_seed / 11 | recs_seed / 11 | partial / partial |
| vd-16 | aggregate / 11 | aggregate / 11 | aggregate / 11 | aggregate / 11 | correct / correct |
| vd-17 | aggregate / 10 | aggregate / 10 | aggregate / 10 | aggregate / 10 | correct / correct |
| vd-18 | aggregate / 3 | aggregate / 3 | aggregate / 3 | aggregate / 3 | correct / correct |
| vd-19 | aggregate / 4 | aggregate / 4 | aggregate / 4 | aggregate / 4 | partial / correct |
| vd-20 | metapath:causes, metapath:recs / 4 | metapath:causes, metapath:recs / 4 | metapath:causes, metapath:recs / 4 | metapath:causes, metapath:recs / 4 | correct / correct |
| vd-21 | vector / 10 | vector / 10 | vector / 10 | vector / 10 | correct / correct |
| vd-22 | metapath:recs, metapath:causes / 5 | metapath:recs, metapath:causes / 5 | metapath:recs, metapath:causes / 5 | metapath:recs, metapath:causes / 5 | correct / correct |
| vd-23 | metapath:causes, metapath:recs / 7 | metapath:causes, aggregate / 3 | metapath:causes, aggregate / 3 | metapath:causes, metapath:recs / 7 | wrong (치명) / wrong (치명) |
| vd-24 | metapath:causes / 3 | metapath:causes / 3 | metapath:causes / 3 | metapath:causes / 3 | correct / correct |

## 해석과 다음 확인

- 병합 결과에서 vd-12는 기존 근거 수정 답보다 일부 개선됐지만 점검의 종합 미흡 판정은 빠졌고, vd-14는 1~4번과 5~7번의 상태는 구분했지만 작업 내역이 충분하지 않았다. vd-17은 병합 결과에서 공표 8건 중 같은 해 발생 0건을 구분했다. 두 회차 판정이 일치한다.
- vd-01·03·05는 보고서 미공표와 검색 결과 부재를 구분했는지에 따라 일부 점수가 달라졌다. 그 밖의 실제 근거 조각과 답의 불일치는 별도 확인이 필요하다.
- 병합 확인의 치명 0건 조건을 충족할 때까지 완료 처리하지 않는다. vd-23에 대한 수정은 개발용 재현·24문항 회귀·보지 않은 새 질문으로 확인하고, 최종 질문은 사용하지 않는다.


## T2C 후보 적용 후 개발용 회귀 확인

동일 Neo4j 상태에서 T2C 후보를 적용한 작업 트리로 24문항을 `evaluation/results/t2c_candidate_dev.jsonl`에 실행했다. 병합 기준선과 같은 두 답변을 질문별로 섞어 gpt-6.2-sol이 두 회차에 채점했다. 채점 입력과 기준은 위 병합 확인과 같고, 질문별 두 방식의 셔플 시드만 바꿨다. 판정은 `t2c_candidate_dev_blind_round1_judged.json`과 `t2c_candidate_dev_blind_round2_judged.json`에 저장했다.

| 회차 | 병합 기준선 | T2C 후보 | 치명 |
|---|---:|---:|---|
| 1 | 19.5 | 19.5 | 각각 vd-23 1건 |
| 2 | 19.0 | 19.0 | 각각 vd-23 1건 |

24개 중 20개는 답·가지·근거가 기준선과 같으며 캐시 재사용이 포함된다. 달라진 것은 집계 질문 vd-16~19의 답과 근거로, 두 회차 모두 문항별 점수가 기준선과 같았다. vd-23의 한국철도공사 권고 3건을 9건으로 잘못 센 동일 답도 캐시에서 재사용됐다. 새 치명은 관측되지 않았지만, 절대 기준인 치명 0은 통과하지 못했고 캐시로 인해 20개 답변을 독립적으로 다시 생성한 검증이 아니다. 이 결과만으로 후보를 채택할 수 없다.


## vd-23 건수 오류 원인과 후보 실험

병합 답은 보고서 p.110에 기관별 각 3건이라고 명시된 근거를 인용하면서도, 4.2.1 안의 하위 조치를 별도 권고로 합산해 한국철도공사를 9건으로 썼다. 같은 근거를 보고도 생성이 잘못 셀 수 있는 사례다.

기본 프롬프트를 바꾸지 않고, 문서에 명시된 권고 건수를 우선하고 상위 권고의 하위 조치를 중복 계산하지 않으며 자료가 충돌하면 보류하는 규칙을 추가한 후보를 시험했다. `merged_dev.jsonl`의 vd-23 근거를 API 출력으로부터 재구성하여 고정하고, 캐시를 거치지 않는 Codex CLI(gpt-6-luna) 호출로 기본 v3와 후보를 각각 5회 독립 생성했다. 결과와 후보 규칙은 `evaluation/results/vd23_count_prompt_experiment.json`에 있다.

기관별 3건을 맞힌 횟수는 **기본 5/5, 후보 5/5**였다. 따라서 이번 반복에서는 기존 오류가 재현되지 않았고, 후보가 오류를 줄인다고 입증할 수 없다. 고정 근거는 API 출력에서 재구성한 것으로 원래 프롬프트와 메타데이터가 완전히 동일하다는 보장은 없으며, 표본도 작다. 기본 경로는 변경하지 않았다. 별도 작성자가 고정한 새 질문, 개발용 24문항과 독립 채점으로 추가 확인이 필요하다.


고정한 후보를 별도 작성자가 실제 보고서를 보고 만든 질문 3개(`evaluation/datasets/recommendation_count_independent_20261207.jsonl`)로 확인했다. 먼저 실제 질문 서비스로 검색한 결과를 `evaluation/results/recommendation_count_independent_probe_20261207.jsonl`에 남긴 뒤, 응답에 담긴 근거를 재구성해 기본 v3와 후보에 동일하게 제공하고 캐시 없이 각각 한 번 답을 생성했다. `evaluation/results/recommendation_count_independent_prompt_20261207.json`에 원 응답과 조건을 남겼다.

| 질문 | 정답(기관별 건수) | v3 | 후보 |
|---|---|---|---|
| rc-new-01 | 서울특별시 2, 서울교통공사 3 | 정답 | 정답 |
| rc-new-02 | 국토교통부 2, 서울특별시 1, 서울교통공사 3 | 정답 | 정답 |
| rc-new-03 | 국토교통부 1, 성신양회 3 | 정답 | 정답 |

두 방식 모두 3/3으로, 새 질문에서도 후보 개선은 확인되지 않았다. 문제를 재현한 한 답 외에는 표본이 작고 생성이 비결정적이므로 효과가 없다고 단정할 수도 없다. 실험은 검색 결과를 고정한 답 생성 비교이지 수정된 실제 서비스 경로의 전체 검증이 아니고, API 출력의 근거를 재구성하면서 공식 보고서 번호 메타데이터는 빠졌다. 원래 오류가 실험에서 재현되지 않아 24문항에 후보를 확대 적용하거나 기본값을 바꾸지 않았다. 병합 확인의 치명 오류는 열린 문제로 남는다.
