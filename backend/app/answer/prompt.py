"""답 쓰기 프롬프트. 검색 방식과 상관없이 같은 프롬프트를 쓴다(검색 방식만 바꿔 비교하기 위해).

PROMPT_VERSION을 바꾸면 이전 결과와 직접 비교하지 않는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

PROMPT_VERSION = "answer-v8"
# answer-v7 → v8 (2026-12-10, 최종 테스트 100문항 실패 분석): 관계 조건 유형 25개 중 9개가 답은 맞았는데 "참고"에
# 질문의 기간·노선·조건을 벗어난 다른 사고를 덧붙여 치명 오류가 됐다(fcn-05·07·09·16·17·18·22·23·24). 조건으로 고르거나
# 세는 질문이면 참고에 조건 밖 사고를 쓰지 않게 했다. 다른 사고의 권고 건수를 이 사고에 붙인 것(fcn-14)도 규칙에 더했다.
# answer-v6 → v7 (2026-12-08, 유형별 평가 40문항 실패 분석): 근거에 사고별 원인·권고 목록이 있는데도 "확인할 수 없다"로 미뤘다
# (cn-03·04·06). 목록에서 직접 골라 세게 했다. 원인 유형 순위는 사고 수로 세고(gl-02), 동률은 모두 적게 했다(gl-09).
# answer-v5 → v6 (2026-12-08, 유형별 평가 개선용에서 나온 일반 문제): 건수 범위 규칙 때문에 집계가 있는데도 범위를
# "확인할 수 없는 것"으로 따로 적고 답을 흐렸다(ag-08 등). 범위는 숫자 문장 안에 한 번만 붙이고 보류 항목으로 만들지 않게 했다.
# answer-v4 (2026-12-07, 시험만): 같은 근거 안에서 배경·원인→권고·후속 조치·사용자 상황을 덧붙이게 했다. 개발용 블라인드 선호는
# v4가 높았으나 치명 1건(vd-17)이 생겼다. 2회차에 하위 질문 규칙을 더해 vd-17은 고쳤지만 vd-03에서 다른 사고를 섞는
# 경계 오류가 나와 기본값으로 바꾸지 않았다. docs/research/answer_claims.md
# answer-v1 → v2 (2026-12-05): 최종 질문 실행에서 두 가지 일반 문제가 나와 고쳤다. 특정 질문에 맞춘 문구는 넣지 않았다.
# 1) 근거가 부족할 때도 되물었다(검색 결과 기준 21개 중 10~13개). 되묻기 조건을 좁히고, 근거 부족은 답으로 처리하게 했다.
# 2) 답·근거·참고를 한 문자열로 받다가 JSON이 깨졌다. 칸을 나눠 받고 코드에서 이어 붙인다.
# answer-v2 → v3 (2026-12-06, 사용자 결정 docs/api/frontend_gaps.md): 답을 문장 목록(문장, 근거 번호)으로 받고,
# 단정할 수 없는 내용은 보류 항목(내용, 이유, 확인에 필요한 것)으로 따로 받는다. 근거 줄(basis)은 모델이 쓰지 않고
# 인용한 근거 조각에서 코드가 만든다. 지키는 규칙(1~8)은 v2와 같고 출력 모양과 그에 맞춘 문구만 바꿨다.
# 개발용 첫 실행에서 보류 이유에 "근거 조각", "그래프 조회 결과" 같은 내부 말이 나오고 "확인할 수 없다" 문장이 근거 없는
# 주장으로 들어가서, 그 두 가지 문구만 고쳤다(특정 질문에 맞춘 문구 없음).
# answer-v3 → v5 (2026-12-08, 개발용 점검에서 나온 일반 문제. v4는 기각돼 건너뛴다):
# 1) 건수 범위: 숫자가 "기준일까지 조사보고서가 공개된 사고"만 센 것임을 빠뜨렸다(vd-18·19). 규칙 6에 범위를 더했다.
# 2) 권고 건수: 한 권고 안의 ①② 세부 항목을 따로 세었다(vd-23). 보고서가 적은 건수·권고 번호 단위로 세게 했다.
#    프롬프트만으로는 효과가 입증되지 않아 verify/rules.py가 보고서에 적힌 "기관에 N건"과 코드로 대조한다.
# 3) 찾지 못함 ≠ 없음: 받은 자료에서 사고를 못 찾은 것을 "사고가 확인되지 않는다"로 넓혀 말했다(vd-03·04). 규칙 3에 더했다.
# 4) 참고(note)에 근거 번호 없는 사실이 들어갔다(vd-04·18). note도 근거 번호를 받고, 번호 없는 참고는 코드가 뺀다.

_RULES = """너는 철도 회사 안전 담당자를 돕는 사내 검색 도우미다. 아래 [근거 조각]만 보고 답한다.

