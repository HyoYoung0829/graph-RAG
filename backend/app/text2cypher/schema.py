"""Text2Cypher 모델에 주는 그래프 설명. 고정 설명에 지금 그래프의 값 목록(장소, 기관, 원인 유형 등)을 붙인다.

값 목록을 주는 이유: 질문의 "도담역", "철도공사", "신호 문제"를 그래프의 정확한 값('도담역', '한국철도공사',
'신호·통신')으로 옮기게 하려는 것이다. 목록에 없는 값을 지어 넣으면 결과가 비기 때문이다.
"""
from __future__ import annotations

STATIC = """[그래프 구조] Neo4j. 철도사고 조사보고서 158건에서 만든 그래프다.

노드와 속성
- Report: 조사보고서 한 건. report_id(6자리 숫자 문자열, 예 '268424'), title, report_no(예 'ARAIB/R 2026-5'),
  report_kind('중간' 또는 '최종'), published_date(공개일 'YYYY-MM-DD'), accident_date(발생일 'YYYY-MM-DD')
- Incident: 사고 한 건. 중간·최종 보고서가 같은 사고를 다루면 하나로 묶었다. incident_id('I'+6자리, 예 'I245743'),
  accident_date, accident_type, freight(화물열차 사고면 true), title, line(제목의 노선 표기), operator(운영기관)
- Cause: 보고서가 결정한 원인. cause_id('보고서ID:C번호', 예 '269581:C1'), kind('주원인' 또는 '기여요인'), text,
  types(원인 유형 목록, 중심 유형이 첫째), equipment(원인 문장에 나온 설비 이름 목록)
- Recommendation: 안전권고 한 건. rec_id('보고서ID:R번호'), number(예 '4.1.1', 없으면 ''), text, urgent(긴급권고면 true)
- Organization: 권고를 받은 기관 또는 노선 운영기관. name(지금 이름. 옛 이름은 TO 관계의 raw_name에 있다)
- Place: 사고 장소(역·차량기지·신호소·건널목). name(예 '용산역'), kind
- Line: 노선. line_id('운영기관 노선명', 예 '한국철도공사 경원선', '부산교통공사 1호선'), name
- Vehicle: 사고에 관련된 열차. train_no(예 '3223'), train_type, model(형식·번호 원문, 예 'EL8508호'), formation,
  role('사고 열차', '충돌 상대', '구원 열차', '기타'. 충돌 사고에서는 믿기 어려우니 거르는 데 쓰지 않는다)
- VehicleClass: 차량 계열. name(예 '8500호대 기관차', 'KTX-산천')
- CauseType: 원인 유형. name

관계
- (Report)-[:ABOUT]->(Incident)
- (Report)-[:FOUND_CAUSE]->(Cause), (Report)-[:ISSUED]->(Recommendation)
- (Recommendation)-[:TO {raw_name}]->(Organization)
- (Recommendation)-[:ADDRESSES {basis}]->(Cause)   권고가 직접 다루는 원인
- (Cause)-[:OF_TYPE {rank}]->(CauseType)          rank 1이 중심 유형
- (Incident)-[:AT]->(Place), (Incident)-[:ON_LINE]->(Line)-[:OPERATED_BY]->(Organization)
- (Report)-[:INVOLVED]->(Vehicle)-[:OF_CLASS]->(VehicleClass)
- (Cause|Recommendation|Vehicle)-[:EVIDENCE]->(Chunk)  원문 조각. Chunk.page_start가 쪽 번호

알아둘 점
- 원인·권고·차량은 사고가 아니라 보고서에 붙는다. 중간보고서에는 원인·권고가 대개 없다.
- 보고서 번호는 늘 'ARAIB/R 연도-번호' 형식이다. 질문이 'ARAIB 2024-1', '2024-1 보고서'처럼 줄여 말해도 report_no = 'ARAIB/R 2024-1'로 쓴다.
- "공개"는 Report.published_date, "발생"은 Incident.accident_date(또는 Report.accident_date)다.
- 기관 이름은 지금 이름으로 모았다(서울메트로 → '서울교통공사', 한국철도시설공단 → '국가철도공단', 코레일 → '한국철도공사').
- 구간 사고("북영천-화산역 사이")는 양쪽 역이 모두 Place로 붙어 있다.
- 그래프에 없는 것: 권고 이행 기록, 담당자, 정비 기록, 민원, 피해액, 조사 결과(사실 정보)의 세부 내용."""


