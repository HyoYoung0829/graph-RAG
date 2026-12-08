"""7단계: 자동 라우팅. 질문을 읽고 어느 가지로 보낼지 LLM이 정한다(route-auto-v2).

v1 → v2 (개발용 52개에서 44개 → 아래 세 가지를 보고 고침, 최종 질문은 보지 않음):
- 건수를 세는 질문을 "원문에서 확인해 세야 한다"며 문서 검색으로 보냈다(dev-04·09·10). 그래프가 발생일·공개일·수신
  기관을 갖고 있다는 것과 "몇 건"은 aggregate라는 것을 설명에 넣었다.
- "원인이 확정됐나"를 문서 검색으로 보냈다(time-03·05). 기준일 뒤 보고서는 그래프가 거르므로 메타패스가 답한다고 넣었다.
- 사고 하나의 권고를 기관으로 좁힌 질문을 권고 묶음(recs_t2c)으로 보냈다(rd-14·20). 사고가 하나로 정해지면 recs_seed라고 넣었다.

v2 → v3 (2026-12-08): 사고 이름 대신 사내 계획 이름("화차 베어링 개선계획")이나 권고 내용("HBD 설치 간격 권고")으로 특정 권고를
가리킨 질문을 권고 묶음(recs_t2c)으로 보냈다(ns-03). recs_seed 설명에 그 경우를 넣었다. 출발점은 manual.py가 사내 문서에서 찾는다.

가지 설명은 docs/research/routing_design.md의 "라우팅 가지 여섯 개"를 업무 말로 옮긴 것이다. 최종 질문의 글이나 예시는
넣지 않았다. 고르는 것은 가지 이름뿐이고, 가지의 입력(출발 사고, 집합, 장소)은 손 라우팅(manual.py)과 같은 방식으로
자동으로 채운다. 그래서 손 라우팅과 비교하면 가지 선택만의 차이를 볼 수 있다.

- LLM이 낸 가지 이름이 목록에 없으면 버린다. 남는 것이 없으면 문서 검색(vector)으로 보낸다.
- 가지는 많아야 둘이다. 둘이면 manual.py처럼 RRF로 합친다(가지 6).

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.route.auto --set dev      # 개발용 가지 선택 정확도
    cd backend && uv run --env-file ../.env python -m app.route.auto --set final    # 최종 질문의 가지 선택(손 라우팅과 대조)
출력: evaluation/results/route_auto-v{N}_{세트}.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import generator
from ..ingest.config import ROOT
from ..text2cypher.run import _call, _parse, build_user

ROUTER_VERSION = "route-auto-v4"   # v4(2026-12-08): 조건으로 사고를 골라 내는 질문·권고 분야별 집계도 aggregate(유형별 평가 cn-01·gl-08)
# v3   # v3: 계획 이름·문서 번호·권고 내용으로 가리킨 특정 권고도 recs_seed(2026-12-08)
MAX_BRANCHES = 2
BRANCHES = {
    "vector": "문서 검색. 보고서·사내 문서 원문에서 문장을 찾는다. 한 보고서 안의 세부 사실(피해액, 날짜, 표, 조치 내용, "
              "기재 오류), 그래프에 없는 내용, 아직 조사보고서가 없는 사고, 어느 가지에도 맞지 않는 질문은 여기로 보낸다.",
    "metapath:causes": "특정 사고 하나(또는 몇 개)의 원인. 사고 → 보고서 → 원인을 따라간다. 여러 특정 사고의 원인 비교도 여기다. "
                       "기준일 뒤에 나온 보고서는 그래프가 거르므로 '기준일 현재 원인이 나왔나·확정됐나'도 여기다.",
    "metapath:recs": "특정 사고 하나(또는 몇 개)의 안전권고와 권고를 받은 기관. 사고 → 보고서 → 권고 → 기관.",
    "metapath:rec_causes": "특정 사고의 권고가 어느 원인을 겨냥했는지. 사고 → 보고서 → 권고 → 원인.",
    "metapath:vehicles": "특정 사고에 관련된 차량과 차량 계열.",
    "similar": "주어진 사고나 상황과 비슷한 과거 사고 찾기(같은 장소·노선·사고 종류·차량 계열을 공유하는 사고). "
               "'전에도 이런 일이 있었나', '비슷한 사례'.",
    "aggregate": "조건(기간, 사고 종류, 노선, 기관, 화물 여부)으로 정한 사고·보고서 묶음의 건수와 경향. 원인 유형·노선·차량 계열별로 "
                 "센다. 특정 사고 하나가 아니라 집합을 묻는 질문. 그래프에는 사고 발생일, 보고서 공개일, 권고 수신 기관이 있어 "
                 "'몇 건', '몇 개 사고'처럼 조건을 여러 개 겹쳐 세는 질문도 여기다. 사고 이름 없이 조건(기간, 종류, 기관, 원인 내용, "
                 "'긴급권고가 없었던', '그 기관이 권고를 받은')으로 해당 사고를 골라 내는 질문과, 권고를 분야·기관별로 세는 질문도 여기다.",
    "recs_t2c": "사고가 하나로 정해지지 않고 조건으로 정한 권고 묶음(기간, 수신 기관, 사고 종류)의 이행 상태. 사내 계획·작업 일지·점검표를 날짜순으로 따라가 "
                "기준일 현재 어디까지 왔는지 본다.",
    "recs_seed": "특정 사고 하나의 권고들이 기준일 현재 이행됐는지, 후속 조치가 어디까지 왔는지. 그 사고의 권고를 수신 기관으로 "
                 "좁혀도(예: 우리 회사 몫) 사고가 하나로 정해지면 여기다. 사고 이름 대신 사내 개선계획의 이름·문서 번호나 "
                 "권고 내용 하나(예: 어느 설비 설치 권고)로 특정 권고를 가리켜도 여기다.",
    "responsible": "특정 역·구역의 기준일 현재 책임자·담당자와 연락처(업무분장표, 비상연락망, 인사발령).",
}

SYSTEM = """너는 철도사고 조사보고서와 사내 문서를 검색하는 시스템에서 질문을 어느 검색 가지로 보낼지 정하는 작업자다.
질문에 답하지 않는다. 아래 가지 가운데 질문에 답하는 데 필요한 것을 고른다.

