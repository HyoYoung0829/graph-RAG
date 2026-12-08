"""8단계: 코드 검사(check-v1). 답을 내보내기 전에 받은 근거와 코드로 대조한다. LLM 검토자(check.py)와 달리 늘 켠다.

LLM 검토자는 맞는 답을 흐리기도 해서(verify-v1) 기본 경로에 붙이지 않았다. 여기 검사는 근거 글과 답 글만 코드로 비교하고,
확실하게 읽히는 경우만 지적한다. 읽을 수 없으면 지적하지 않는다(판정 불가 = 통과가 아니라 '검사 안 함').

검사 (problem type)
- rec_count: 답이 기관별 권고 건수를 말했는데, 그 문장이 인용한 보고서 조각에 적힌 "기관에 N건"(안전권고 발행 문장)과 다르다.
  그래프의 권고 노드 수는 쓰지 않는다. 보고서에 적힌 건수와 158건 중 42곳에서 달라(추출이 세부 항목을 나누거나 합침)
  기준으로 삼을 수 없다. 같은 기관에 서로 다른 건수가 적혀 있으면(긴급·최종, 여러 보고서) 판정하지 않는다.
- other_accident: 질문의 사고와 다른 사고로 표시된 조각([질문의 사고와 다른 사고 …], route/manual.py가 붙임)을 인용하면서
  문장에 다른 사고라는 말이 없다.
- count_scope: 사고·보고서 건수를 묻는 질문에 그래프 집계로 N건이라고 답하면서, 기준일까지 보고서가 공개된 사고만 센
  것이라는 범위를 밝히지 않았다.
- uncited_claim: 근거 번호가 없는 문장. 고쳐 쓰게 하지 않고 pending(확인할 수 없는 것)으로 옮긴다.
- uncited_note: 근거 번호가 없는 참고(answer-v5). 고쳐 쓰게 하지 않고 뺀다. v3의 글 note는 번호 칸이 없어 보지 않는다.

처리: rec_count·other_accident·count_scope가 있으면 답 쓰기 프롬프트에 [검토 의견]을 붙여 한 번 다시 쓰게 하고 다시 검사한다.
다시 써도 rec_count가 남으면 그 문장을 빼고 보고서 문장을 그대로 옮긴 문장(인용 포함)으로 바꾼다. 다른 지적은 남은 채 기록만 한다.
"""
from __future__ import annotations

import re

from ..answer import prompt as P
from ..graph import orgs

CHECK_VERSION = "check-v2"
# check-v1 → v2 (2026-12-08): count_scope 고침 문구가 "빠져 있을 수 있다"를 따로 쓰게 해 보류가 늘었다(ag-08). 범위를 숫자 문장 안에 한 번만 붙이게 바꿨다.

OTHER_PREFIX = "[질문의 사고와 다른 사고"
OTHER_WORDS = re.compile(r"다른 사고|별개|별도의? 사고|참고로|참고할|다른 보고서")

# 기관 이름: 정식 이름과 보고서·답에 흔히 쓰는 옛 이름·줄임말. 공백·(주)·㈜는 비교 전에 뺀다.
ORGS = ["국토교통부", "국토해양부", "건설교통부", "한국철도공사", "코레일", "철도공사", "국가철도공단", "한국철도시설공단", "철도시설공단",
        "철도공단", "서울교통공사", "서울메트로", "서울도시철도공사", "서울특별시", "서울시", "부산교통공사", "대구교통공사",
        "대구도시철도공사", "인천교통공사", "광주도시철도공사", "대전도시철도공사", "공항철도", "코레일공항철도", "에스알",
        "한국교통안전공단", "교통안전공단", "코레일테크", "서울시메트로9호선", "경기도", "의정부경전철", "용인경전철"]
# 정식 이름으로 바꾸는 규칙은 그래프 적재와 같은 graph/orgs.py를 쓴다(2026-12-08, 외부 검토 지적 7: 답 검사에만
# '건설교통부 → 국토교통부'가 없었다). 여기에는 그 규칙에 없는 것만 둔다.
ALIAS = {"대구도시철도공사": "대구교통공사"}