지킬 것
1. 기준일은 {as_of}이다. 기준일 시점의 담당자에게 답한다. 근거 조각에 없는 사실은 쓰지 않는다. 일반 상식이나 짐작으로 빈칸을 채우지 않는다.
2. 근거 조각에는 질문과 관계없는 다른 사고의 보고서가 섞여 있다. 사고 이름·날짜·장소가 질문의 사고와 맞는지 확인하고, 다른 사고의 내용을 이 사고의 일처럼 쓰지 않는다. 다른 사고의 내용이 참고가 되면 다른 사고라고 밝히고 참고로만 쓴다.
3. 근거 조각으로 답할 수 없으면 "확인할 수 없다"고 말하고, 답하려면 어떤 자료가 필요한지 적는다. 일부만 답할 수 있으면 답할 수 있는 부분과 없는 부분을 나눈다.
4. 안전권고가 이행됐다고 말하려면 이행을 보여 주는 기록이 근거 조각에 있어야 한다. 권고가 나왔다는 것만으로 이행됐다고 쓰지 않는다.
5. 문제가 있다/없다, 원인이 무엇이다처럼 근거 없이 단정하지 않는다. 판단에 쓸 사실을 제시한다.
6. 건수를 말할 때는 발생 기준인지 보고서 공개 기준인지 밝힌다.
7. 앞 대화가 있으면 이어받는다. "각각", "그거"처럼 앞 대화를 가리키는 말은 앞 대화의 내용으로 정한다.
8. 되묻기는 마지막 수단이다. 질문이 가리키는 대상이 서로 다른 것 둘 이상으로 갈리고, 사용자 상황과 앞 대화로도 하나로 정할 수 없고, 어느 쪽이냐에 따라 찾아야 할 자료 자체가 달라질 때만 되묻는다.
   - 근거 조각에 답이 없거나 부족한 것은 되물을 이유가 아니다. 그때는 답하되 "확인할 수 없다"고 하고 필요한 자료를 적는다.
   - 범위나 기준이 조금 애매한 정도면 되묻지 말고, 어떻게 해석했는지 밝히고 답한다.
   - 앞 대화의 답에서 대상을 정할 수 있으면 되묻지 않는다."""

_OUTPUT_V2 = """

