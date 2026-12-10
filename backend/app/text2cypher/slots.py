"""두 단계 Text2Cypher: 질문 → (LLM) 조건 확정 → (코드) Cypher 조립 → 읽기 전용 실행.

한 번에 "질문을 이해하고 Cypher까지 짜라"고 시키면(run.py, t2c-v1~v3) 모델이 해석란에 "공개일 기준"이라고 쓰고도
쿼리는 발생일로 거르는 일이 생겼다. 해석과 쿼리 작성을 떼어 놓는다.

1단계 (LLM, 해석만): 질문·기준일·사용자 상황·앞 질문을 읽고 정해진 칸(무엇을 찾나, 기간과 기간 기준, 사고 종류, 화물 여부,
   장소, 노선, 보고서 번호, 권고 수신기관, 원인 종류)을 채운다. 업무 용어집(schema.GLOSSARY)의 뜻을 따른다.
   쿼리는 쓰지 않는다.
2단계 (코드): 칸 값을 그래프 값 목록과 대조해 없는 값을 버리고, 정해진 틀로 Cypher를 만든다. 문법 오류가 생기지 않고,
   기간 기준(공개·발생)이 칸에 적힌 대로 들어간다.

틀로 만들 수 있는 질문(조건으로 거른 보고서·사고·원인·권고 목록)만 다룬다. 비교·차이처럼 틀에 없는 요구는 목록까지 내고
나머지는 답 쓰기 단계에 맡긴다.

동적 few-shot (slots-v2, --fewshot K): [질문 → 조건 칸] 예시 모음(slots_examples.jsonl)에서
지금 질문(상황 + 앞 질문 + 질문)과 임베딩(KURE, query)이 가장 가까운 K개를 골라 질문 앞에 보여 준다.
예시는 평가 질문·결과를 보지 않은 별도 작성자가 그래프 설명만 보고 썼고, 코드로 실행해 검증했다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.text2cypher.slots --set dev [--fewshot 4]
해석·기간 검사 (slots-v3, --check): 해석에 적은 분기·반기와 기간 칸이 어긋나면 차이를 알려 주고 한 번 다시 받는다.

출력: evaluation/results/t2c_slots-v1_{세트}.jsonl, few-shot이면 t2c_slots-v2-fs{K}_{세트}.jsonl,
      검사를 켜면 t2c_slots-v3_{세트}.jsonl (score.py로 채점)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..answer.generate import generator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .gold import GOLD
from .run import _call, _parse, build_user, execute
from .schema import GLOSSARY, value_lists

PROMPT_VERSION = "slots-v1"
EXAMPLES = ROOT / "backend/app/text2cypher/slots_examples.jsonl"
EMB_CACHE = ROOT / "data/processed/t2c/example_embeddings.json"
SLOT_KEYS = ("target", "date_basis", "date_from", "date_to", "accident_type", "accident_types_any", "train_types", "operators", "cause_keywords", "cause_keywords_main", "vehicle_classes", "main_cause_types", "no_main_cause_types", "rec_keywords", "freight", "places", "lines",
             "report_nos", "rec_orgs", "cause_kind", "recommendation_required", "urgent_only", "final_only", "interpretation",
             "not_in_graph", "subsets")
TARGETS = {"reports", "incidents", "causes", "recs"}
SLOT_ROWS = 5000   # 슬롯 쿼리는 ID 집합만 받는다. 권고 766건·원인 전체도 끊기지 않게 넉넉히 둔다
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

SYSTEM = """너는 철도사고 조사보고서 검색 시스템에서 질문의 조건을 정하는 작업자다. 쿼리는 쓰지 않는다.
질문을 읽고 아래 칸을 채워 JSON 하나만 낸다. 코드 블록이나 다른 말을 붙이지 않는다.

{
  "target": "reports | incidents | causes | recs",   무엇의 목록을 찾나 (보고서, 사고, 원인, 안전권고)
  "date_basis": "published | accident | null",       기간을 보고서 공개일로 거르나, 사고 발생일로 거르나
  "date_from": "YYYY-MM-DD 또는 null",
  "date_to": "YYYY-MM-DD 또는 null",
  "accident_type": "값 목록의 사고 종류 또는 null",
  "accident_types_any": [],   여러 사고 종류를 합쳐 한 집합으로 볼 때만 그 종류들 (규칙 8)
  "train_types": [],     사고를 낸 열차의 종류로 좁힐 때만 (값: 화물, 전동, 일반여객, 고속, 작업·장비, 시험·회송)
  "operators": [],       사고 열차를 운영한 기관으로 좁힐 때만 (값: 한국철도공사, 서울교통공사, 부산교통공사, 공항철도, 서울시메트로9호선, 에스알, 한국중부발전) (규칙 10)
  "freight": true | false | null,                      화물열차 사고만이면 true
  "places": [],          값 목록의 장소 이름 (질문·상황이 특정 장소를 가리킬 때만)
  "lines": [],           값 목록의 노선 line_id (특정 노선으로 좁힐 때만)
  "report_nos": [],      'ARAIB/R 연도-번호' 형식
  "rec_orgs": [],        권고를 받은 기관 이름 (값 목록)
  "cause_keywords": [],   원인의 내용으로 사고를 좁힐 때만, 원인 글에 들어 있을 짧은 낱말 (규칙 13)
  "cause_keywords_main": false,   cause_keywords를 주원인 글에서만 찾으면 true
  "main_cause_types": [],     주원인의 원인 유형으로 좁힐 때 (값: 관리 체계, 분기기, 선로, 신호·통신, 외부 요인, 운전 취급, 작업·관제 취급, 전기, 차량) (규칙 14)
  "no_main_cause_types": [],  주원인에 이 유형이 하나도 없는 사고만 (같은 값) (규칙 14)
  "vehicle_classes": [],      사고 열차의 차량 계열로 좁힐 때 (예: 8500호대 기관차, KTX-산천) (규칙 15)
  "rec_keywords": [],         권고의 내용(주제)으로 권고·사고를 좁힐 때, 권고 글에 들어 있을 짧은 낱말 (규칙 16)
  "cause_kind": "주원인 | 기여요인 | all",   원인을 셀 때: 주원인만, 기여요인만, 둘 다 (규칙 11)
  "recommendation_required": false,  안전권고가 나온(권고를 받은) 보고서의 사고·보고서만이면 true
  "urgent_only": false,  긴급권고만이면 true
  "final_only": false,   최종보고서만이면 true
  "interpretation": "질문을 어떻게 읽었는지 한 줄",
  "not_in_graph": "질문이 요구하지만 그래프에 없어 조건으로 못 옮긴 것 (없으면 빈 문자열)",
  "subsets": []          질문이 수·목록을 둘 이상 물을 때 둘째부터의 조건 (아래 규칙 5). 하나만 물으면 빈 목록
}

규칙
1. [업무 용어집]의 뜻을 먼저 따른다. 기간 칸은 반드시 날짜로 바꿔 적는다(예: 2026년 3분기 → 2026-07-01 ~ 2026-09-30).
2. 앞 질문을 잇는 질문은 앞 질문의 조건(기간, 기간 기준, 대상)을 그대로 이어받는다.
3. 질문·상황에 없는 조건은 만들지 않는다. 값은 [값 목록]의 글자 그대로 쓴다. 단, 질문이 대는 장소·노선·기관·보고서 번호가
   값 목록의 어느 값과도 같은 대상이 아니면(목록에 없는 이름) 빼지 말고 질문의 글자 그대로 그 칸에 적는다. 코드가 목록과
   대조해 그 이름으로는 조회하지 않는다. 옛 이름·줄임말처럼 목록의 값과 같은 대상이면 목록의 값으로 바꿔 적는다.