ORG_END = re.compile(r"(공사|공단|교통부|시|도|군|구청|철도|발전|양회|테크|건설|산업|엔지니어링)$")
ISSUE = re.compile(r"에\s*게?\s*(?:대하여\s*)?(\d+)\s*건")          # 보고서: "…공사에 3건, …공단에 3건의 안전권고를 발행"
DEFINE = re.compile(r"([가-힣A-Za-z0-9㈜()]+?)\s*\(\s*이\s*하\s*[\"'‘“]?\s*([가-힣]+)\s*[\"'’”]?")   # "한국철도공사(이하 '공사')"
ANSWER_NUM = re.compile(r"(\d+)\s*건")


def _flat(s: str) -> str:
    return re.sub(r"\s+|\(주\)|㈜|주식회사", "", s or "")


def _norm(org: str) -> str:
    """기관 이름 → 정식 이름. orgs 규칙은 위 ORGS 목록의 이름에만 쓴다('공사' 같은 줄임말은 보고서의 '이하' 정의로 푼다)."""
    if org in ALIAS:
        return ALIAS[org]
    return orgs.normalize(org)[0] if org in ORGS else org


def _org_before(text: str, names: list[str]) -> str | None:
    """text 끝에 붙은 기관 이름(가장 긴 것). 공백을 뺀 글에서 찾는다."""
    t = _flat(re.sub(r"\(\s*이\s*하[^)]*\)?\.?\s*$", "", text.rstrip()))
    hits = [n for n in names if t.endswith(_flat(n))]
    if hits:
        return max(hits, key=len)
    # 목록에 없는 기관(청주시, 성신양회 등): 마지막 낱말이 기관 이름 끝말로 끝나면 그 낱말. '공사'·'공단'만은 무엇인지 몰라 뺀다
    words = re.split(r"[\s,，、·]|및|와|과", re.sub(r"\(\s*이\s*하[^)]*\)?\.?\s*$", "", text.rstrip()))
    w = re.sub(r"\(주\)|㈜|주식회사", "", words[-1] if words else "")
    return w if len(w) >= 3 and ORG_END.search(w) else None


def stated_counts(text: str) -> dict[str, set[int]] | None:
    """보고서 조각의 안전권고 발행 문장에서 {기관: {건수}}. 긴급권고 문장과 읽을 수 없는 기관은 뺀다."""
    t = " ".join((text or "").split())
    out: dict[str, set[int]] = {}
    for sent in re.split(r"(?<=다)\.(?!\s*\))\s*|(?<=\.)\s+(?=\d+\))", t):
        if "권고" not in sent or "긴급" in sent or not ISSUE.search(sent):
            continue
        local = {short: _norm(long_) for long_, short in ((_org_before(m.group(1), ORGS) or "", m.group(2))
                                                          for m in DEFINE.finditer(sent)) if long_}
        names = ORGS + list(local)
        for m in ISSUE.finditer(sent):
            org = _org_before(sent[max(0, m.start() - 40):m.start()], names)
            if org:
                out.setdefault(local.get(org) or _norm(org), set()).add(int(m.group(1)))
    return out or None


def answer_counts(text: str) -> dict[str, int]:
    """답 문장의 기관별 권고 건수. 숫자 바로 앞(15자 안, 사이에 다른 숫자 없음)의 기관만 잇는다."""
    out: dict[str, int] = {}
    if "권고" not in text:
        return out
    for m in ANSWER_NUM.finditer(text):
        before = text[max(0, m.start() - 15):m.start()]
        before = re.split(r"\d", before)[-1]
        before = re.sub(r"(?:에\s*게?|에\s*대한|대상|권고는?|안전권고는?|:|은|는|이|가)\s*$", "", before.strip()).strip()
        before = re.sub(r"(?:에\s*게?|에\s*대한|대상)\s*$", "", before).strip()
        org = _org_before(before, ORGS)
        if org:
            out.setdefault(_norm(org), int(m.group(1)))
    return out