def value_lists(drv) -> str:
    q = {
        "사고 종류(accident_type)": "MATCH (i:Incident) WHERE i.accident_type IS NOT NULL RETURN DISTINCT i.accident_type AS v ORDER BY v",
        "원인 유형(CauseType.name)": "MATCH (k:CauseType) RETURN k.name AS v ORDER BY v",
        "열차 종류(Vehicle.train_type)": "MATCH (v:Vehicle) RETURN DISTINCT v.train_type AS v ORDER BY v",
        "차량 계열(VehicleClass.name)": "MATCH (k:VehicleClass) RETURN k.name AS v ORDER BY v",
        "기관(Organization.name)": "MATCH (o:Organization) RETURN o.name AS v ORDER BY v",
        "노선(Line.line_id)": "MATCH (l:Line) RETURN l.line_id AS v ORDER BY v",
        "장소(Place.name)": "MATCH (p:Place) RETURN p.name AS v ORDER BY v",
    }
    out = []
    with drv.session() as s:
        for name, cy in q.items():
            vals = [r["v"] for r in s.run(cy).data()]
            out.append(f"- {name}: " + ", ".join(f"'{v}'" for v in vals))
    return "[값 목록] 조건에는 아래 값을 글자 그대로 쓴다.\n" + "\n".join(out)


# 업무 용어집 (t2c-v4, 2026-12-06). 철도 안전 업무에서 흐린 말을 어떤 조건으로 읽는지 정한다.
# 질문 하나하나의 정답이 아니라 업무 상황 단위의 일반 규칙만 적는다. 개발용 질문으로만 효과를 보고,
# 최종 질문 결과를 보고 고치지 않는다.
# (t2c-v3는 이 용어집을 넣으려다 수정이 적용되지 않은 채 돌았다. 규칙 5만 바뀐 실행이다.)
GLOSSARY = """[업무 용어집] 질문의 말은 아래 뜻을 먼저 따른다. 따른 뜻은 interpretation에 밝힌다.
- 기간을 가리키는 말(이번 분기, 이번 달, 올해)이 통계·건수·회의 자료에 쓰이면, 조사보고서가 그 기간에 공개된 것
  (Report.published_date)으로 센다. 조사 업무의 실적은 공개된 보고서로 집계하기 때문이다.
  "언제 일어났나"처럼 사고 자체의 시점을 물을 때만 발생일(Incident.accident_date)을 쓴다.
- "최근": 기간을 따로 말하지 않으면 기준일부터 5년 동안 발생한 사고. 기준일까지 공개된 보고서만 쓴다.
- "N년 이후", "N년부터", "N년 이래": N년 1월 1일부터(N년을 포함한다. 2026-12-07 사용자 결정).
- 사고 종류가 '탈선·충돌'처럼 둘이 겹친 사고는 탈선에도, 충돌에도 각각 들어간다(2026-12-07 사용자 결정). 탈선 사고는 '탈선'으로 적는다
  (코드가 '탈선·충돌' 사고까지 넣어 센다). 복합 값은 질문이 그 복합 종류를 그대로 말할 때만 쓴다.
- "권고가 나온 사고", "권고를 받은 보고서": 그 보고서에 안전권고가 하나 이상 있는 것(recommendation_required).
  사고 수는 권고 수가 아니라 서로 다른 사고 수다.
- "이런 유형", "같은 유형", "비슷한 사고": 앞 맥락 사고의 사고 종류(accident_type)와 열차 종류(화물 여부 freight)가
  같은 사고. 장소나 노선으로 좁히지 않는다.
- 차량·설비를 "사용하게 될 노선"이나 "그 노선": 그 차량 종류가 특정 노선에 묶여 있지 않으면(화물열차, 일반 여객열차는
  여러 노선을 다닌다) 노선 하나로 좁히지 않고, 그 차량 종류의 사고 전체로 찾는다. 노선이 정해진 차량(도시철도 등)일 때만 노선으로 거른다.
- "사고원인", "원인": 주원인(Cause.kind = '주원인'). "기여요인", "모든 원인"이라고 할 때만 기여요인까지 낸다.
- "사고 몇 건": 서로 다른 Incident 수. 중간·최종 보고서가 같은 사고를 다루면 1건이다.
- 앞 질문을 잇는 말("각각", "그중", "정리해봐", 대상이 생략된 질문): 앞 질문의 기간·대상 조건을 그대로 이어받는다.
- 권고의 이행·해결 여부, 담당자, 정비 날짜, 민원은 그래프에 없다. 그런 질문이면 권고·사고처럼 그래프에 있는 부분만 조회한다."""


def describe(drv) -> str:
    return STATIC + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
