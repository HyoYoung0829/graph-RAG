"""5단계 보강: 사고 차량과 원인 유형을 뽑는다.

질문지에서 거꾸로 정했다. 원인·권고(extract.py)만으로는 시나리오 1·2의 차량 질문(s1-1 어떤 화물열차, s1-3 같은 차를 쓰는 곳,
s1-4 이전에도 문제였나, s2-1·s2-5 차종)과 원인 유형으로 묶어 보는 질문(s1-4 이런 유형, s3-2 원인 정리, s2-7 신호 관련
과거 원인)을 그래프로 받칠 수 없다.

LLM(gpt-6-luna, Codex CLI)이 하는 일
- vehicles: 개요와 차량 정보 절에서 사고에 관련된 열차(사고 열차, 충돌 상대, 구원 열차)를 옮긴다. 근거 문장은 원문 그대로.
- cause_types: 이미 뽑은 원인(graph-extract-v2)마다 정해진 유형 목록에서 고른다. 원인 문장에 나온 설비 이름도 옮긴다.

규칙이 하는 일
- 근거 문장·열차 번호·설비 이름이 원문에 글자 그대로 없으면 버린다.
- 유형은 CAUSE_TYPES 밖의 값을 버린다. 열차 종류는 TRAIN_TYPES 밖이면 "기타".
- 차량 계열(vehicle_class)은 규칙으로 만든다: 기관차 번호 4자리 → "NN00호대 기관차", 산천·이음 표기 → 그 이름.
  같은 계열의 차량이 다른 사고에도 나오는지("같은 화물열차를 쓰는 곳")를 이 값으로 잇는다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.facts [--only 269582,154301] [--workers 4]
출력: evaluation/results/graph_facts_{프롬프트 버전}.jsonl (커밋한다)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .extract import EXTRACTED, Piece, _call, _norm, _parse

PROMPT_VERSION = "graph-facts-v1"
FACTS = ROOT / "evaluation/results" / f"graph_facts_{PROMPT_VERSION}.jsonl"

CAUSE_TYPES = ["운전 취급", "작업·관제 취급", "차량", "선로", "분기기", "신호·통신", "전기", "관리 체계", "외부 요인"]
TRAIN_TYPES = ["화물", "고속", "일반여객", "전동", "작업·장비", "시험·회송", "기타"]
ROLES = ["사고 열차", "충돌 상대", "구원 열차", "기타"]
VEHICLE_HEADING = re.compile(r"(사고\s*열차|열차\s*의?\s*조성|조성|차량\s*(정보|현황|제원|개요))")
MAX_PIECE = 1200

SYSTEM = f"""너는 철도사고 조사보고서에서 사고 차량과 원인 유형을 표로 옮기는 작업자다. 아래 [원문 조각]과 [원인 목록]만 본다.

할 일
1. vehicles: 사고에 관련된 열차를 하나씩 옮긴다.
   - role: {" / ".join(ROLES)} 중 하나. 탈선·화재 등 사고를 낸 열차는 "사고 열차". 충돌 사고의 상대 열차는 "충돌 상대".
   - train_no: 열차 번호. 원문 표기에서 "제", "호", "열차"를 뗀 번호만(예 "제3223호 화물열차" → "3223", "제W8695호" → "W8695"). 없으면 빈 문자열.
   - train_type: {" / ".join(TRAIN_TYPES)} 중 하나. KTX·SRT는 "고속", 새마을·무궁화·ITX는 "일반여객", 도시철도 전동차는 "전동",
     모터카·궤도장비·레일연마차·트롤리는 "작업·장비".
   - model: 기관차·차량 형식이나 번호를 원문 표기대로(예 "EL8508호", "KTX-산천Ⅱ", "RM0053"). 원문에 없으면 빈 문자열.
   - formation: 편성 설명을 원문 표기대로 짧게(예 "기관차(EL8508호) + 화물 20량(시멘트 공차)"). 없으면 빈 문자열.
   - text: 이 열차를 설명한 원문 문장을 글자 그대로. chunk: 그 문장이 든 조각 번호.
2. cause_types: [원인 목록]의 원인마다 유형을 고른다.
   - types: {" / ".join(CAUSE_TYPES)} 에서 1~3개. 가장 중심인 것을 맨 앞에.
     운전 취급 = 기관사·운전원의 속도·신호·제동 취급. 작업·관제 취급 = 관제사·작업자·역무원의 취급, 열차 조성·입환 작업.
     차량 = 차량·부품의 결함과 정비. 선로 = 레일·궤도·노반·곡선 등 선로 구조와 유지보수. 분기기 = 분기기·선로전환기.
     신호·통신 = 신호, 열차제어(ATS·ATP·ATO), 연동장치, 통신. 전기 = 전차선·전력 설비.
     관리 체계 = 규정·지침, 교육, 계약·감독, 일정·인력 계획. 외부 요인 = 기상, 자연재해, 건널목 진입 차량, 무단 침입.
   - equipment: 원인 문장에 나온 설비·부품 이름을 원문 표기대로(예 "53B호 분기기", "트롤리의 차륜"). 없으면 빈 목록.

