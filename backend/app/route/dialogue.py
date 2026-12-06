"""7단계: 대화 맥락. 검색하기 전에 질문의 대상이 정해지는지 따로 판정한다(dialogue-v1).

왜 따로 두나: 답 쓰기 프롬프트 안에서 되묻기를 정하게 하면 근거가 부족한 것과 대상이 모호한 것이 섞인다.
answer-v1은 근거가 부족할 때도 되물었고(21개 중 10~13개), 되묻기 조건을 좁힌 answer-v2는 아예 되묻지 않았다.
여기서는 근거를 보기 전에 질문·사용자 상황·앞 대화만 보고 정한다. 자료가 있는지는 판단에 넣지 않는다.

- proceed: 대상이 정해진다. 앞 대화를 가리키는 말("그중", "각각", 생략된 주어)은 앞 대화로 풀어 target에 적는다.
  이어받기 자체는 기존 경로가 한다: Text2Cypher와 라우터는 앞 질문을, 답 쓰기는 앞 질문과 시스템의 앞 답을 받는다.
- clarify: 대상이 둘 이상으로 갈리고, 상황과 앞 대화로 하나를 고를 수 없고, 어느 쪽이냐에 따라 찾을 자료가 달라질 때만.
  되물은 뒤 사용자 답을 받으면 판정을 다시 하지 않고 검색으로 간다.

개발용 판정 정확도는 별도 작성자가 쓴 대화 질문(dialogue_dev_written.jsonl)과 라우팅 개발용 질문(모두 바로 답할 질문)으로 잰다.
최종 질문의 글이나 되묻기 정답(s1-8)은 프롬프트에 넣지 않았다.

결과(2026-12-06): 개발용 76/88(이어받기 12/12, 바로 답하기 59/64, 되묻기 5/12). 최종 질문에서는 s1-8을 되묻지 못하고
s2-1·s2-2·s2-4에서 불필요하게 되물어 자동 16.0 → 13.0. 그래서 기본 경로에 붙이지 않는다(manual.py --dialogue로만 켬).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.route.dialogue
출력: evaluation/results/dialogue_{버전}_dev.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import generator
from ..ingest.config import ROOT
from ..text2cypher.run import _call, _parse

DIALOGUE_VERSION = "dialogue-v1"
# v2를 시험했다가 버렸다(개발용 76 → 75/88): 질문 글의 장소·노선에 맞는 사고 후보(1순위 동점)를 판정기에 보여 주고
# "전체를 묻는 질문은 proceed", "'우리'는 사용자 회사" 규칙을 더했다. 같은 구간 두 사고(dd-03)는 되물었지만, 후보의 연도가
# 질문과 안 맞을 때 오히려 되물었다(rd-18·rd-20 등). 판정기 출력의 흔들림(같은 질문에서 v1·v2가 엇갈림)보다 나은 차이가 없어
# 단순한 v1을 쓴다. 결과: evaluation/results/dialogue_v2_dev.jsonl

SYSTEM = """너는 철도사고 조사보고서와 사내 문서를 검색하는 도우미의 첫 단계다. 질문에 답하지 않는다.
검색하기 전에, 질문이 무엇을 찾으라는 것인지 정해지는지만 판정한다.

판정
- proceed: 찾을 대상이 하나로 정해진다. 아래 경우는 모두 proceed다.
  1. "이거", "이 사고", "거기"처럼 가리키는 말이 사용자 상황이나 앞 대화로 정해진다.
  2. "그중", "각각", "그 기관"처럼 앞 대화를 잇는 말이거나 주어가 빠졌지만 앞 질문·앞 답에서 대상을 알 수 있다.
  3. 기간·범위·기준이 조금 애매하지만 업무상 자연스러운 해석이 하나 있다. 그 해석으로 찾으면 된다.
  4. 자료가 없거나 부족할 것 같다. 자료가 있는지는 검색이 판단한다. 그것은 되물을 이유가 아니다.
- clarify: 아래 셋이 모두 맞을 때만.
  1. 질문이 찾으라는 대상이 서로 다른 것 둘 이상으로 갈린다(어느 사고, 어느 기관, 어떤 종류의 설비·업무 등).
  2. 사용자 상황과 앞 대화를 다 봐도 그중 하나를 고를 근거가 없다.
  3. 어느 쪽이냐에 따라 찾아야 할 자료 자체가 달라진다. 한쪽으로 짐작해 답하면 사용자가 다른 쪽을 원했을 때 쓸모없는 답이 된다.
  셋 중 하나라도 아니면 proceed다. 되묻기는 사용자를 번거롭게 하므로 마지막 수단이다.