[가지]
{branches}

규칙
1. 질문이 실제로 요구하는 정보가 무엇인지 본다. 사용자 상황과 앞 질문은 대상(어느 사고, 어느 역)을 정하는 데만 쓴다.
2. 가지는 하나를 먼저 생각한다. 두 종류의 정보가 함께 있어야 답할 수 있을 때만 둘을 고른다(예: 과거 사고 내용과 사내 이행 기록을
   함께 봐야 하는 판단 질문). 셋 이상은 고르지 않는다.
3. 특정 사고를 가리키지만 그 사고의 조사보고서가 기준일에 아직 없을 수 있다. 그래도 질문이 요구하는 정보의 종류로 고른다.
4. 맞는 가지가 없거나 판단이 서지 않으면 vector를 고른다. 다만 기간·사고 종류·기관 같은 조건으로 사고나 권고를 고르거나
   세는 질문은 사고 이름이 없어도 aggregate다. 원문을 읽어야 할 것 같아도 aggregate가 사고마다 원인·권고를 함께 낸다.

JSON 하나만 낸다. 코드 블록이나 다른 말을 붙이지 않는다.
{{"branches": ["가지 이름"], "reason": "왜 그 가지인지 한 줄"}}"""


def system_prompt() -> str:
    return SYSTEM.format(branches="\n".join(f"- {k}: {v}" for k, v in BRANCHES.items()))


def clean(raw: dict | None) -> tuple[list[str], list[str]]:
    """LLM 출력 → (가지 목록, 버린 것 기록). 빈 목록이면 vector."""
    notes = []
    if not raw or not isinstance(raw.get("branches"), list):
        return ["vector"], ["형식 깨짐 → vector"]
    out = []
    for b in raw["branches"]:
        if b in BRANCHES and b not in out:
            out.append(b)
        elif b not in BRANCHES:
            notes.append(f"모르는 가지 {b!r} 버림")
    if len(out) > MAX_BRANCHES:
        notes.append(f"가지 {len(out)}개 → 앞 {MAX_BRANCHES}개")
        out = out[:MAX_BRANCHES]
    return (out or ["vector"]), notes


class Router:
    def __init__(self, gen=None) -> None:
        self.gen = gen or generator()
        self.system = system_prompt()

    def route(self, item: dict) -> dict:
        """item: question, as_of, context, previous (Text2Cypher와 같은 입력 모양)."""
        rec = _call(self.gen, self.system, build_user(item))
        raw = _parse(rec["raw"])
        branches, notes = clean(raw)
        return {"branches": branches, "reason": (raw or {}).get("reason", ""), "notes": notes,
                "seconds": rec["seconds"]}


# --- 정확도 ---

def hit(pred: list[str], gold: dict) -> bool:
    """맞음: 정답의 주 가지(main)가 들어 있고, 나머지 가지가 모두 허용 목록(main + ok)에 있다."""
    allowed = set(gold["main"]) | set(gold.get("ok", []))
    return set(gold["main"]) <= set(pred) and set(pred) <= allowed


def dev_items() -> list[dict]:
    """개발용 가지 정답. route_dev_gold.jsonl(기존 개발용 질문에 붙인 정답) + route_dev_written.jsonl(별도 작성자가 쓴 질문)."""
    ds = ROOT / "evaluation/datasets"
    items = [json.loads(l) for l in (ds / "route_dev_gold.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    written = ds / "route_dev_written.jsonl"
    if written.exists():
        for l in written.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                need = r["need"]
                main = {"metapath": ["metapath:causes"]}.get(need, [need])
                ok = {"metapath": ["metapath:causes", "metapath:recs", "metapath:rec_causes", "vector"],
                      "similar": ["vector"], "recs_seed": ["vector"], "recs_t2c": ["vector"],
                      "responsible": ["vector"], "aggregate": ["vector"]}[need]
                if need == "metapath":   # 원인이든 권고든 메타패스 하나면 맞음
                    main = []
                items.append({"id": r["id"], "question": r["question"], "context": r.get("context", ""),
                              "as_of": r.get("as_of"), "previous": [], "main": main, "ok": ok, "need": need})
    return items


def final_items() -> list[dict]:
    from ..answer.evaluate import CONTEXT, FINAL
    from .manual import ROUTES
    rows = [json.loads(l) for l in FINAL.read_text(encoding="utf-8").splitlines() if l.strip()]
    ctx = json.loads(CONTEXT.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        prev, previous = r.get("follows"), []
        while prev:
            previous.insert(0, by_id[prev]["question"])
            prev = by_id[prev].get("follows")
        out.append({"id": r["id"], "question": r["question"], "as_of": r["as_of"],
                    "context": ctx["contexts"][ctx["questions"][r["id"]]], "previous": previous,
                    "main": ROUTES[r["id"]], "ok": []})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "final"])
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    items = dev_items() if args.set == "dev" else final_items()
    router = Router()

    def job(it):
        r = router.route({k: it.get(k) for k in ("question", "as_of", "context", "previous")})
        if it.get("need") == "metapath":
            ok = any(b.startswith("metapath:") for b in r["branches"]) and set(r["branches"]) <= set(it["ok"])
        else:
            ok = hit(r["branches"], it)
        return {"id": it["id"], "need": it.get("need"), "gold": it["main"], "ok_extra": it.get("ok", []),
                "pred": r["branches"], "hit": ok, "reason": r["reason"], "notes": r["notes"], "seconds": r["seconds"]}

    with ThreadPoolExecutor(args.workers) as pool:
        res = list(pool.map(job, items))
    for x in res:
        print(f"{'O' if x['hit'] else 'X'} {x['id']:18} 정답 {'+'.join(x['gold']) or x['need']:28} 예측 {'+'.join(x['pred'])}")
    n = sum(x["hit"] for x in res)
    print(f"\n{ROUTER_VERSION} {args.set}: {n}/{len(res)}")
    path = ROOT / "evaluation/results" / f"route_{ROUTER_VERSION.removeprefix('route-')}_{args.set}.jsonl"
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in res), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