def _report_ev(evidence: list[P.Evidence], idx: list[int]) -> list[P.Evidence]:
    return [evidence[i - 1] for i in idx if 1 <= i <= len(evidence) and evidence[i - 1].pages]


def rec_count_problems(out: dict, evidence: list[P.Evidence]) -> list[dict]:
    probs = []
    for c in out.get("claims") or []:
        said = answer_counts(c["text"])
        if not said:
            continue
        cited = _report_ev(evidence, c["citations"])
        boards = {e.board_id for e in cited}
        if not boards:   # 그래프만 인용했으면 질문 사고의 보고서 조각 전부(다른 사고 조각 제외)
            boards = {e.board_id for e in evidence if e.pages and not e.title.startswith(OTHER_PREFIX)}
        stated: dict[str, set[int]] = {}
        where: dict[str, int] = {}
        for i, e in enumerate(evidence, 1):
            if e.pages and e.board_id in boards and (sc := stated_counts(e.text)):
                for org, ns in sc.items():
                    stated.setdefault(org, set()).update(ns)
                    where.setdefault(org, i)
        for org, n in said.items():
            ns = stated.get(org)
            if ns and len(ns) == 1 and n not in ns:
                (m,) = ns
                probs.append({"type": "rec_count", "claim": c["text"], "org": org, "said": n, "stated": m,
                              "evidence": where[org],
                              "why": f"근거 조각 {where[org]}에 '{org}에 {m}건의 안전권고를 발행'이라고 적혀 있는데 답은 {n}건이라고 했다",
                              "fix": f"보고서가 적은 건수({org} {m}건)를 쓴다. 한 권고 안의 ①② 같은 세부 항목은 따로 세지 않는다"})
    return probs


def other_accident_problems(out: dict, evidence: list[P.Evidence]) -> list[dict]:
    probs = []
    for c in out.get("claims") or []:
        other = [i for i in c["citations"] if 1 <= i <= len(evidence) and evidence[i - 1].title.startswith(OTHER_PREFIX)]
        if other and not OTHER_WORDS.search(c["text"]):
            probs.append({"type": "other_accident", "claim": c["text"],
                          "why": f"근거 조각 {', '.join(map(str, other))}은 질문의 사고와 다른 사고의 보고서인데 문장에 그 말이 없다",
                          "fix": "다른 사고라고 밝히고 참고로만 쓰거나, 질문의 사고 근거가 없으면 확인할 수 없다고 한다"})
    return probs


COUNT_Q = re.compile(r"몇\s*(건|개|번)|건수")
COUNT_SET = re.compile(r"사고|보고서|탈선|충돌|화재|사상")
COUNT_ITEM = re.compile(r"권고|원인|요인")
SCOPE = re.compile(r"기준일.{0,20}(공개|공표)|(공개|공표|발간)된\s*(조사)?\s*보고서|보고서가\s*(아직\s*)?(공개|공표|나오)|"
                   r"보고서가\s*있는|보고서로\s*확인")


def count_scope_problems(question: str, out: dict, evidence: list[P.Evidence]) -> list[dict]:
    # 공개·공표된 보고서를 세는 질문은 기준일까지 공개된 것만 세는 것이 질문 자체라 범위를 따로 묻지 않는다(vd-17 같은 질문)
    if not (COUNT_Q.search(question) and COUNT_SET.search(question) and not COUNT_ITEM.search(question))             or re.search(r"공개|공표|발간", question):
        return []
    if not any(e.chunk_id.startswith("graph:aggregate") for e in evidence):
        return []
    text = " ".join([c["text"] for c in out.get("claims") or []] + [out.get("note") or ""])
    if not ANSWER_NUM.search(text) or SCOPE.search(text):
        return []
    return [{"type": "count_scope", "claim": ANSWER_NUM.search(text).group(0),
             "why": "그래프 집계는 기준일까지 조사보고서가 공개된 사고만 센 것인데 답에 그 범위가 없다",
             "fix": "숫자 문장 안에 '(기준일까지 보고서가 공개된 사고 기준)'을 한 번 붙인다. 이 범위를 확인할 수 없는 것으로 따로 적지 않는다"}]