JSON 하나만 낸다. 코드 블록이나 다른 말을 붙이지 않는다.
{"action": "proceed" 또는 "clarify",
 "target": "찾을 대상을 한 줄로. 앞 대화를 가리키는 말은 풀어 쓴다. clarify면 갈리는 후보를 적는다",
 "ambiguity": "clarify일 때 무엇과 무엇으로 갈리는지 (아니면 빈 문자열)",
 "clarify_question": "clarify일 때 사용자에게 되묻는 짧은 말 (아니면 빈 문자열)"}"""


def build_user(as_of: str | None, situation: str, history: list[tuple[str, str]], question: str) -> str:
    turns = "\n".join(f"사용자: {q}\n도우미: {a}" for q, a in history) or "(없음)"
    return (f"[기준일]\n{as_of or '미정'}\n\n[사용자 상황]\n{situation or '(없음)'}\n\n[앞 대화]\n{turns}\n\n"
            f"[질문]\n{question}")


def clean(raw: dict | None) -> dict:
    """LLM 출력 → 판정. 형식이 깨지거나 되묻는 말이 비면 proceed(되묻지 않는 쪽이 기본)."""
    if not raw or raw.get("action") not in ("proceed", "clarify"):
        return {"action": "proceed", "target": "", "ambiguity": "", "clarify_question": "", "note": "형식 깨짐 → proceed"}
    out = {k: str(raw.get(k) or "").strip() for k in ("target", "ambiguity", "clarify_question")}
    out["action"] = raw["action"]
    if out["action"] == "clarify" and not out["clarify_question"]:
        out.update(action="proceed", note="되묻는 말 없음 → proceed")
    return out


class Gate:
    def __init__(self, gen=None) -> None:
        self.gen = gen or generator("codex")

    def __call__(self, as_of: str | None, situation: str, history: list[tuple[str, str]], question: str) -> dict:
        rec = _call(self.gen, SYSTEM, build_user(as_of, situation, history, question))
        return {**clean(_parse(rec["raw"])), "seconds": rec["seconds"]}


# --- 개발용 정확도 ---

def dev_items() -> list[dict]:
    """별도 작성자가 쓴 대화 질문 + 라우팅 개발용 질문(되묻지 않고 답할 질문. 앞 질문만 있고 앞 답은 없다)."""
    ds = ROOT / "evaluation/datasets"
    items = []
    for l in (ds / "dialogue_dev_written.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            r = json.loads(l)
            items.append({"id": r["id"], "behavior": r["behavior"], "as_of": r.get("as_of"),
                          "context": r.get("context", ""), "question": r["question"],
                          "history": [(p["question"], p.get("answer", "")) for p in r.get("previous", [])],
                          "ambiguity": r.get("ambiguity", "")})
    for name in ("route_dev_gold.jsonl", "route_dev_written.jsonl"):
        for l in (ds / name).read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                items.append({"id": r["id"], "behavior": "answer_directly", "as_of": r.get("as_of"),
                              "context": r.get("context", ""), "question": r["question"],
                              "history": [(q, "(앞 답 생략)") for q in r.get("previous", [])], "ambiguity": ""})
    return items


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = dev_items()
    gate = Gate()

    def job(it):
        g = gate(it["as_of"], it["context"], it["history"], it["question"])
        want = "clarify" if it["behavior"] == "clarify" else "proceed"
        return {"id": it["id"], "behavior": it["behavior"], "pred": g["action"], "hit": g["action"] == want,
                "target": g["target"], "ambiguity": g["ambiguity"], "gold_ambiguity": it["ambiguity"],
                "clarify_question": g["clarify_question"], "seconds": g["seconds"]}

    with ThreadPoolExecutor(args.workers) as pool:
        res = list(pool.map(job, items))
    for x in res:
        print(f"{'O' if x['hit'] else 'X'} {x['id']:20} {x['behavior']:16} → {x['pred']:8} {x['ambiguity'] or x['target']}"[:160])
    by = {}
    for x in res:
        by.setdefault(x["behavior"], []).append(x["hit"])
    print()
    for b, v in by.items():
        print(f"{b}: {sum(v)}/{len(v)}")
    print(f"{DIALOGUE_VERSION} 전체: {sum(x['hit'] for x in res)}/{len(res)}")
    path = ROOT / "evaluation/results" / f"dialogue_{DIALOGUE_VERSION.removeprefix('dialogue-')}_dev.jsonl"
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in res), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
