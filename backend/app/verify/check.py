"""8단계: 검증 에이전트. 답을 내보내기 전에 받은 근거와 대조해 검사하고, 문제가 있으면 한 번 고쳐 쓰게 한다(verify-v1).

검사 항목(로드맵 8단계):
1. unsupported: 근거 조각에 없는 사실을 단정했다.
2. other_accident: 질문의 사고가 아닌 다른 사고의 원인·권고·조치를 이 사고의 일처럼 썼다.
3. implementation: 이행을 보여 주는 사내 기록 없이 권고가 이행·해결됐다고 했다. 점검 적합은 점검 범위만 확인한 것이다.
4. count_basis: 건수를 말하면서 발생 기준인지 보고서 공개 기준인지 밝히지 않았다.
5. unanswerable: 근거로 답할 수 없는데(기준일에 아직 보고서가 없는 사고 등) "확인할 수 없다"고 하지 않고 답했다.

- count_basis는 규칙으로도 본다(질문이 건수를 묻고 답에 "N건"이 있는데 기준 말이 없으면).
- 나머지는 LLM(답 쓰기와 같은 모델)이 근거 조각 번호와 대조해 지적한다. 지적은 답의 문장과 근거를 함께 적게 한다.
- 지적이 있으면 답 쓰기 프롬프트에 [검토 의견]을 붙여 한 번 다시 쓰게 한다. 다시 쓴 답이 형식이 깨지면 원래 답을 쓴다.
- 검증기는 질문과 근거, 답만 본다. 평가 정답이나 최종 질문의 글은 프롬프트에 넣지 않았다.
"""
from __future__ import annotations

import json
import re

from ..answer import prompt as P

VERIFY_VERSION = "verify-v2"
# v1 → v2 (개발용 24개에서 검증 전 20.0 → 후 18.5로 나빠진 것을 보고 고침, 최종 질문은 보지 않음):
# - 건수 기준 지적을 받고 다시 쓴 답이 "기준을 확인할 수 없다"고 흐렸다(vd-19). 근거(그래프 집합 결과)에 기준이 없었기 때문이라
#   manual.py가 "건수·기간 기준: 사고 발생일 …"을 적게 했고, count_basis는 사고·보고서 건수에만 쓴다(권고 개수 vd-14·20 제외).
# - 맞는 답을 "사고와 권고의 연결을 확인할 수 없다"며 지적해 결론이 흐려졌다(vd-11). 권고 상태 결과에 보고서 제목을 붙였고,
#   검토자는 답이 이미 미확인이라고 한 것을 문제 삼지 않고, 다시 쓸 때는 근거와 맞지 않는 의견을 따르지 않게 했다.
TYPES = ("unsupported", "other_accident", "implementation", "count_basis", "unanswerable")

SYSTEM = """너는 철도 안전 검색 도우미가 쓴 답을 내보내기 전에 검토하는 검토자다. 답을 새로 쓰지 않고 문제만 찾는다.
기준일은 {as_of}이다. 근거 조각은 도우미가 받은 것 전부다. 근거 조각에 없는 것은 도우미가 알 수 없는 것이다.

찾을 문제 (해당하는 것만)
- unsupported: 답이 근거 조각에 없는 사실(숫자, 날짜, 원인, 기관, 조치)을 단정했다. 근거 조각에서 그대로 읽히거나 합당하게 요약한 것은 문제가 아니다.
- other_accident: 질문이 가리키는 사고와 다른 사고(날짜·장소·노선·보고서가 다름)의 원인·권고·조치를 질문의 사고 일처럼 썼다. 다른 사고라고 밝히고 참고로 쓴 것은 문제가 아니다.
- implementation: 권고가 이행됐다, 해결됐다, 조치가 끝났다고 했는데 근거 조각에 그것을 보여 주는 사내 기록(작업 일지, 적합 판정 점검표)이 없다. 점검 적합은 점검표에 적힌 점검 범위만 확인된 것이라, 범위 밖까지 끝났다고 하면 문제다.
- count_basis: 사고나 보고서의 건수를 말했는데 사고 발생 기준인지 보고서 공개 기준인지 밝히지 않았다. 근거 조각에 "건수·기간 기준"이 있으면 그것이 기준이다. 한 보고서 안의 권고·원인 개수는 해당하지 않는다.
- unanswerable: 질문에 답하는 데 필요한 자료(예: 기준일에 아직 공개되지 않은 그 사고의 조사보고서)가 근거 조각에 없는데, "확인할 수 없다"고 하지 않고 짐작이나 다른 사고 내용으로 답했다.

문제가 없으면 빈 목록을 낸다. 작은 표현 차이나 정보가 더 있으면 좋겠다는 것은 문제가 아니다. 확실한 문제만 적는다.
답이 이미 "확인할 수 없다", "판단할 수 없다"고 조심스럽게 말한 부분은 문제로 삼지 않는다. 문제를 적을 때는 그 문장을 뒷받침하거나 반박하는 근거 조각 번호를 why에 쓴다.
JSON 하나만 낸다. 코드 블록이나 다른 말을 붙이지 않는다.
{{"problems": [{{"type": "위 다섯 가지 중 하나", "claim": "문제가 되는 답의 문장", "why": "근거 조각 번호와 함께 왜 문제인지", "fix": "어떻게 고쳐야 하는지 한 줄"}}]}}"""