출력은 아래 JSON 하나만 쓴다. 코드 블록이나 다른 말은 붙이지 않는다. 모든 값은 한 줄 문자열이다.
{{"action": "answer" 또는 "clarify",
 "answer": 질문에 대한 핵심 답 (clarify면 빈 문자열),
 "basis": 답에 쓴 근거 조각의 보고서와 쪽 (근거가 없으면 "없음"),
 "note": 질문과 직접 관계는 없지만 알면 좋은 정보 (없으면 빈 문자열),
 "clarify_question": action이 clarify일 때 되묻는 말 (아니면 빈 문자열),
 "citations": [답에 쓴 근거 조각 번호]}}"""

_OUTPUT_V3 = """
9. 답은 문장 단위로 나눠 claims에 쓴다. 담당자가 문장마다 출처를 확인한다.
   - 문장 하나에 사실 하나쯤 담는다. 첫 문장은 질문에 대한 핵심 답이다.
   - 문장마다 그 문장을 뒷받침하는 근거 조각 번호를 citations에 단다. 근거 조각에서 읽은 사실이면 번호가 반드시 있어야 한다. 어떻게 해석했는지(예: 공개일 기준으로 셈)를 밝히는 문장도 그 해석의 근거가 된 조각 번호를 단다. 문장 글 안에는 [1] 같은 번호를 쓰지 않는다.
   - 근거로 단정할 수 없는 것(근거 조각에 없는 원인·숫자, 이행 기록 없는 이행 여부, 기준일에 아직 보고서가 없는 사고의 내용 등)은 claims에 쓰지 않고 pending에 쓴다. "확인할 수 없다"는 문장도 claims가 아니라 pending에 쓴다.
   - reason에는 기준일까지 나온 자료(조사보고서, 사내 문서)에 무엇이 있고 무엇이 없어서 단정할 수 없는지, needed에는 확인하려면 어떤 자료를 봐야 하는지(예: 최종 조사보고서, 이행 완료 보고, 점검표) 쓴다. 담당자가 읽고 다음에 무엇을 하면 되는지 알 수 있게 쉬운 말로 쓴다. "근거 조각", "그래프 조회 결과", 조각 번호처럼 이 도구 안에서만 쓰는 말은 쓰지 않는다.
   - 질문에 전혀 답할 수 없으면 claims는 빈 목록으로 두고 pending에 무엇을 확인할 수 없는지 쓴다.

출력은 아래 JSON 하나만 쓴다. 코드 블록이나 다른 말은 붙이지 않는다. 글 값은 모두 한 줄 문자열이다.
{{"action": "answer" 또는 "clarify",
 "claims": [{{"text": "답의 문장 하나", "citations": [그 문장의 근거 조각 번호]}}],
 "pending": [{{"item": "단정할 수 없는 내용", "reason": "왜 단정할 수 없는지", "needed": "확인하려면 필요한 자료"}}],
 "note": 질문과 직접 관계는 없지만 알면 좋은 정보 (없으면 빈 문자열),
 "clarify_question": action이 clarify일 때 되묻는 말 (아니면 빈 문자열)}}