4. 그래프에 없는 것(이행 기록, 담당자, 정비, 민원)을 물으면, 그래프에 있는 부분(관련 권고·사고)을 target으로 정하고
   빠진 것을 not_in_graph에 적는다. 기준일은 코드가 따로 적용하니 date_to에 넣지 않아도 된다.
5. 한 질문이 서로 다른 조건의 수를 둘 이상 물으면(예: "작년에 공개된 보고서 몇 건, 그중 작년에 일어난 사고는?") 첫째의
   조건은 위 칸에 모두 적고, 둘째 수에만 붙는 조건을 subsets에 하나씩 적는다. 비교·원인 나누기·목록 설명처럼 수를 하나만
   묻거나, 같은 집합을 다른 단위로 세는 것(보고서 수와 그 사고 수, 권고 수와 그 사고 수)은 subsets를 쓰지 않는다.
   원소는 {"label": "그 수를 가리키는 짧은 말", "within": true | false, 조건 칸}이다. 조건 칸은 위와 같은 이름(date_basis,
   date_from, date_to, accident_type, accident_types_any, train_types, operators, cause_keywords, freight, places, lines, report_nos,
   rec_orgs, recommendation_required, urgent_only, final_only, main_cause_types, no_main_cause_types, vehicle_classes,
   rec_keywords)만 쓴다.
   "그중", "그 가운데"처럼 둘째가 첫째 집합 안이면 within: true로 두고 더 좁히는 칸만 적는다(첫째 조건에 더해 거른다).
   "A는 몇 건이고 B는 몇 건"처럼 둘째가 첫째 집합 안이 아니면 within: false로 두고, 기간처럼 둘이 함께 쓰는 조건까지
   포함해 둘째 집합의 조건을 모두 적는다(그 원소의 칸만으로 거른다).
   둘째 수의 조건을 첫째 칸에 섞지 않는다. 무엇의 수인지(target)는 첫째와 같다.
   "A와 B는 각각 몇 건"이면 첫째 칸에 A의 조건(함께 쓰는 기간 포함)을, subsets에 B를 within: false로 적는다.
   A와 B를 합친 전체를 첫째로 두고 A와 B를 둘 다 subsets에 넣지 않는다(묻지 않은 전체 수가 첫째 수가 된다).
6. 사고 종류는 질문이 말한 종류 하나를 값 목록의 단일 값으로 적는다("탈선 사고" → '탈선'). 코드가 '탈선·충돌' 같은
   복합 종류도 그 종류에 넣어 센다. 복합 값('탈선·충돌')은 질문이 그 복합 종류를 글자 그대로 말할 때만 쓴다.
   "탈선 사고와 충돌 사고"처럼 두 종류를 나눠 물으면 규칙 5대로 첫째는 '탈선', subsets에 '충돌'(within: false)이다.
7. "권고가 나온 사고", "권고를 받은 보고서"처럼 안전권고가 있는 것만 물으면 recommendation_required: true로 둔다.
   권고 수신기관이나 긴급권고가 정해져 있으면 rec_orgs·urgent_only만으로 충분하다. 대상이 권고(recs)면 쓰지 않는다.
8. "탈선하거나 충돌한 사고를 같이 보면", "화재와 폭발을 합쳐"처럼 여러 사고 종류를 하나의 집합으로 합쳐 보면
   accident_type은 null로 두고 accident_types_any에 그 종류들을 적는다(어느 하나라도 해당하면 넣는다). 종류마다 수를
   따로 물으면 규칙 6대로 subsets를 쓴다.
9. "전동열차", "장비열차·작업차", "고속열차", "여객열차"처럼 사고를 낸 열차의 종류로 좁히면 train_types에 적는다
   (전동열차 → 전동, 장비열차·모터카·작업차 → 작업·장비, KTX·SRT·고속열차 → 고속, 무궁화·새마을 등 여객열차 → 일반여객).
   화물열차는 freight: true로 적고 train_types에 넣지 않는다.
10. "부산교통공사에서 발생한", "서울교통공사 전동열차", "코레일 장비열차"처럼 사고가 난 운영기관으로 좁히면 operators에
   적는다(코레일·철도공사 → 한국철도공사, SR → 에스알). 권고를 받은 기관(rec_orgs)과 다르다. 권고 수신기관을 물을 때만
   rec_orgs를 쓴다.
11. 원인을 셀 때 "기여요인 기준", "사고를 키운 요인"처럼 기여요인만 물으면 cause_kind: 기여요인. "주원인", "직접 원인",
   "주된 원인"을 말하면 주원인. 그 밖에 "반복해서 나온 원인", "자주 나온 원인 유형", "어떤 문제가 많았나"처럼 원인을 가리지
   않고 물으면 all(주원인과 기여요인 모두)이다.
13. 질문이 원인의 내용으로 사고를 좁히면("차축 베어링 손상이 주원인", "레일 좌굴로 난 탈선", "베어링 결함으로 차축 절손")
   cause_keywords에 그 원인을 가리키는 짧은 낱말을 적는다(예: ["베어링"], ["좌굴", "장출"]). 원인 글에 그 낱말 중 하나라도
   든 사고만 남는다. "주원인"이라고 하면 cause_keywords_main: true(주원인 글에서만 찾는다).
12. "2016~2025년 장비열차 탈선", "2011년부터 2012년까지 발생한 사고"처럼 연도·날짜 범위가 사고를 꾸미고, 보고서 공개·
   실적·통계 자료를 말하지 않으면 date_basis는 accident(발생일)다. 용어집의 공개일 규칙은 "이번 분기", "올해"처럼
   기간을 가리키는 말이 통계·건수·회의 자료에 쓰일 때다.
14. "차량 문제가 주원인", "선로 쪽 원인", "신호 문제"처럼 원인의 분야(유형)로 좁히면 cause_keywords가 아니라
   main_cause_types에 정해진 유형 값을 적는다(차량 문제 → 차량, 선로·궤도 문제 → 선로). "선로 문제는 주원인에 없는",
   "차량 문제가 아닌"처럼 주원인에서 빼는 유형은 no_main_cause_types에 적는다. cause_keywords는 유형보다 좁은 원인
   내용(베어링, 좌굴, 비탈면)일 때만 쓴다.
15. "8500호대 기관차가 있던 사고", "KTX-산천 사고"처럼 차량 계열로 좁히면 vehicle_classes에 값 목록의 이름을 적는다.
16. "가드레일 권고", "탈선을 감지해 세우는 대책", "CCTV 설치 권고"처럼 권고의 주제로 권고를 고르거나 세면 target은 recs,
   rec_keywords에 권고 글에 들어 있을 짧은 낱말을 여럿 적는다(예: ["가드레일", "탈선방지"], ["탈선 감지", "탈선감지",
   "비상제동", "즉시 정지"]). 주제마다 수를 따로 물으면 규칙 5대로 둘째 주제를 subsets(within: false)에 적는다.
   "지금까지", "전체"처럼 기간을 말하지 않으면 기간 칸을 비운다. "어떤 조치를 요구했나", "무슨 권고가 나왔나"처럼 권고의
   내용을 물을 뿐 주제로 거르지 않으면 rec_keywords를 쓰지 않는다. 낱말은 띄어 쓴 말이 모두 들어 있으면 맞는 것으로 본다
   ("차륜 파손" → 차륜과 파손이 모두 든 글). 한 낱말에 두세 말을 넘기지 않는다.