REVISE = """

[검토 의견]
앞서 쓴 답:
{draft}

검토자가 찾은 문제:
{problems}

근거 조각을 다시 보고, 검토 의견이 맞는 것만 고쳐 답을 다시 써라.
- 문제가 된 문장만 고친다. 근거 조각에 있는 사실과 결론은 지우거나 흐리지 않는다.
- 검토 의견이 근거 조각과 맞지 않으면 그 의견은 따르지 않는다.
- 건수 기준은 근거 조각의 "건수·기간 기준"이나 집합 조건에서 찾아 밝힌다. 기준을 지어내지 않는다.
출력 형식은 처음과 같다."""

COUNT_Q = re.compile(r"몇\s*(건|개|번)|건수|몇\s*개\s*사고")
COUNT_A = re.compile(r"\d+\s*건")
BASIS = re.compile(r"발생|공개|발간|등록|게시")
COUNT_SET = re.compile(r"사고|보고서|탈선|충돌|화재|사상|건")
COUNT_ITEM = re.compile(r"권고|원인|요인")


def rule_problems(question: str, answer_text: str) -> list[dict]:
    """규칙 검사. 지금은 건수 기준만: 사고·보고서 건수를 묻는 질문(권고·원인 개수는 제외)."""
    out = []
    about_set = COUNT_SET.search(question) and not COUNT_ITEM.search(question)
    if about_set and COUNT_Q.search(question) and COUNT_A.search(answer_text) and not BASIS.search(answer_text):
        out.append({"type": "count_basis", "claim": COUNT_A.search(answer_text).group(0), "why": "건수의 기준이 없다(규칙 검사)",
                    "fix": "사고 발생 기준인지 보고서 공개 기준인지 밝힌다"})
    return out


def build_user(question: str, situation: str, history: list[tuple[str, str]], evidence: list[P.Evidence],
               answer_text: str) -> str:
    _, user = P.build("", situation, history, question, evidence)   # 답 쓰기와 같은 모양으로 근거를 보여 준다
    return user + f"\n\n[검토할 답]\n{answer_text}"


def parse(raw: str) -> list[dict] | None:
    s = raw.strip()
    try:
        out = json.loads(s[s.find("{"):s.rfind("}") + 1])
    except (ValueError, json.JSONDecodeError):
        return None
    probs = out.get("problems")
    if not isinstance(probs, list):
        return None
    return [p for p in probs if isinstance(p, dict) and p.get("type") in TYPES]


def verify_and_revise(call, as_of: str, situation: str, history: list[tuple[str, str]], question: str,
                      evidence: list[P.Evidence], system: str, user: str, out: dict) -> dict:
    """call(system, user) -> {raw, seconds, usage}. out: 답 쓰기의 parse 결과(action, text, citations).

    돌려주는 것: {final: parse 결과, problems, revised, draft_text, seconds}. 되묻기(clarify)는 검사하지 않는다.
    """
    if out.get("action") != "answer":
        return {"final": out, "problems": [], "revised": False, "draft_text": out.get("text", ""), "seconds": 0.0}
    rec = call(SYSTEM.format(as_of=as_of), build_user(question, situation, history, evidence, out["text"]))
    probs = parse(rec["raw"])
    seconds = rec["seconds"]
    note = None
    if probs is None:
        probs, note = [], "검토 형식 깨짐 → 지적 없음으로 봄"
    probs = probs + [p for p in rule_problems(question, out["text"]) if not any(q["type"] == p["type"] for q in probs)]
    res = {"final": out, "problems": probs, "revised": False, "draft_text": out["text"], "seconds": seconds}
    if note:
        res["note"] = note
    if not probs:
        return res
    listing = "\n".join(f"- [{p['type']}] {p.get('claim', '')} → {p.get('why', '')} (고칠 점: {p.get('fix', '')})" for p in probs)
    rec2 = call(system, user + REVISE.format(draft=out["text"], problems=listing))
    res["seconds"] += rec2["seconds"]
    out2 = P.parse(rec2["raw"], evidence)
    if out2["action"] in ("answer", "clarify"):
        res.update(final=out2, revised=True)
    else:
        res["note"] = "다시 쓴 답 형식 깨짐 → 원래 답"
    return res