옮기는 규칙
- text, train_no, model, formation, equipment는 원문에 있는 글자만 쓴다. 원문에 없는 내용은 쓰지 않는다.

출력은 아래 JSON 하나만. 코드 블록이나 다른 말을 붙이지 않는다.
{{"vehicles": [{{"id": "V1", "role": "사고 열차", "train_no": "3223", "train_type": "화물", "model": "EL8508호", "formation": "...", "text": "...", "chunk": 2}}],
 "cause_types": [{{"cause": "C1", "types": ["선로", "차량"], "equipment": ["..."]}}]}}"""


def pieces(drv, board_id: str) -> list[Piece]:
    """개요 절 전체 + 차량 정보 절(제목이 열차 조성·차량 정보인 절)의 앞 조각 두 개."""
    with drv.session() as s:
        rows = s.run("""
            MATCH (r:Report {report_id: $b})-[:HAS_VERSION]->()-[:HAS_SECTION|HAS_SUBSECTION*1..]->(sec:Section)-[:HAS_CHUNK]->(c)
            WHERE sec.kind IN ['overview', 'facts']
            RETURN DISTINCT c.chunk_id AS id, c.page_start AS p, coalesce(sec.path, sec.heading) AS h, sec.kind AS k,
                   c.text AS t, c.order AS o ORDER BY o""", b=board_id).data()
    out, per_sec = [], {}
    for r in rows:
        h = r["h"].strip()
        if r["k"] == "facts":
            if not VEHICLE_HEADING.search(h.split(" > ")[-1]):
                continue
            per_sec[h] = per_sec.get(h, 0) + 1
            if per_sec[h] > 2:
                continue
        out.append(Piece(r["id"], r["p"], h, r["t"][:MAX_PIECE]))
    return out


def build_user(title: str, ps: list[Piece], causes: list[dict]) -> str:
    blocks = [f"[{i}] p.{p.page} · {p.section}\n{p.text}" for i, p in enumerate(ps, 1)]
    cs = "\n".join(f"{c['id']} ({c['kind']}) {c['text']}" for c in causes) or "(원인 없음)"
    return f"[보고서]\n{title}\n\n[원문 조각]\n" + "\n\n".join(blocks) + f"\n\n[원인 목록]\n{cs}"


def vehicle_class(model: str, formation: str, train_type: str) -> str | None:
    s = f"{model} {formation}"
    for name in ("산천", "이음"):
        if name in s:
            return f"KTX-{name}"
    if train_type in ("화물", "일반여객", "시험·회송", "기타") or re.search(r"기관차|EL|DL", s):
        m = re.search(r"(?<!\d)(\d{4})(?!\d)", model) or re.search(r"(?:EL|DL)\s*(\d{4})(?!\d)", formation)
        if m and (re.search(r"EL|DL|기관차", s) or train_type == "화물"):
            return f"{m.group(1)[:2]}00호대 기관차"
    return None


def verify(out: dict, ps: list[Piece], causes: list[dict]) -> tuple[dict, list[str]]:
    whole = _norm(" ".join(p.checkable for p in ps))
    cause_text = {c["id"]: _norm(c["text"]) for c in causes}
    dropped: list[str] = []
    vehicles = []
    for v in out.get("vehicles", []):
        t = _norm(str(v.get("text", "")))
        if len(t) < 8 or t not in whole:
            # 긴 문장을 옮기다 중간부터 바꿔 쓴 경우: 열차 번호가 원문에 있으면 그 번호가 든 원문 구절을 근거로 쓴다
            no = _norm(str(v.get("train_no") or ""))
            hit = next((p for p in ps if len(no) >= 3 and f"제{no}" in _norm(p.text)), None) if no else None
            if hit is None:
                dropped.append(f"차량 {v.get('id')}: 근거 문장이 원문에 없음")
                continue
            m = re.search(rf"제\s*{re.escape(no[0])}" + "".join(rf"\s*{re.escape(ch)}" for ch in no[1:]), hit.text)
            v["text"] = hit.text[max(0, m.start() - 40): m.end() + 80].strip()
            t = _norm(v["text"])
            dropped.append(f"차량 {v.get('id')}: 근거 문장을 열차 번호가 든 원문 구절로 바꿈")
        i = v.get("chunk")
        if not isinstance(i, int) or not 1 <= i <= len(ps) or t[:20] not in _norm(ps[i - 1].checkable):
            i = next((j for j, p in enumerate(ps, 1) if t[:20] in _norm(p.checkable)), None)
            if i is None:
                dropped.append(f"차량 {v.get('id')}: 근거 조각 없음")
                continue
        for k in ("train_no", "model", "formation"):
            v[k] = str(v.get(k) or "").strip()
            if v[k] and _norm(v[k]) not in whole:
                dropped.append(f"차량 {v.get('id')}: {k} '{v[k]}' 원문에 없음 → 비움")
                # 편성을 고쳐 썼어도 그 안의 기관차 번호가 원문에 있으면 형식으로 살린다
                codes = [c for c in re.findall(r"(?:EL|DL)\s*\d{4}", v[k]) if _norm(c) in whole]
                if k == "formation" and codes and not v["model"]:
                    v["model"] = ", ".join(codes)
                v[k] = ""
        if not v["train_no"] and not v["model"]:
            dropped.append(f"차량 {v.get('id')}: 열차 번호·형식이 없어 다른 사고와 이을 수 없음")
            continue
        v["role"] = v.get("role") if v.get("role") in ROLES else "기타"
        v["train_type"] = v.get("train_type") if v.get("train_type") in TRAIN_TYPES else "기타"
        v["vehicle_class"] = vehicle_class(v["model"], v["formation"], v["train_type"])
        v["chunk"], v["chunk_id"], v["page"] = i, ps[i - 1].chunk_id, ps[i - 1].page
        key = (v["role"], v["train_no"], v["model"])
        if any((x["role"], x["train_no"], x["model"]) == key for x in vehicles):
            dropped.append(f"차량 {v.get('id')}: 중복")
            continue
        vehicles.append(v)
    types = []
    for c in out.get("cause_types", []):
        if c.get("cause") not in cause_text:
            continue
        ts = [t for t in c.get("types") or [] if t in CAUSE_TYPES]
        bad = [t for t in c.get("types") or [] if t not in CAUSE_TYPES]
        if bad:
            dropped.append(f"원인 {c['cause']}: 목록 밖 유형 {bad}")
        eq = [e for e in c.get("equipment") or [] if _norm(str(e)) and _norm(str(e)) in cause_text[c["cause"]]]
        if ts and c["cause"] not in {x["cause"] for x in types}:
            types.append({"cause": c["cause"], "types": ts[:3], "equipment": eq})
    missing = sorted(set(cause_text) - {x["cause"] for x in types})
    if missing:
        dropped.append(f"유형 없는 원인 {missing}")
    return {"vehicles": vehicles, "cause_types": types}, dropped


def run_one(drv, gen, board_id: str, title: str, causes: list[dict]) -> dict:
    ps = pieces(drv, board_id)
    if not ps and not causes:
        return {"board_id": board_id, "status": "개요·원인 없음", "vehicles": [], "cause_types": []}
    rec = _call(gen, SYSTEM, build_user(title, ps, causes))
    out = _parse(rec["raw"])
    if out is None:
        return {"board_id": board_id, "status": "형식 깨짐", "raw": rec["raw"][:2000], "vehicles": [], "cause_types": []}
    clean, dropped = verify(out, ps, causes)
    return {"board_id": board_id, "status": "ok", "seconds": rec["seconds"], "pieces": len(ps), "dropped": dropped, **clean}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    extracted = {json.loads(l)["board_id"]: json.loads(l) for l in EXTRACTED.read_text(encoding="utf-8").splitlines() if l}
    gen = CodexGenerator()
    drv = driver()
    try:
        with drv.session() as s:
            reports = {r["b"]: r["t"] for r in s.run("MATCH (r:Report) RETURN r.report_id AS b, r.title AS t").data()}
        ids = sorted(reports) if not args.only else args.only.split(",")

        def job(b):
            res = run_one(drv, gen, b, reports[b], extracted.get(b, {}).get("causes", []))
            print(f"{b}: {res['status']} 차량 {len(res['vehicles'])} 원인유형 {len(res['cause_types'])} "
                  f"버림 {len(res.get('dropped', []))}", flush=True)
            return res

        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(job, ids))
    finally:
        drv.close()
    if args.only and FACTS.exists():
        old = {json.loads(l)["board_id"]: json.loads(l) for l in FACTS.read_text(encoding="utf-8").splitlines() if l}
        old.update({r["board_id"]: r for r in results})
        results = [old[k] for k in sorted(old)]
    FACTS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {FACTS}")


if __name__ == "__main__":
    main()
