# 앞 문서 후보 본문 길이 실험 (2026-12-07)

**결론:** 본문을 300자에서 1,800자로 늘리는 변경은 채택할 근거가 없다. 한 사례에서 세 번씩 비교했을 때 기존 길이는 올바른 계획서만 3/3회, 긴 본문은 2/3회 골랐다. 긴 본문 한 회차는 실제로 이어받았다는 근거가 부족한 다른 계획서까지 함께 골랐다.

## 문제와 가설

기존 `followup-link-v1`에서 일지 `코레일-정비-2025-0888`은 중앙선 안전권고 계획서 `코레일-안전-2024-0716`을 이어야 하지만, 비슷한 화차 베어링 계획서 `코레일-안전-2024-0649`를 골랐다. 둘 다 기존 후보 여섯 개에 포함되어 있었다. `build_user`는 각 후보 본문의 앞 300자만 전달하여 조치 항목이 잘리는 경우가 있다. 본문을 길게 보여 주면 비교 근거가 늘어난다는 가설을 시험했다.

## 실험 방법

합성 후속 문서 원문과 기존 연결 결과의 **후보 번호만** 불러왔다. 기존 `SYSTEM`, `build_user`, 대상 일지와 앞 문서 후보 여섯 개의 순서는 유지하고, 후보 본문 길이만 300자와 1,800자로 달리했다. 각 조건을 3회 호출했고 회차마다 조건 순서를 고정 난수 시드(0, 1, 2)로 섞었다. Codex CLI `gpt-6-luna`, medium을 사용했다. 그래프 DB를 읽거나 쓰지 않았고 원래 결과 파일을 덮어쓰지 않았다. 원래 실행의 권고 후보 목록은 기록되어 있지 않아 이 시험에서는 빈 목록을 넣었다. 따라서 원래 연결 실행을 그대로 재현한 비교가 아니며, 300자와 1,800자 사이의 제한된 비교다. 출력에서 앞 문서만 평가했다. 모델이 빈 권고 후보에도 권고 번호를 생성한 회차가 있지만 이는 실험에서 사용하지 않았다.

각 호출의 원 응답과 시간: [결과 JSON](../../evaluation/results/followup_parent_candidate_length_20261207.json). 동일한 입력을 다시 만들려면 저장소 `backend`에서 다음 코드를 실행한다. 실행 시 Codex 구독 한도를 사용한다. 결과는 표준 출력에만 나오며 DB와 기존 결과를 바꾸지 않는다.

```python
import json, random
from app.answer.generate import CodexGenerator
from app.followup.docs import load_all
from app.followup.link import LINKS, SYSTEM, body, build_user

docs = {d.doc_no: d for d in load_all(('synthetic-v0',))}
rows = [json.loads(line) for line in LINKS.read_text(encoding='utf8').splitlines()]
row = next(r for r in rows if r['doc_no'] == '코레일-정비-2025-0888')
doc = docs[row['doc_no']]
candidates = [docs[n] for n in row['doc_candidates']]
gen = CodexGenerator(timeout=180)
for rep in range(3):
    variants = [300, 1800]
    random.Random(rep).shuffle(variants)
    for length in variants:
        user = build_user(doc, [], candidates)
        if length != 300:
            for d in candidates:
                user = user.replace(body(d, 300).replace('\n', ' '),
                                    body(d, length).replace('\n', ' '))
        print(rep + 1, length, gen(SYSTEM, user).text, flush=True)
```

## 결과와 해석

| 후보 본문 | 올바른 계획서만 선택 | 올바른 계획서와 다른 계획서 동시 선택 |
|---|---:|---:|
| 300자 | 3/3 | 0/3 |
| 1,800자 | 2/3 | 1/3 |

긴 본문을 제공한 두 번째 회차는 두 계획서 모두 축상발열 검지설비를 다룬다는 이유로 골랐다. 공통 주제만으로 선행 관계를 확정하면 다른 사고의 권고가 후속 문서로 전파될 수 있다. 기존 결과의 선택 오류도 모델과 입력의 변동을 포함하므로, 본문 길이만을 원인으로 단정할 수 없다. 원본 한 건을 고치는 사례 선정 후 실험했기 때문에 일반화할 수 없고, 더 긴 본문이 나쁘다고 결론 내릴 수도 없다.

0891 점검표는 이 일지를 이어받으므로 잘못된 계획서 권고가 퍼지는 현상과 연결된다. 0752의 다른 연쇄 작업 누락은 문서 일부가 두 연쇄를 실제로 다루는 문제라, 두 계획서를 무조건 하나만 고르도록 제한해서는 안 된다. 범위 미확인 8개 연결은 네 문서에서 나왔고, 그중 267355 점검표는 원문에 없는 인용이 걸러졌으며 267918의 두 문서는 관련 없는 권고만 후보로 주어져 빈 목록을 냈다. 이들은 각각 다른 원인이므로 본문 길이만 바꾸어 해결했다고 볼 수 없다.

## 다음 검증 조건

실제 권고 후보를 포함한 전체 추출 경로에서 선행 문서 선택을 반복 측정한다. 공통 주제와 실제 이어받은 근거를 구별하고, 여러 연쇄를 정말 다루는 문서는 복수 선택할 수 있게 해야 한다. 수정 내용과 결과를 보지 않은 별도 작성자가 원문만 보고 신규 사례를 고정하고, 기존 `app.followup.check`의 앞 문서 정확도와 보고서 연결·권고 범위 정밀도/재현율을 같은 DB 조건에서 비교한다. 이후 개발용 24문항과 독립 질문을 인계 문서의 기준대로 평가하기 전까지 운영 경로와 DB에는 적용하지 않는다. 최종 평가 문항은 사용하지 않았다.