def problems(question: str, out: dict, evidence: list[P.Evidence]) -> list[dict]:
    """고쳐 쓰게 할 지적(rec_count, other_accident, count_scope)."""
    if out.get("action") != "answer" or "claims" not in out:
        return []
    return (rec_count_problems(out, evidence) + other_accident_problems(out, evidence)
            + count_scope_problems(question, out, evidence))


def tidy(out: dict, evidence: list[P.Evidence]) -> list[dict]:
    """근거 번호 없는 문장 → pending, 근거 번호 없는 note(v5) → 뺀다. out을 고치고 기록을 돌려준다."""
    if out.get("action") != "answer" or "claims" not in out:
        return []
    log = []
    keep = []
    for c in out["claims"]:
        if c["citations"]:
            keep.append(c)
            continue
        log.append({"type": "uncited_claim", "claim": c["text"], "action": "pending으로 옮김"})
        out["pending"].append({"item": c["text"], "reason": "이 문장을 뒷받침하는 자료를 답에 연결하지 못해 단정하지 않았다.",
                               "needed": ""})
    out["claims"] = keep
    if "note_citations" in out and out.get("note") and not out["note_citations"]:
        log.append({"type": "uncited_note", "claim": out["note"], "action": "뺌"})
        out["note"] = ""
    if log:
        P.refresh(out, evidence)
    return log


def replace_counts(out: dict, evidence: list[P.Evidence], probs: list[dict]) -> None:
    """다시 써도 남은 rec_count: 그 문장을 빼고 보고서 발행 문장을 옮긴 문장으로 바꾼다."""
    bad = {p["claim"] for p in probs}
    srcs = sorted({p["evidence"] for p in probs})
    claims = [c for c in out["claims"] if c["text"] not in bad]
    for i in srcs:
        sc = stated_counts(evidence[i - 1].text) or {}
        listing = ", ".join(f"{org} {min(ns)}건" for org, ns in sc.items() if len(ns) == 1)
        if listing:
            claims.insert(min(1, len(claims)), {"text": f"보고서에 적힌 안전권고 발행 건수는 {listing}이다.", "citations": [i]})
    out["claims"] = claims
    P.refresh(out, evidence)


REVISE = """

[검토 의견]
앞서 쓴 답:
{draft}

코드가 근거와 대조해 찾은 문제:
{problems}

근거 조각을 다시 보고 위 문제만 고쳐 답을 다시 써라. 문제가 된 문장만 고치고, 근거 조각에 있는 다른 사실과 결론은 지우거나 흐리지 않는다.
출력 형식은 처음과 같다."""


def check_and_fix(call, question: str, evidence: list[P.Evidence], system: str, user: str, out: dict) -> dict:
    """call(system, user) -> {raw, seconds}. out: P.parse 결과(answer-v3 이상).

    돌려주는 것: {final, problems(처음 지적), remaining(다시 쓴 뒤 남은 지적), tidy(옮기거나 뺀 것), revised, replaced, draft_text}.
    """
    res = {"final": out, "problems": [], "remaining": [], "tidy": [], "revised": False, "replaced": False,
           "draft_text": out.get("text", ""), "version": CHECK_VERSION}
    if out.get("action") != "answer" or "claims" not in out:
        return res
    probs = problems(question, out, evidence)
    res["problems"] = probs
    final = out
    if probs:
        listing = "\n".join(f"- [{p['type']}] {p['claim']} → {p['why']} (고칠 점: {p['fix']})" for p in probs)
        out2 = P.parse(call(system, user + REVISE.format(draft=out["text"], problems=listing))["raw"], evidence)
        if out2.get("action") == "answer" and "claims" in out2:
            final, res["revised"] = out2, True
        left = problems(question, final, evidence)
        res["remaining"] = left
        counts = [p for p in left if p["type"] == "rec_count"]
        if counts:
            replace_counts(final, evidence, counts)
            res["replaced"] = True
            res["remaining"] = [p for p in left if p["type"] != "rec_count"]
    res["tidy"] = tidy(final, evidence)
    res["final"] = final
    return res