17. 낱말 조건(cause_keywords, rec_keywords)은 후보를 넓게 모으는 칸이다. 결과는 답을 쓰는 쪽이 글을 읽고 다시 고른다.
   질문의 말 그대로의 구절만 넣지 말고, 같은 뜻의 다른 표현과 그 주제의 핵심 부품·장치 이름 하나도 함께 넣는다
   (예: 차륜 파손·균열 → ["차륜", "바퀴"], 탈선을 감지해 세우는 대책 → ["탈선 감지", "탈선감지", "탈선 정지", "탈선 비상제동"])."""


def catalog(drv) -> dict[str, set]:
    with drv.session() as s:
        return {
            "places": {r["v"] for r in s.run("MATCH (p:Place) RETURN p.name AS v")},
            "lines": {r["v"] for r in s.run("MATCH (l:Line) RETURN l.line_id AS v")},
            "rec_orgs": {r["v"] for r in s.run("MATCH (o:Organization) RETURN o.name AS v")},
            "report_nos": {r["v"] for r in s.run("MATCH (r:Report) WHERE r.report_no IS NOT NULL RETURN r.report_no AS v")},
            "accident_types": {r["v"] for r in s.run(
                "MATCH (i:Incident) WHERE i.accident_type IS NOT NULL RETURN DISTINCT i.accident_type AS v")},
            "operators": {r["v"] for r in s.run(
                "MATCH (i:Incident) WHERE i.operator IS NOT NULL RETURN DISTINCT i.operator AS v")},
            "cause_types": {r["v"] for r in s.run("MATCH (t:CauseType) RETURN t.name AS v")},
            "vehicle_classes": {r["v"] for r in s.run("MATCH (v:VehicleClass) RETURN v.name AS v")},
            "train_types": {r["v"] for r in s.run(
                "MATCH (v:Vehicle {role: '사고 열차'}) WHERE v.train_type IS NOT NULL RETURN DISTINCT v.train_type AS v")},
        }


def clean(c: dict, cat: dict) -> tuple[dict, list[str]]:
    """칸 값을 그래프 값과 대조한다. 버린 값은 notes로 돌려준다."""
    out, notes = dict(c), []
    if out.get("target") not in TARGETS:
        notes.append(f"target {out.get('target')!r} → reports")
        out["target"] = "reports"
    for k in ("places", "lines", "rec_orgs", "report_nos"):
        vals = out.get(k) or []
        keep = [v for v in vals if v in cat[k]]
        if len(keep) != len(vals):
            notes.append(f"{k}에서 그래프에 없는 값 버림: {sorted(set(vals) - set(keep))}")
        out[k] = keep
    t = out.get("accident_type")
    if t and not any(t in a for a in cat["accident_types"]):
        notes.append(f"사고 종류 {t!r} 버림")
        out["accident_type"] = None
    anys = [x for x in out.get("accident_types_any") or [] if isinstance(x, str)]
    keep = [x for x in anys if any(x in a for a in cat["accident_types"])]
    if len(keep) != len(anys):
        notes.append(f"합칠 사고 종류에서 그래프에 없는 값 버림: {sorted(set(anys) - set(keep))}")
    out["accident_types_any"] = keep if len(keep) > 1 else []
    if len(keep) == 1 and not out.get("accident_type"):   # 하나만 남으면 단일 종류 조건과 같다
        out["accident_type"] = keep[0]
    tt = [x for x in out.get("train_types") or [] if isinstance(x, str)]
    out["train_types"] = [x for x in tt if x in cat.get("train_types", set())]
    if len(out["train_types"]) != len(tt):
        notes.append(f"열차 종류에서 그래프에 없는 값 버림: {sorted(set(tt) - set(out['train_types']))}")
    ops = [x for x in out.get("operators") or [] if isinstance(x, str)]
    out["operators"] = [x for x in ops if x in cat.get("operators", set())]
    if len(out["operators"]) != len(ops):
        notes.append(f"운영기관에서 그래프에 없는 값 버림: {sorted(set(ops) - set(out['operators']))}")
    kws = [x.strip() for x in out.get("cause_keywords") or [] if isinstance(x, str) and len(x.strip()) >= 2]
    out["cause_keywords"] = kws[:5]
    out["cause_keywords_main"] = bool(kws) and out.get("cause_keywords_main") is True
    for k, ck in (("main_cause_types", "cause_types"), ("no_main_cause_types", "cause_types"), ("vehicle_classes", "vehicle_classes")):
        vals = [x for x in out.get(k) or [] if isinstance(x, str)]
        out[k] = [x for x in vals if x in cat.get(ck, set())]
        if len(out[k]) != len(vals):
            notes.append(f"{k}에서 그래프에 없는 값 버림: {sorted(set(vals) - set(out[k]))}")
    rk = [x.strip() for x in out.get("rec_keywords") or [] if isinstance(x, str) and len(x.strip()) >= 2]
    out["rec_keywords"] = rk[:8]
    if out.get("cause_kind") not in ("주원인", "기여요인", "all"):
        out["cause_kind"] = "주원인"
    for k in ("date_from", "date_to"):
        if out.get(k) and not DATE.match(str(out[k])):
            notes.append(f"{k} {out[k]!r} 형식이 아니라 버림")
            out[k] = None
    if out.get("date_basis") not in ("published", "accident"):
        out["date_basis"] = None
    if (out.get("date_from") or out.get("date_to")) and not out["date_basis"]:
        out["date_basis"] = "accident"
        notes.append("기간 기준이 없어 발생일로 둠")
    for k in ("recommendation_required", "urgent_only", "final_only"):   # "false" 같은 글자를 참으로 읽지 않게
        if k in out:
            out[k] = out[k] is True
    if "subsets" in c:
        out["subsets"], sub_notes = clean_subsets(c.get("subsets"), out["target"], cat, out)
        notes += sub_notes
        out, promo = promote_separate(out)
        notes += promo
    return out, notes


def _shared(c: dict) -> dict:
    """첫째 칸 가운데 집합을 거르는 조건만(SUB_KEYS). 빈 칸과 False(거르지 않음)는 뺀다. freight=False는 조건이다."""
    return {k: c[k] for k in SUB_KEYS if c.get(k) not in (None, "", [], False) or (k == "freight" and c.get(k) is False)}


def promote_separate(c: dict) -> tuple[dict, list[str]]:
    """slots-v7: "A와 B는 각각 몇 건"을 [전체, A(별개), B(별개)]로 옮긴 것을 [A, B(별개)]로 바로잡는다.

    2026-12-07 새 질문(new-separate-02, "2023년 이후 발생한 탈선 사고와 충돌 사고는 각각")에서 LLM이 첫째 칸에 공통 기간만
    두고 탈선·충돌을 둘 다 별개 subsets로 적어, 묻지 않은 전체 25건이 첫째 수가 됐다. 별개 원소가 둘 이상이고 모두
    첫째 칸의 조건을 그대로 담고 있으면(첫째 칸이 원소들의 공통 범위일 뿐이면) 첫째 칸은 따로 묻은 수가 아니다.
    첫째 원소를 첫째 집합으로 올린다. "그중"(within) 원소가 하나라도 있으면 첫째 수를 물은 것이라 건드리지 않는다.
    """
    subs = c.get("subsets") or []
    if len(subs) < 2 or any(s["within"] for s in subs) or unmatched(subs[0]["raw"], subs[0]["cond"]):
        return c, []   # 못 찾은 이름이 있는 원소는 올리지 않는다(run_subsets가 조회하지 않고 알림)
    main = _shared(c)
    if any(s["cond"].get(k) != v for s in subs for k, v in main.items()):
        return c, []
    first, rest = subs[0], subs[1:]
    out = {**c, **{k: None for k in SUB_KEYS if k not in ("freight",)}, "freight": None, **first["cond"], "subsets": rest}
    for k in ("places", "lines", "report_nos", "rec_orgs"):
        out[k] = out.get(k) or []
    for k in ("recommendation_required", "urgent_only", "final_only"):
        out[k] = bool(out.get(k))
    return out, [f"별개 집합이 모두 첫째 조건을 담고 있어 첫째 칸은 공통 범위일 뿐이라, '{first['label']}'을 첫째 집합으로 올림"]


SUB_KEYS = ("date_basis", "date_from", "date_to", "accident_type", "accident_types_any", "train_types", "operators", "cause_keywords", "cause_keywords_main", "vehicle_classes", "main_cause_types", "no_main_cause_types", "rec_keywords", "freight", "places", "lines", "report_nos", "rec_orgs",
            "recommendation_required", "urgent_only", "final_only")


def clean_subsets(subs, target: str, cat: dict, main: dict | None = None) -> tuple[list[dict], list[str]]:
    """slots-v6: 둘째부터의 수(subsets)를 하나씩 clean()과 같은 규칙으로 거른다.

    원소마다 {label, within, cond(거른 칸), raw(받은 칸)}. raw는 unmatched()가 버린 이름을 찾는 데 쓴다.
    조건 칸이 하나도 없는 원소는 첫째와 같은 집합이라 버린다(수를 옮겨 쓰는 일이 생기지 않게 메모만 남긴다).
    """
    out, notes = [], []
    for n, sub in enumerate(subs if isinstance(subs, list) else [], 1):
        if not isinstance(sub, dict):
            continue
        label = str(sub.get("label") or f"둘째 집합 {n}")
        raw = {k: sub[k] for k in SUB_KEYS if k in sub}
        cond, sub_notes = clean({**raw, "target": target}, cat)
        cond = {k: cond[k] for k in SUB_KEYS if cond.get(k) not in (None, "", [], False) or (k == "freight" and cond.get(k) is False)}
        notes += [f"[{label}] {x}" for x in sub_notes]
        if not cond and not any(raw.get(k) for k in NAMED):
            notes.append(f"[{label}] 조건 칸이 비어 첫째와 같은 집합이라 따로 세지 않음")
            continue
        within = sub.get("within") is not False
        if not within and main and (main.get("date_from") or main.get("date_to"))                 and not (cond.get("date_from") or cond.get("date_to")):
            # "2020년 이후 공개 기준으로 A는 몇 건, B는 몇 건": 별개 집합에 기간이 빠지면 전체 기간을 세게 된다(hold2-06에서
            # 12 대신 44). 기간은 두 수가 함께 쓰는 조건으로 보고 첫째의 기간을 잇는다.
            cond.update({k: main[k] for k in ("date_basis", "date_from", "date_to") if main.get(k)})
            notes.append(f"[{label}] 별개 집합에 기간이 없어 첫째 집합의 기간을 이어받음")
        out.append({"label": label, "within": within, "cond": cond, "raw": raw})
    return out, notes


NAMED = ("places", "lines", "rec_orgs", "report_nos")
_NAMED_KO = {"places": "장소", "lines": "노선", "rec_orgs": "권고 수신기관", "report_nos": "보고서 번호"}


def unmatched(raw: dict | None, cond: dict | None) -> dict[str, list]:
    """사용자가 댄 이름 가운데 그래프 값 목록에 없어 clean()이 버린 것. {칸: 버린 값}.

    하나도 안 남으면 조건이 사라져 전체(전국·모든 기관) 집계가 되고, 일부만 남으면 "서울역과 가상역"을 물었는데
    서울역만 센 수가 두 곳의 수처럼 나간다(2026-12-07 점검). 둘 다 쿼리를 돌리지 않고 찾지 못한 이름을 알린다.
    clean()은 글자가 같은 값만 남기므로, 남은 이름은 사용자가 댄 이름 그대로다.
    """
    if raw is None or cond is None:   # cond가 빈 dict여도(둘째 집합의 이름이 모두 버려짐) 버린 이름을 찾는다
        return {}
    out = {}
    for k in NAMED:
        dropped = set(raw.get(k) or []) - set(cond.get(k) or [])
        if dropped:
            out[k] = sorted(dropped)
    return out


def unmatched_note(miss: dict[str, list]) -> str:
    named = ", ".join(f"{_NAMED_KO[k]} {', '.join(map(repr, v))}" for k, v in miss.items())
    return (f"그 이름으로 찾은 결과 없음: {named}은(는) 그래프 값 목록에 없어 조회하지 않았다"
            "(그 이름을 빼고 나머지나 전체로 세지 않음)")


CARRY_VERSION = "slots-v12"   # v12(2026-12-09, 확인용 새 질문의 남은 실패): 주원인 유형 있음·없음(main_cause_types·no_main_cause_types, ncn-02·04),
# 차량 계열(vehicle_classes, ncn-02), 권고 주제 낱말(rec_keywords, ngl-03).
# v11   # v11(2026-12-08, 유형별 평가 전체 실패 분석): 원인 낱말 조건(cause_keywords, gl-03·06, cn-01·06), 원인을 가리지 않는 질문은 all(gl-09·10).
# v10   # v10(2026-12-08, 유형별 평가 개선용): 운영기관(operators) 칸이 없어 "부산교통공사에서 발생한"이 빠졌다(ag-05·gl-05·gl-07). 기여요인만 세기(cause_kind 기여요인, gl-05).
#   같은 날 고침: 둘째 집합 칸 목록에 operators 등이 없어 "각각" 둘째 집합에서 운영기관이 빠졌다(ag-05). 연도 범위가 사고를 꾸미면 발생일(규칙 12, gl-04·05).
# v9   # v9(2026-12-08, 유형별 평가): 여러 사고 종류 합집합(accident_types_any), 사고 열차 종류(train_types).
                             # v8: 별개 집합이 대상마다 붙인 사고 종류·화물 조건을 이어받음(inherit_common). v7: 권고가 나온 사고 조건(recommendation_required), "각각" 두 집합의 짜임 바로잡기
                             # (promote_separate·structure_issue), 용어집에 '탈선·충돌'·"N년 이후" 규칙.
                             # v6: 이름 일부만 찾아도 조회 안 함, 한 질문의 둘째 수를 subsets로 따로 셈, 사고·보고서
                             # 집합에도 긴급권고 조건을 걺, 권고 결과에 사고 ID를 실음. v5: 보고서 번호·긴급·최종만 조건도 넘기고, 화물 아님(False)을 남김. v4: 앞 질문의 조건 + 기준 이어받기
CARRY_KEYS = ("target", "date_basis", "date_from", "date_to", "accident_type", "accident_types_any", "train_types", "operators", "cause_keywords", "cause_keywords_main", "vehicle_classes", "main_cause_types", "no_main_cause_types", "rec_keywords", "freight", "places", "lines",
              "report_nos", "rec_orgs", "cause_kind", "recommendation_required", "urgent_only", "final_only")
# 기간 기준을 바꾸라는 말. 이 말이 없으면 같은 기간을 묻는 이어진 질문은 앞 질문의 기준을 따른다.
_BASIS_WORDS = re.compile(r"발생|일어나|일어난|일어났|공개|발표|발간|기준")
_BASIS_NAME = {"published": "보고서 공개일", "accident": "사고 발생일"}


def carry_view(c: dict | None) -> dict:
    """다음 질문으로 넘길 조건. 빈 칸은 뺀다. freight=False는 "화물 아님"이라 남기고, urgent_only·final_only의 False는
    "거르지 않음"과 같아 뺀다."""
    if not c:
        return {}
    return {k: c[k] for k in CARRY_KEYS
            if c.get(k) not in (None, "", []) and not (c[k] is False and k != "freight")}


def inherit_basis(prev: dict | None, cond: dict, question: str) -> tuple[dict, str | None]:
    """slots-v4: 이어진 질문이 앞 질문과 같은 기간인데 기간 기준만 바뀌었고, 질문에 기준을 바꾸라는 말이 없으면 앞 기준으로 되돌린다.

    2026-12-06 화면 확인: "이번 분기 사고 통계"(공개일 기준 3건) 다음 "그중 화물열차 사고는 어디였어?"에서
    LLM이 '어디서 일어났나'로 읽어 발생일 기준으로 바꿨고 0건이 나왔다. 업무 용어집은 "그중"이면 앞 조건을 잇는다고 한다.
    """
    if not prev or not prev.get("date_basis") or not cond.get("date_basis"):
        return cond, None
    same_period = (cond.get("date_from"), cond.get("date_to")) == (prev.get("date_from"), prev.get("date_to"))
    if not same_period or cond["date_basis"] == prev["date_basis"] or _BASIS_WORDS.search(question or ""):
        return cond, None
    note = (f"앞 질문과 같은 기간인데 기간 기준이 {_BASIS_NAME[cond['date_basis']]}로 바뀌어, "
            f"기준을 바꾸라는 말이 없으므로 앞 질문의 {_BASIS_NAME[prev['date_basis']]} 기준을 이어받음")
    return {**cond, "date_basis": prev["date_basis"]}, note


CHECK_VERSION = "slots-v3"
_QUARTER = re.compile(r"(?:(\d{4})\s*년\s*)?([1-4])\s*분기")
_HALF = re.compile(r"(?:(\d{4})\s*년\s*)?(상|하)\s*반기")
_LAST_DAY = {3: 31, 6: 30, 9: 30, 12: 31}


def periods_in(text: str, year: str | None) -> list[tuple[str, str]]:
    """해석 글에 적힌 분기·반기를 (시작일, 끝일)로. 연도가 없으면 year를 쓴다(그것도 없으면 건너뛴다)."""
    out = []
    for m in _QUARTER.finditer(text or ""):
        y, q = m.group(1) or year, int(m.group(2))
        if y:
            end = q * 3
            out.append((f"{y}-{end - 2:02d}-01", f"{y}-{end:02d}-{_LAST_DAY[end]}"))
    for m in _HALF.finditer(text or ""):
        y = m.group(1) or year
        if y:
            out.append((f"{y}-01-01", f"{y}-06-30") if m.group(2) == "상" else (f"{y}-07-01", f"{y}-12-31"))
    return out


def period_mismatch(c: dict) -> str | None:
    """해석에 적은 분기·반기와 기간 칸(date_from~date_to)이 다르면 그 차이를 한 줄로, 같거나 해석에 기간이 없으면 None.

    s3-5(2026-12-06)에서 해석은 "2분기"인데 기간 칸은 3분기 날짜였다. 쿼리는 기간 칸으로 만들어지므로 둘이 어긋나면
    어느 한쪽이 틀렸다. 어느 쪽이 맞는지는 코드가 정하지 않고 LLM에게 다시 묻는다(check_and_retry).
    """
    year = (c.get("date_from") or c.get("date_to") or "")[:4] or None
    ps = periods_in(c.get("interpretation", ""), year)
    if not ps:
        return None
    want = (min(p[0] for p in ps), max(p[1] for p in ps))
    have = (c.get("date_from"), c.get("date_to"))
    if have == want:
        return None
    return f"해석에는 {want[0]} ~ {want[1]} 기간이 적혀 있는데 기간 칸은 {have[0]} ~ {have[1]}이다"


def question_of(user: str) -> str:
    """build_user가 만든 입력에서 질문 문장만(맨 끝 [질문] 칸). 대화 맥락·예시의 글자로 검사하지 않게 한다."""
    return user.rsplit("[질문]\n", 1)[-1].strip()


def structure_issue(c: dict, question: str) -> str | None:
    """slots-v7: 질문과 조건 칸의 짜임이 어긋나면 그 차이를 한 줄로. 해석·기간 검사처럼 LLM에게 한 번 다시 묻는다.

    2026-12-07 새 질문(new-separate-01, "2020~2022년 발생한 탈선 사고와 충돌 사고는 각각 몇 건")에서 LLM이 두 종류를
    복합 값 '탈선·충돌' 하나로 적어 0건이 나왔다. 사용자 결정(2026-12-07)으로 '탈선·충돌' 사고는 탈선과 충돌 각각에
    들어가고 코드는 단일 값으로 그 사고까지 센다(CONTAINS). 복합 값은 질문이 그 글자를 그대로 쓸 때만 맞다.
    """
    issues = []
    for label, cond in [("첫째 집합", c), *[(s["label"], s["cond"]) for s in c.get("subsets") or []]]:
        t = cond.get("accident_type")
        if t and "·" in t and t not in question:
            parts = " / ".join(f"'{x}'" for x in t.split("·"))
            issues.append(f"{label}의 사고 종류를 복합 값 '{t}'로 적었지만 질문은 그 복합 종류를 말하지 않는다. "
                          f"단일 값({parts})을 쓰면 코드가 복합 종류 사고도 포함해 센다. 두 종류를 나눠 물으면 규칙 5대로 "
                          "첫째와 subsets(within: false)로 나눈다")
    if "각각" in question and "몇" in question and not c.get("subsets"):
        issues.append("질문이 둘 이상 대상의 수를 '각각' 묻는데 subsets가 비어 있다. 대상마다 따로 세야 하면 규칙 5대로 "
                      "첫째 칸에 첫 대상, subsets에 나머지를 적는다. 한 집합의 수만 묻는 질문이면 그대로 다시 낸다")
    return " / ".join(issues) or None


def _names(cond: dict | None) -> list[str]:
    names = [str(v) for k in NAMED for v in (cond or {}).get(k) or []]
    return names + [n.split()[-1] for n in names if " " in n]   # '한국철도공사 경부선' → '경부선'


def _before(question: str, word: str, first: dict) -> bool:
    """조건 말이 첫째 집합의 이름보다 앞에 있으면("충돌 사고 가운데 대구역과 서울역은") 두 이름에 함께 걸린다."""
    pos = [question.find(n) for n in _names(first) if n and n in question]
    return bool(pos) and 0 <= question.find(word) < min(pos)


def _after(question: str, word: str, sub: dict) -> bool:
    """조건 말이 둘째 집합의 이름(노선·장소 등) 뒤에 나오면 두 이름에 함께 걸린 말이다("중앙선과 경부선에서 난 탈선 사고").
    "경부선 탈선 사고와 호남선 사고"처럼 둘째 이름 앞에만 있으면 첫째에만 걸린다."""
    pos = [question.find(n) for n in _names(sub.get("raw")) if n and n in question]
    return bool(pos) and question.rfind(word) > max(pos)


def inherit_common(c: dict, question: str) -> tuple[dict, list[str]]:
    """slots-v8: 별개 집합(within: false)이 첫째와 함께 쓰는 사고 종류·화물 조건을 빠뜨리면 잇는다.

    hold3-04("중앙선 탈선 사고와 호남선 탈선 사고를 따로따로")에서 둘째 집합에 노선만 적고 '탈선'을 빠뜨려 호남선 사고
    전체를 셌다. 질문이 그 조건 말을 두 번 이상 쓰거나(대상마다 붙임) 둘째 집합의 이름 뒤에 쓰면("중앙선과 경부선에서
    난 탈선 사고", hold4-01) 두 집합이 함께 쓰는 조건으로 본다. "경부선 탈선 사고와 호남선 사고 전체"처럼 둘째 이름
    앞에만 있거나, 둘째가 자기 사고 종류를 따로 가지면("탈선 사고와 충돌 사고") 건드리지 않는다.
    """
    notes = []
    subs = []
    c = dict(c)
    t = c.get("accident_type")
    no_freight = re.search(r"여객|화물(열차)?(이|가)? ?아닌|화물(열차)? ?(외|제외)", question)
    for s in c.get("subsets") or []:
        cond = dict(s["cond"])
        if not s["within"]:
            for k in NAMED:   # 첫째 칸에 둘째 집합의 이름까지 넣은 경우("태백선과 영동선의 …" → 첫째 [태백선, 영동선])
                mine = set(cond.get(k) or [])
                if mine and len(c.get(k) or []) > len(mine) and mine <= set(c.get(k) or []):
                    c[k] = [v for v in c[k] if v not in mine]
                    notes.append(f"[{s['label']}] 첫째 집합에 들어간 둘째 집합의 이름({', '.join(sorted(mine))})을 첫째에서 뺌")
            if t and not cond.get("accident_type") and all(
                    question.count(x) >= 2 or _after(question, x, s) or _before(question, x, c) for x in t.split("·")):
                cond["accident_type"] = t
                notes.append(f"[{s['label']}] 질문이 사고 종류 '{t}'를 두 대상에 함께 걸어 별개 집합에도 이어받음")
            if c.get("freight") is True and cond.get("freight") is None and (
                    question.count("화물") >= 2 or _after(question, "화물", s) or _before(question, "화물", c)):
                cond["freight"] = True
                notes.append(f"[{s['label']}] 질문이 '화물'을 두 대상에 함께 걸어 별개 집합에도 이어받음")
            if cond.get("freight") is False and not no_freight:
                del cond["freight"]
                notes.append(f"[{s['label']}] 질문이 화물 아닌 사고를 말하지 않아 '화물 아님' 조건을 뺌")
        subs.append({**s, "cond": cond})
    return ({**c, "subsets": subs} if notes else c), notes


def check_and_retry(gen, system: str, user: str, cat: dict) -> dict:
    """slots-v3: 조건을 받아 해석·기간이 어긋나면 그 차이를 알려 주고 한 번만 다시 받는다.
    slots-v7: 질문과 조건의 짜임이 어긋나도(structure_issue) 같이 알려 한 번만 다시 받는다.

    돌려주는 것: {raw, cond, notes, retried, mismatch, seconds}. 다시 받은 뒤에도 어긋나면 mismatch를 남긴다.
    """
    question = question_of(user)
    rec = _call(gen, system, user)
    raw = _parse(rec["raw"])
    seconds = rec["seconds"]
    if not raw:
        return {"raw": rec["raw"], "cond": None, "notes": ["형식 깨짐"], "retried": False, "mismatch": None,
                "seconds": seconds}
    cond, notes = clean(raw, cat)

    def problems(cd):
        return " / ".join(x for x in (period_mismatch(cd), structure_issue(cd, question)) if x) or None

    miss = problems(cond)
    retried = False
    if miss:
        retried = True
        fb = (user + "\n\n[앞 답의 문제] 앞서 낸 조건: " + json.dumps({k: raw.get(k) for k in SLOT_KEYS}, ensure_ascii=False)
              + f"\n{miss}. 질문과 기준일을 다시 읽고 바로잡아, JSON 하나만 다시 내라.")
        rec2 = _call(gen, system, fb)
        seconds += rec2["seconds"]
        raw2 = _parse(rec2["raw"])
        if raw2:
            cond, notes = clean(raw2, cat)
            notes = notes + [f"조건을 다시 받음: {miss}"]
            raw, miss = raw2, problems(cond)
    if cond:
        before = {k: set(cond.get(k) or []) for k in NAMED}
        cond, common = inherit_common(cond, question)
        cond, grounded = ground_keywords(cond, question)
        notes = notes + common + grounded
        moved = {k: before[k] - set(cond.get(k) or []) for k in NAMED}
        if any(moved.values()) and isinstance(raw, dict):   # 둘째 집합으로 옮긴 이름은 첫째의 '못 찾은 이름'이 아니다
            raw = {**raw, **{k: [v for v in raw.get(k) or [] if v not in moved[k] and
                                 not any(str(m).endswith(str(v)) for m in moved[k])] for k in NAMED if moved[k]}}
    return {"raw": raw, "cond": cond, "notes": notes, "retried": retried, "mismatch": miss, "seconds": seconds}


def ground_keywords(c: dict, question: str) -> tuple[dict, list[str]]:
    """낱말 조건이 질문에 없는 말로만 되어 있으면 버린다(slots-v12, 2026-12-09 확인용 nag-03).

    "사고별로 어떤 조치를 요구했는지"에 모델이 ["운행 제한", "고장열차 구원"]을 넣어 긴급권고 4건이 0건이 됐다.
    낱말마다 앞 두 글자가 질문에 하나라도 있으면 둔다(질문의 말을 바꿔 쓴 낱말은 남긴다).
    """
    out, notes = dict(c), []
    for k in ("cause_keywords", "rec_keywords"):
        kws = out.get(k) or []
        if kws and not any(t[:2] in question for w in kws for t in w.split()):
            notes.append(f"{k} {kws}는 질문에 없는 말이라 버림")
            out[k] = []
            if k == "cause_keywords":
                out["cause_keywords_main"] = False
    return out, notes


def _filters(c: dict, sfx: str = "") -> tuple[list[str], dict]:
    """조건 칸 → (WHERE 조각들, 매개변수). sfx는 둘째 집합의 매개변수 이름이 첫째와 겹치지 않게 붙인다."""
    where, params = [], {}
    col = {"published": "rep.published_date", "accident": "i.accident_date"}.get(c.get("date_basis"))
    if col and c.get("date_from"):
        where.append(f"{col} >= $date_from{sfx}")
        params[f"date_from{sfx}"] = c["date_from"]
    if col and c.get("date_to"):
        where.append(f"{col} <= $date_to{sfx}")
        params[f"date_to{sfx}"] = c["date_to"]
    if c.get("accident_type"):
        where.append(f"i.accident_type CONTAINS $accident_type{sfx}")
        params[f"accident_type{sfx}"] = c["accident_type"]
    if c.get("accident_types_any"):
        where.append(f"any(t IN $accident_types_any{sfx} WHERE i.accident_type CONTAINS t)")
        params[f"accident_types_any{sfx}"] = list(c["accident_types_any"])
    if c.get("train_types"):
        where.append(f"EXISTS {{ MATCH (rep)-[:INVOLVED]->(v:Vehicle {{role: '사고 열차'}}) WHERE v.train_type IN $train_types{sfx} }}")
        params[f"train_types{sfx}"] = list(c["train_types"])
    if c.get("cause_keywords"):
        main = " AND ck.kind = '주원인'" if c.get("cause_keywords_main") else ""
        where.append(f"EXISTS {{ MATCH (rep)-[:FOUND_CAUSE]->(ck:Cause) WHERE any(w IN $cause_keywords{sfx} "
                     f"WHERE all(t IN split(w, ' ') WHERE ck.text CONTAINS t)){main} }}")
        params[f"cause_keywords{sfx}"] = list(c["cause_keywords"])
    if c.get("main_cause_types"):
        where.append(f"EXISTS {{ MATCH (rep)-[:FOUND_CAUSE]->(mc:Cause {{kind: '주원인'}})-[:OF_TYPE]->(mt:CauseType) "
                     f"WHERE mt.name IN $main_cause_types{sfx} }}")
        params[f"main_cause_types{sfx}"] = list(c["main_cause_types"])
    if c.get("no_main_cause_types"):
        where.append(f"NOT EXISTS {{ MATCH (rep)-[:FOUND_CAUSE]->(nc:Cause {{kind: '주원인'}})-[:OF_TYPE]->(nt:CauseType) "
                     f"WHERE nt.name IN $no_main_cause_types{sfx} }}")
        params[f"no_main_cause_types{sfx}"] = list(c["no_main_cause_types"])
    if c.get("vehicle_classes"):
        where.append(f"EXISTS {{ MATCH (rep)-[:INVOLVED]->(:Vehicle)-[:OF_CLASS]->(vc:VehicleClass) WHERE vc.name IN $vehicle_classes{sfx} }}")
        params[f"vehicle_classes{sfx}"] = list(c["vehicle_classes"])
    if c.get("rec_keywords"):
        params[f"rec_keywords{sfx}"] = list(c["rec_keywords"])
        if c["target"] != "recs":
            where.append(f"EXISTS {{ MATCH (rep)-[:ISSUED]->(kx:Recommendation) WHERE any(w IN $rec_keywords{sfx} "
                         f"WHERE all(t IN split(w, ' ') WHERE kx.text CONTAINS t)) }}")
    if c.get("operators"):
        where.append(f"i.operator IN $operators{sfx}")
        params[f"operators{sfx}"] = list(c["operators"])
    if c.get("freight") is not None:
        where.append(f"i.freight = $freight{sfx}")
        params[f"freight{sfx}"] = bool(c["freight"])
    if c.get("places"):
        where.append(f"EXISTS {{ MATCH (i)-[:AT]->(p:Place) WHERE p.name IN $places{sfx} }}")
        params[f"places{sfx}"] = list(c["places"])
    if c.get("lines"):
        where.append(f"EXISTS {{ MATCH (i)-[:ON_LINE]->(l:Line) WHERE l.line_id IN $lines{sfx} }}")
        params[f"lines{sfx}"] = list(c["lines"])
    if c.get("report_nos"):
        where.append(f"rep.report_no IN $report_nos{sfx}")
        params[f"report_nos{sfx}"] = list(c["report_nos"])
    if c.get("final_only"):
        where.append("rep.report_kind = '최종'")
    if c.get("rec_orgs"):
        params[f"rec_orgs{sfx}"] = list(c["rec_orgs"])
    if c["target"] != "recs" and (c.get("rec_orgs") or c.get("urgent_only") or c.get("recommendation_required")):
        # 권고 조건은 같은 권고 하나에 함께 건다(그 기관이 받은 긴급권고). 2026-12-07 전에는 target이 recs가 아니면
        # urgent_only를 버려 "긴급권고가 나온 사고"가 모든 사고로 나왔다(edge-13). slots-v7: 기관·긴급 조건 없이
        # "권고가 나온 사고"만 물어도(recommendation_required) 같은 보고서에 권고가 있는지 건다(edge-11).
        rec = "(:Recommendation {urgent: true})" if c.get("urgent_only") else "(:Recommendation)"
        org = f"-[:TO]->(o:Organization) WHERE o.name IN $rec_orgs{sfx}" if c.get("rec_orgs") else ""
        where.append(f"EXISTS {{ MATCH (rep)-[:ISSUED]->{rec}{org} }}")
    return where, params


def build_cypher(c: dict, as_of: str | None, sub: dict | None = None) -> tuple[str, dict]:
    """조건 칸 → (Cypher, 매개변수). 칸 값은 글자로 이어 붙이지 않고 드라이버 매개변수($이름)로 넘긴다.

    값은 clean()이 값 목록과 대조했지만, LLM이 만든 글이 쿼리 문법에 섞일 길을 아예 두지 않는다(검사 16번).
    sub(clean_subsets의 원소)를 주면 둘째 집합을 만든다. within이면 첫째 조건에 sub 조건을 더하고(그중), 아니면
    첫째의 무엇(target)만 이어받아 sub 조건으로만 거른다. 첫째 조건의 date_basis 한 칸을 바꿔 쓰지 않고 따로 더하므로
    "공개일 2025년이면서 발생일 2025년"을 낼 수 있다.
    """
    where, params = [], {}
    if as_of:
        where.append("rep.published_date <= $as_of")
        params["as_of"] = as_of
    sc = {**(sub or {}).get("cond", {}), "target": c["target"]} if sub else None
    base = c if not sub or sub.get("within") else {"target": c["target"]}
    w, p = _filters(base)
    where, params = where + w, {**params, **p}
    if sc:
        w, p = _filters(sc, "_s")
        where, params = where + w, {**params, **p}
    cy = "MATCH (rep:Report)-[:ABOUT]->(i:Incident)" + ("\nWHERE " + "\n  AND ".join(where) if where else "")
    t = c["target"]
    if t in ("reports", "incidents"):
        return cy + "\nRETURN i.incident_id AS incident_id, collect(DISTINCT rep.report_id) AS report_ids, " \
                    "i.accident_date AS accident_date, i.title AS title ORDER BY accident_date", params
    if t == "causes":
        kind = {"all": "", "기여요인": " WHERE c.kind = '기여요인'"}.get(c.get("cause_kind"), " WHERE c.kind = '주원인'")
        return cy + f"\nMATCH (rep)-[:FOUND_CAUSE]->(c:Cause){kind}" \
                    "\nRETURN rep.report_id AS report_id, i.incident_id AS incident_id, c.cause_id AS cause_id, " \
                    "c.kind AS kind, c.text AS text ORDER BY cause_id", params
    rec_where = []
    for src, sfx in ((base, ""), (sc or {}, "_s")):   # _filters가 같은 이름($rec_orgs, $rec_orgs_s)으로 매개변수를 넣었다
        if src.get("urgent_only") and "x.urgent = true" not in rec_where:
            rec_where.append("x.urgent = true")
        if src.get("rec_orgs"):
            rec_where.append(f"EXISTS {{ MATCH (x)-[:TO]->(o:Organization) WHERE o.name IN $rec_orgs{sfx} }}")
        if src.get("rec_keywords"):
            rec_where.append(f"any(w IN $rec_keywords{sfx} WHERE all(t IN split(w, ' ') WHERE x.text CONTAINS t))")
    return cy + "\nMATCH (rep)-[:ISSUED]->(x:Recommendation)" + (" WHERE " + " AND ".join(rec_where) if rec_where else "") \
        + "\nOPTIONAL MATCH (x)-[:TO]->(o:Organization)" \
          "\nRETURN rep.report_id AS report_id, i.incident_id AS incident_id, x.rec_id AS rec_id, x.number AS number, " \
          "collect(o.name) AS orgs ORDER BY rec_id", params   # 사고 ID: 권고가 여러 개 붙은 사고를 한 번만 셀 수 있게


def run_subsets(drv, c: dict, as_of: str | None, max_rows: int) -> list[dict]:
    """둘째부터의 집합을 하나씩 따로 조회한다. 첫째 결과에서 수를 옮겨 쓰지 않는다.

    이름을 그래프에서 못 찾은 원소는 조회하지 않는다(unmatched와 같은 규칙). 돌려주는 원소: {label, within, conditions, status, rows, error}.
    """
    out = []
    for sub in c.get("subsets") or []:
        miss = unmatched(sub["raw"], sub["cond"])
        head = {"label": sub["label"], "within": sub["within"], "conditions": sub["cond"]}
        if miss:
            out.append({**head, "status": "unmatched", "rows": [], "error": unmatched_note(miss), "truncated": False})
            continue
        out.append({**head, **execute(drv, *build_cypher(c, as_of, sub), max_rows=max_rows)})
    return out


_SUB_ID = {"reports": ("reports", "보고서"), "incidents": ("incidents", "사고"), "causes": ("causes", "원인"), "recs": ("recs", "권고")}


SUB_DETAIL_MAX = 12   # 하위 집합 사고가 이보다 많으면 사고별 글을 싣지 않는다(근거 길이)


def _subset_detail(drv, incs: list[str], cond: dict) -> list[str]:
    """낱말 조건 하위 집합의 사고마다 제목과 낱말이 든 원인·권고 글을 한 줄씩(2026-12-11, 최종 테스트 fgl-11).

    예전에는 사고 번호만 실어, 답 쓰기가 후보를 읽고 고를 수 없어 근거가 따로 있는 사고만 셌다(4건 후보 중 2건만 확인).
    """
    kws = [k for k in (cond.get("cause_keywords") or []) + (cond.get("rec_keywords") or []) if k]
    if not kws or not incs or len(incs) > SUB_DETAIL_MAX or drv is None:
        return []
    rows = drv.execute_query("""
        MATCH (i:Incident) WHERE i.incident_id IN $incs
        OPTIONAL MATCH (i)<-[:ABOUT]-(r:Report)
        OPTIONAL MATCH (r)-[:FOUND_CAUSE]->(c:Cause) WHERE any(k IN $kws WHERE c.text CONTAINS k)
        OPTIONAL MATCH (r)-[:ISSUED]->(x:Recommendation) WHERE any(k IN $kws WHERE x.text CONTAINS k)
        RETURN i.incident_id AS id, i.accident_date AS d, i.title AS t,
               collect(DISTINCT c.kind + ': ' + c.text)[..2] AS cs, collect(DISTINCT x.text)[..2] AS xs
        ORDER BY d""", incs=incs, kws=kws).records
    out = []
    for r in rows:
        bits = [f"원인({c[:160]})" for c in r["cs"] if c] + [f"권고({x[:120]})" for x in r["xs"] if x]
        out.append((f"  - 후보 사고 {r['id']} {r['d']} {r['t']}: " + ("; ".join(bits) if bits else "낱말이 든 원인·권고 글 없음")).replace("\n", " "))
    return out


def subset_notes(subs: list[dict] | None, target: str, drv=None) -> list[str]:
    """둘째부터의 집합 결과를 근거 메모 한 줄씩으로. 사고 수는 서로 다른 사고, 보고서·원인·권고는 그 ID 수.
    drv를 주면 낱말 조건 하위 집합의 사고마다 제목과 낱말이 든 원인·권고 글을 덧붙인다."""
    from .gold import ids_in
    lines = []
    for s in subs or []:
        cond = json.dumps(s["conditions"], ensure_ascii=False)
        scope = "첫째 집합 안에서" if s["within"] else "첫째와 별개로"
        head = f"하위 집계 '{s['label']}'({scope}, 더한 조건 {cond})"
        if s["status"] != "ok":
            lines.append(f"{head}: 조회하지 않음/실패({s['status']}: {s.get('error', '')}). 이 수는 알 수 없다")
            continue
        incs = sorted(ids_in(s["rows"], "incidents"))
        reps = sorted(ids_in(s["rows"], "reports"))
        if target in ("causes", "recs"):
            kind, ko = _SUB_ID[target]
            ids = sorted(ids_in(s["rows"], kind))
            lines.append(f"{head}: {ko} {len(ids)}건" + (f" ({', '.join(ids)})" if ids else " (조건에 맞는 것 없음)"))
        else:
            lines.append(f"{head}: 사고 {len(incs)}건, 보고서 {len(reps)}건"
                         + (f" (사고 {', '.join(incs)})" if incs else
                            " (기준일까지 공개된 조사보고서를 조회한 결과, 이 조건에 맞는 사고가 없다. 이 수는 0건으로 답할 수 있다)")
                         + (" [결과 일부만]" if s.get("truncated") else ""))
        lines += _subset_detail(drv, incs, s["conditions"])
    return lines


def query_text(item: dict) -> str:
    return " ".join([item.get("context") or "", *(item.get("previous") or []), item["question"]]).strip()


class FewShot:
    """예시 모음에서 지금 질문과 가장 비슷한 k개를 고른다. 예시 임베딩은 캐시한다."""

    def __init__(self, k: int) -> None:
        from ..ingest.stages.embed import Embedder
        self.k = k
        self.embedder = Embedder()
        self.examples = [json.loads(l) for l in EXAMPLES.read_text(encoding="utf-8").splitlines() if l.strip()]
        cache = json.loads(EMB_CACHE.read_text(encoding="utf-8")) if EMB_CACHE.exists() else {}
        keys = [hashlib.sha256(query_text(e).encode()).hexdigest()[:16] for e in self.examples]
        missing = [i for i, key in enumerate(keys) if key not in cache]
        if missing:
            vecs = self.embedder([query_text(self.examples[i]) for i in missing], "query")
            for i, v in zip(missing, vecs):
                cache[keys[i]] = v
            EMB_CACHE.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(EMB_CACHE, json.dumps(cache))
        self.vecs = [cache[key] for key in keys]

    @staticmethod
    def _cos(a, b) -> float:
        return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))

    def pick(self, item: dict) -> list[dict]:
        qv = self.embedder([query_text(item)], "query")[0]
        ranked = sorted(range(len(self.examples)), key=lambda i: -self._cos(qv, self.vecs[i]))
        return [self.examples[i] for i in ranked[:self.k]]


def render_examples(examples: list[dict]) -> str:
    parts = []
    for n, e in enumerate(examples, 1):
        head = build_user({k: e.get(k) for k in ("question", "as_of", "context", "previous")})
        slots = {k: e["slots"].get(k) for k in SLOT_KEYS}
        parts.append(f"(예시 {n})\n{head}\n→ {json.dumps(slots, ensure_ascii=False)}")
    return ("[비슷한 질문의 예시] 아래는 다른 질문을 조건 칸으로 옮긴 예시다. 옮기는 방식만 참고하고, "
            "값은 지금 질문에 맞게 정한다.\n\n" + "\n\n".join(parts) + "\n\n[지금 옮길 질문]\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "final"])
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--fewshot", type=int, default=0, help="예시 몇 개를 보여 줄지 (0이면 slots-v1)")
    ap.add_argument("--check", action="store_true", help="해석·기간 어긋남을 검사해 한 번 다시 받는다 (slots-v3)")
    ap.add_argument("--gold", help="질문 파일(정답 ID가 든 jsonl). 없으면 t2c_gold.jsonl")
    ap.add_argument("--out", help="결과 파일 이름(evaluation/results 아래). 없으면 t2c_{버전}_{세트}.jsonl")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    version = f"slots-v2-fs{args.fewshot}" if args.fewshot else PROMPT_VERSION
    if args.check:
        version = CHECK_VERSION + (f"-fs{args.fewshot}" if args.fewshot else "")
    gold = Path(args.gold) if args.gold else GOLD
    items = [json.loads(l) for l in gold.read_text(encoding="utf-8").splitlines() if l.strip()]
    items = [i for i in items if i["set"] == args.set and (not args.only or i["id"] in args.only.split(","))]
    drv = driver()
    try:
        system = SYSTEM + "\n\n" + GLOSSARY + "\n\n" + value_lists(drv)
        cat = catalog(drv)
        gen = generator()
        fs = FewShot(args.fewshot) if args.fewshot else None

        def job(item):
            t0 = time.time()
            shown = fs.pick(item) if fs else []
            user = (render_examples(shown) if shown else "") + build_user(item)
            if args.check:
                r = check_and_retry(gen, system, user, cat)
                rec, raw = {"raw": json.dumps(r["raw"], ensure_ascii=False) if r["cond"] else r["raw"],
                            "seconds": r["seconds"]}, r["cond"] and r["raw"]
            else:
                rec = _call(gen, system, user)
                raw = _parse(rec["raw"])
            if not raw:
                ex = {"status": "no_query", "rows": [], "error": "형식 깨짐"}
                out = {"id": item["id"], "conditions": None, "cypher": None, "raw": rec["raw"][:2000], **ex}
            else:
                cond, notes = (r["cond"], r["notes"]) if args.check else clean(raw, cat)
                cy, params = build_cypher(cond, item.get("as_of"))
                miss = unmatched(raw, cond)
                ex = ({"status": "unmatched", "rows": [], "error": unmatched_note(miss), "truncated": False} if miss
                      else execute(drv, cy, params, max_rows=SLOT_ROWS))
                out = {"id": item["id"], "conditions": cond, "notes": notes, "cypher": cy, "params": params,
                       "interpretation": cond.get("interpretation", ""), "reason": cond.get("not_in_graph", ""), **ex}
                if not miss and cond.get("subsets"):
                    out["subsets"] = run_subsets(drv, cond, item.get("as_of"), SLOT_ROWS)
            out.update(model_seconds=rec["seconds"], exec_seconds=round(time.time() - t0, 1),
                       examples=[e["id"] for e in shown])
            print(f"{item['id']:18} {out['status']:8} 행 {len(out['rows'])}", flush=True)
            return out

        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(job, items))
    finally:
        drv.close()
    path = ROOT / "evaluation/results" / (args.out or f"t2c_{version}_{args.set}.jsonl")
    path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in results), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