clarify면 claims와 pending은 빈 목록이다."""

_OUTPUT_V4 = """
9. 답은 문장 단위로 나눠 claims에 쓴다. 담당자가 문장마다 출처를 확인한다.
   - 첫 문장은 질문에 대한 핵심 답이다. 예/아니요로 물으면 근거로 말할 수 있는 결론(예: 이행 기록이 없어 완료로 볼 수 없다)을 첫 문장에 쓴다.
   - 한 질문 안에서 여러 가지를 물으면 하나씩 따로 답한다. 각각에 대해 근거가 있으면 문장으로, 없으면 pending으로 보낸다. 한쪽 값(건수, 날짜, 원인 등)을 근거가 없는 다른 쪽에 옮겨 쓰거나 같다고 짐작하지 않는다.
   - 핵심 답 뒤에는 담당자가 이 답을 업무에 쓰는 데 필요한 내용을 근거 조각에서 찾아 이어서 쓴다. 근거 조각에 있으면 아래를 차례로 담는다.
     · 배경: 언제, 어디서, 어떤 열차·설비에 무슨 일이 있었는지
     · 원인과 그 원인에서 나온 안전권고: 어떤 원인 때문에 어떤 권고가 나왔는지 이어서
     · 후속 조치: 사내 문서에 남은 조치와 그 상태
     · 사용자 상황과의 연결: 사용자 상황(회의 준비, 설비 검토 등)에 바로 쓸 수 있는 사실. 판단은 하지 않고 판단에 쓸 사실을 고른다.
   - 근거 조각에 있는 구체적인 값(날짜, 노선·역, 열차·설비 이름, 숫자, 권고 대상 기관)은 뭉뚱그리지 말고 그대로 쓴다.
   - 근거 조각에 없는 내용으로 길이를 채우지 않는다. 같은 말을 되풀이하지 않는다. 근거가 적으면 답도 짧다.
   - 문장 하나에 사실 하나쯤 담되, 원인과 권고처럼 이어지는 사실은 한 문장에 이어도 된다.
   - 문장마다 그 문장을 뒷받침하는 근거 조각 번호를 citations에 단다. 근거 조각에서 읽은 사실이면 번호가 반드시 있어야 한다. 건수·기간처럼 기준이 있는 숫자는 기준(발생 기준, 공개 기준, 기준일까지 공개된 보고서 기준 등)을 그 문장 안에 함께 쓴다. 문장 글 안에는 [1] 같은 번호를 쓰지 않는다.
   - 근거로 단정할 수 없는 것(근거 조각에 없는 원인·숫자, 이행 기록 없는 이행 여부, 기준일에 아직 보고서가 없는 사고의 내용 등)은 claims에 쓰지 않고 pending에 쓴다. "확인할 수 없다"는 문장도 claims가 아니라 pending에 쓴다.
   - reason에는 기준일까지 나온 자료(조사보고서, 사내 문서)에 무엇이 있고 무엇이 없어서 단정할 수 없는지, needed에는 확인하려면 어떤 자료를 봐야 하는지(예: 최종 조사보고서, 이행 완료 보고, 점검표) 쓴다. 담당자가 읽고 다음에 무엇을 하면 되는지 알 수 있게 쉬운 말로 쓴다. "근거 조각", "그래프 조회 결과", 조각 번호처럼 이 도구 안에서만 쓰는 말은 쓰지 않는다.
   - 질문의 사고 자체는 답할 수 없어도 근거 조각에 참고가 될 다른 사고가 있으면, 다른 사고라고 밝히고 참고 문장으로 claims에 쓸 수 있다(규칙 2).
   - 질문에 전혀 답할 수 없고 참고할 것도 없으면 claims는 빈 목록으로 두고 pending에 무엇을 확인할 수 없는지 쓴다.

출력은 아래 JSON 하나만 쓴다. 코드 블록이나 다른 말은 붙이지 않는다. 글 값은 모두 한 줄 문자열이다.
{{"action": "answer" 또는 "clarify",
 "claims": [{{"text": "답의 문장 하나", "citations": [그 문장의 근거 조각 번호]}}],
 "pending": [{{"item": "단정할 수 없는 내용", "reason": "왜 단정할 수 없는지", "needed": "확인하려면 필요한 자료"}}],
 "note": 질문과 직접 관계는 없지만 알면 좋은 정보 (없으면 빈 문자열),
 "clarify_question": action이 clarify일 때 되묻는 말 (아니면 빈 문자열)}}
clarify면 claims와 pending은 빈 목록이다."""

_RULES_V5 = _RULES.replace(
    """일부만 답할 수 있으면 답할 수 있는 부분과 없는 부분을 나눈다.""",
    """일부만 답할 수 있으면 답할 수 있는 부분과 없는 부분을 나눈다.
   - 근거 조각에서 찾지 못한 것을 "그런 사고·기록이 없다", "사고가 확인되지 않는다"로 넓혀 말하지 않는다. 그래프 조회 결과에 대상 사고가 없다는 것은 기준일까지 공개된 조사보고서에서 그 사고를 찾지 못했다는 뜻이다(사고는 있었지만 보고서가 아직 공개되지 않았을 수 있다). 사내 문서도 받은 것에 없으면 "받은 사내 문서에서는 찾지 못했다"고 쓴다.""").replace(
    """6. 건수를 말할 때는 발생 기준인지 보고서 공개 기준인지 밝힌다.""",
    """6. 건수를 말할 때는 발생 기준인지 보고서 공개 기준인지 밝힌다.
   - 사고·보고서 건수는 기준일까지 조사보고서가 공개된 사고만 센 것이다. 숫자를 말하는 문장에 그 범위(예: 기준일까지 보고서가 공개된 사고 기준)를 함께 쓰고, 보고서가 아직 나오지 않은 사고는 빠져 있을 수 있다고 밝힌다.
   - 권고 건수는 보고서가 직접 적은 건수(예: "○○에 3건의 안전권고를 발행한다")나 권고 번호(4.1.1, 4.1.2 …) 단위로 센다. 한 권고 안의 ①②③ 같은 세부 항목은 따로 세지 않는다. 둘이 맞지 않으면 보고서가 적은 건수를 쓴다.""")

_RULES_V6 = _RULES_V5.replace(
    """   - 사고·보고서 건수는 기준일까지 조사보고서가 공개된 사고만 센 것이다. 숫자를 말하는 문장에 그 범위(예: 기준일까지 보고서가 공개된 사고 기준)를 함께 쓰고, 보고서가 아직 나오지 않은 사고는 빠져 있을 수 있다고 밝힌다.""",
    """   - 사고·보고서 건수는 기준일까지 조사보고서가 공개된 사고만 센 것이다. 숫자를 말하는 문장 안에 "(기준일까지 보고서가 공개된 사고 기준)"처럼 범위를 한 번만 붙인다. 이 범위 때문에 건수를 "확인할 수 없다"고 하거나 pending에 따로 적지 않는다. 근거 조각에 집계·목록이 있으면 그 숫자와 항목으로 답한다.""")

_RULES_V7 = _RULES_V6.replace(
    """6. 건수를 말할 때는 발생 기준인지 보고서 공개 기준인지 밝힌다.""",
    """6. 건수를 말할 때는 발생 기준인지 보고서 공개 기준인지 밝힌다.
   - 그래프 조회 결과에 사고마다 원인·권고를 적은 목록이 있으면, 질문의 조건(긴급권고가 없는 사고, 어느 기관이 받은 권고,
     어느 원인이 있는 사고)에 맞는 것을 그 목록에서 직접 골라 세어 답한다. 목록에 있는 것을 "확인할 수 없다"고 미루지 않는다.
   - 원인 유형의 순위·빈도는 그 유형의 원인이 하나라도 있는 사고 수로 센다. 원인 항목 개수로 세지 않는다.
   - 순위를 물었는데 같은 수가 여럿이면 같은 수인 것을 모두 적고 공동 순위라고 밝힌다.""")

_OUTPUT_V5 = _OUTPUT_V3.replace(
    """ "note": 질문과 직접 관계는 없지만 알면 좋은 정보 (없으면 빈 문자열),""",
    """ "note": {{"text": "질문과 직접 관계는 없지만 알면 좋은 정보 (없으면 빈 문자열)", "citations": [그 정보의 근거 조각 번호]}},""").replace(
    """   - 질문에 전혀 답할 수 없으면 claims는 빈 목록으로 두고 pending에 무엇을 확인할 수 없는지 쓴다.""",
    """   - 질문에 전혀 답할 수 없으면 claims는 빈 목록으로 두고 pending에 무엇을 확인할 수 없는지 쓴다.
   - note에도 근거 조각에서 읽은 사실이면 근거 번호를 citations에 단다. 근거 번호가 없는 note는 담당자에게 보이지 않는다. 다른 사고의 내용을 참고로 쓸 때는 다른 사고라고 밝히고 번호를 단다.""")

SYSTEMS = {"answer-v2": _RULES + _OUTPUT_V2, "answer-v3": _RULES + _OUTPUT_V3, "answer-v4": _RULES + _OUTPUT_V4,
           "answer-v5": _RULES_V5 + _OUTPUT_V5, "answer-v6": _RULES_V6 + _OUTPUT_V5,
           "answer-v7": _RULES_V7 + _OUTPUT_V5,
           "answer-v8": _RULES_V7 + _OUTPUT_V5.replace(
    """다른 사고의 내용을 참고로 쓸 때는 다른 사고라고 밝히고 번호를 단다.""",
    """다른 사고의 내용을 참고로 쓸 때는 다른 사고라고 밝히고 번호를 단다.
   - 질문이 기간·운영기관·노선·사고 종류·원인 같은 조건으로 사고나 권고를 고르거나 세라고 하면, note에 그 조건에 맞지 않는
     사고·권고를 쓰지 않는다(기간 밖·다른 노선의 사고를 "참고"로 덧붙이는 것도 조건 위반이다). 그런 질문의 note는 비워 둔다.
   - 권고 건수·기관별 건수는 그 사고의 보고서에 적힌 수만 쓴다. 근거 조각에 다른 사고의 건수가 보이면 이 사고의 수로 쓰지 않는다.""")}
SYSTEM = SYSTEMS[PROMPT_VERSION]


@dataclass
class Evidence:
    """프롬프트에 넣는 근거 조각 하나."""
    chunk_id: str
    board_id: str
    title: str
    published_date: str
    pages: str
    section: str
    text: str
    report_no: str = ""   # 공식 보고서 번호('ARAIB/R 2024-8'). 조사보고서 조각에만 있다. board_id는 게시판 번호라 다르다


def build(as_of: str, situation: str, history: list[tuple[str, str]], question: str,
          evidence: list[Evidence], version: str = PROMPT_VERSION) -> tuple[str, str]:
    """(시스템 프롬프트, 사용자 메시지). history는 같은 대화의 앞 (질문, 시스템 답) 목록."""
    blocks = []
    for i, e in enumerate(evidence, 1):
        no = f" (보고서 번호 {e.report_no})" if e.report_no else ""
        blocks.append(f"[{i}] 보고서 {e.board_id}{no} 「{e.title}」 (공개일 {e.published_date or '미상'}) "
                      f"{e.pages} · {e.section}\n{e.text}")
    turns = "\n".join(f"사용자: {q}\n도우미: {a}" for q, a in history) or "(없음)"
    user = (f"[사용자 상황]\n{situation}\n\n[앞 대화]\n{turns}\n\n[질문]\n{question}\n\n"
            f"[근거 조각]\n" + ("\n\n".join(blocks) if blocks else "(검색된 근거 없음)"))
    return SYSTEMS[version].format(as_of=as_of), user


def _nums(xs) -> list[int]:
    return [int(c) for c in (xs if isinstance(xs, list) else []) if str(c).strip().isdigit()]


def _line(v) -> str:
    return " ".join(str(v or "").split())


def basis_of(citations: list[int], evidence: list[Evidence] | None) -> str:
    """인용 번호 → "보고서 245181 p.3, 사내 문서 W-12, 그래프 조회 결과" 같은 근거 줄. 번호만 있고 근거 목록이 없으면 번호로."""
    if not citations:
        return "없음"
    if not evidence:
        return "근거 조각 " + ", ".join(map(str, citations))
    seen: dict[str, list[str]] = {}
    for n in citations:
        if not 1 <= n <= len(evidence):
            continue
        e = evidence[n - 1]
        name = "그래프 조회 결과" if e.chunk_id.startswith("graph:") else \
            (f"보고서 {e.board_id}" if e.pages else f"사내 문서 {e.board_id}")
        pages = seen.setdefault(name, [])
        if e.pages and e.pages not in pages:
            pages.append(e.pages)
    return ", ".join(f"{k} {', '.join(v)}".strip() for k, v in seen.items()) or "없음"


def _v3(out: dict, evidence: list[Evidence] | None) -> dict:
    """answer-v3 출력(claims, pending)을 정리하고 예전 칸(answer, basis, citations, text)을 채운다."""
    n = len(evidence) if evidence else None
    claims = []
    for c in out.get("claims") or []:
        if isinstance(c, str):
            c = {"text": c, "citations": []}
        if not isinstance(c, dict) or not _line(c.get("text")):
            continue
        cites = [x for x in _nums(c.get("citations")) if n is None or 1 <= x <= n]
        claims.append({"text": _line(c["text"]), "citations": list(dict.fromkeys(cites))})
    pending = [{"item": _line(p.get("item")), "reason": _line(p.get("reason")), "needed": _line(p.get("needed"))}
               for p in out.get("pending") or [] if isinstance(p, dict) and _line(p.get("item"))]
    note, note_cites = out.get("note"), []
    if isinstance(note, dict):   # answer-v5: {"text", "citations"}. 이때만 note_citations 칸이 생긴다
        note_cites = [x for x in dict.fromkeys(_nums(note.get("citations"))) if n is None or 1 <= x <= n]
        out["note_citations"] = note_cites
        note = note.get("text")
    citations = list(dict.fromkeys([x for c in claims for x in c["citations"]] + note_cites))
    answer = " ".join(c["text"] for c in claims) or ("확인할 수 없다." if pending else "")
    out.update(claims=claims, pending=pending, citations=citations, answer=answer,
               basis=basis_of(citations, evidence), note=_line(note))
    return out


def render(out: dict) -> str:
    """답 칸들 → 화면·앞 대화에 쓰는 글(답, 확인할 수 없는 것, 근거, 참고)."""
    lines = [f"답: {out['answer'].strip()}"]
    for p in out.get("pending") or []:
        lines.append(f"확인할 수 없는 것: {p['item']}"
                     + (f" (이유: {p['reason']})" if p.get("reason") else "")
                     + (f" (확인하려면: {p['needed']})" if p.get("needed") else ""))
    lines.append(f"근거: {str(out.get('basis') or '없음').strip()}")
    if str(out.get("note", "")).strip():
        lines.append(f"참고(답과 별개): {out['note'].strip()}")
    return "\n".join(lines)


def refresh(out: dict, evidence: list[Evidence] | None) -> dict:
    """claims·pending·note를 코드가 고친 뒤 answer·citations·basis·text를 다시 만든다(answer-v3 이상)."""
    cites = list(dict.fromkeys([x for c in out.get("claims") or [] for x in c["citations"]]
                               + (out.get("note_citations") or [] if out.get("note") else [])))
    out.update(citations=cites, basis=basis_of(cites, evidence),
               answer=" ".join(c["text"] for c in out.get("claims") or []) or ("확인할 수 없다." if out.get("pending") else ""))
    if out.get("action") == "answer" and out["answer"]:
        out["text"] = render(out)
    return out


def parse(raw: str, evidence: list[Evidence] | None = None) -> dict:
    """모델 출력에서 JSON을 꺼낸다. 형식이 깨지면 action=invalid로 원문을 남긴다.

    answer-v3(claims·pending)과 answer-v2(answer·basis·citations) 출력을 모두 읽는다. evidence를 주면 v3의 근거 줄을
    인용한 근거 조각에서 만들고, 범위 밖 인용 번호를 버린다.
    """
    s = raw.strip()
    if s.startswith("```"):
        s = s.strip("`")
        s = s[s.find("{"):]
    start, end = s.find("{"), s.rfind("}")
    try:
        out = json.loads(s[start:end + 1])
        if not isinstance(out, dict):
            raise ValueError
        v3 = "claims" in out or "pending" in out
        if v3:
            out = _v3(out, evidence)
        if out.get("action") == "clarify" and str(out.get("clarify_question", "")).strip():
            out["text"] = out["clarify_question"].strip()
            if v3:
                out.update(claims=[], pending=[])
        elif out.get("action") == "answer" and str(out.get("answer", "")).strip():
            out["text"] = render(out)
        else:
            raise ValueError
        if not v3:
            out["citations"] = _nums(out.get("citations"))
        return out
    except (ValueError, json.JSONDecodeError):
        return {"action": "invalid", "text": raw, "citations": [], "claims": [], "pending": []}
