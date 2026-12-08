"""유형별 평가 질문 작성(2026-12-08). 작성자는 Codex CLI의 gpt-6.2-sol이고, 자료 묶음(materials.py)만 본다.

작성자는 그래프 스키마·코드·검색 경로를 모른다. 유형마다 한 번 불러 10개씩 받는다(③④는 한 번에 20개).
받은 질문은 기계 검사(필드, 개수, 질문에 사고번호·문서번호 없음)를 거쳐 raw로 저장한다. 정답 대조·나누기는 다음 단계다.

실행 (저장소 루트):
    cd backend && uv run python -m app.typeset.write            # 없는 유형만 부른다
    cd backend && uv run python -m app.typeset.write --only global
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from ..answer.generate import CodexGenerator
from ..ingest.cache import write_text_atomic
from ..ingest.config import ROOT
from .materials import OUT as MATERIALS

WRITER_MODEL = "gpt-6.2-sol"
WRITER_VERSION = "typeset-writer-v2"
# v1(2026-12-08, evaluation/typeset/raw_v1)은 시스템을 돌리기 전에 버렸다. 표 모양을 묻는 질문(몇 줄·칸·란·단어 세기)이 많았고,
# 집계 10개 중 6개가 사고 한 건 안의 조회였으며, 여러 단계 질문 몇 개가 퍼즐(날짜 월·일 맞추기, 문서번호 대조)이었다.
RAW = ROOT / "evaluation/typeset/raw"
AS_OF = "2026-12-08"

SITUATIONS = ("새 사고 대응", "신규 설비·대책 도입 검토", "안전회의 준비", "감사·보고 자료 준비")
FATAL = ("다른 사고와 섞기", "조건에 맞지 않는 사고·권고를 넣기", "건수를 틀리게 말하기", "근거 없는 단정",
         "이행되지 않은(이행 근거 없는) 권고를 이행됐다고 말하기", "담당자·기관을 틀리게 말하기")

SYSTEM = f"""너는 철도 운영기관 안전 부서의 선임 직원이다. 새로 들일 사내 질의응답 시스템을 시험할 질문지를 만든다.
시스템이 어떻게 만들어졌는지는 모른다. 너에게는 시스템이 가진 자료를 사람이 정리한 표와 문서만 주어진다.

공통 규칙
- 질문은 오늘({AS_OF}) 기준으로 묻는다. 실제 업무에서 동료가 메신저로 물을 법한 자연스러운 한국어로 쓴다.
  틀에 찍은 듯 비슷한 문장을 피하고, 길이와 말투를 섞는다. 질문 하나는 앞 질문 없이 혼자 읽혀야 한다.
- 질문에 사고번호(I로 시작), 보고서 번호, 사내 문서번호를 쓰지 않는다. 사고는 날짜·노선·역·사고 종류처럼 사람이 아는 말로 가리킨다.
- 정답은 주어진 자료만으로 정할 수 있어야 한다. 자료에 없는 것을 묻는 질문은 쓰지 않는다.
  일부만 답할 수 있으면 answerability를 "B"로 하고, 무엇이 확인되고 무엇이 안 되는지 정답에 적는다. 다 답할 수 있으면 "A".
- 정답(answer)은 채점자가 읽고 맞고 틀림을 가를 수 있게 핵심 사실을 빠짐없이, 짧게 쓴다.
- answer_items에는 정답에 든 사고·권고·문서·사람을 자료에 적힌 그대로 하나씩 적는다(사고는 "날짜 제목 [사고번호]" 모양).
- 업무 상황(situation)은 {", ".join(SITUATIONS)} 중 하나로 고르고, context에 그 상황을 한 문장으로 쓴다.
- 자료가 표로 정리돼 있는 것은 너의 편의를 위해서다. 질문은 표가 아니라 업무를 묻는다. 질문에 "칸·란·줄·행·필드·표시·목록에 적힌·기록이 몇 줄" 같은
  표에 대한 말, 원인 번호(C1 등), 특정 낱말이 몇 번 나오는지 세기를 쓰지 않는다. 원인 유형은 "차량 결함 원인", "운전 취급 실수" 처럼 업무 말로 쓴다.
- 날짜 맞추기·문서번호 대조 같은 퍼즐이나, 업무상 알 이유가 없는 잡학 질문을 쓰지 않는다. 질문마다 "왜 이걸 묻는지"가 상황에서 자연스러워야 한다.
- 같은 사고를 여러 질문에 거듭 쓰지 않는다(한 사고는 이 요청 안에서 최대 두 질문).
- fatal에는 이 질문에서 답이 저지르면 치명적인 오류를 다음 중 1~3개 고른다: {", ".join(FATAL)}.

출력: JSON 배열 하나만 쓴다. 각 원소는
{{"type": "...", "situation": "...", "context": "...", "question": "...", "answer": "...", "answer_items": [...],
  "count": 숫자 또는 null, "basis": "세는 기준·해석·범위", "answerability": "A|B", "fatal": [...]}}"""

TYPES = {
    "multihop": ("① 여러 단계 연결", 10, ["incidents.md", "internal_docs.md", "org.md", "doc_samples.md"], """
유형: 여러 단계 연결(type "multihop") 질문 10개.
답하려면 자료의 연결을 두 단계 이상 따라가야 하는 질문이다. 비슷한 글 한 조각만 찾아서는 답이 안 나와야 한다.
예를 들면(그대로 쓰지 말 것) 사고 → 권고 → 받은 기관 → 그 기관의 후속 문서, 사고 장소 → 관할 부서 → 오늘 기준 담당자,
권고 → 겨냥한 원인 → 원인 유형, 같은 차량 계열 → 다른 사고 → 그 사고의 권고, 사내 문서 → 앞 문서 → 다루는 권고 → 사고.
- 연결 모양을 질문마다 다르게 한다. 사내 문서 원문(doc_samples.md)의 내용(점검 결과, 미흡 항목, 기한)을 쓰는 질문은 3~4개로 하고,
  나머지는 사고 목록·사내 문서 목록·조직 정보의 연결을 쓴다.
- 담당자를 묻는 질문은 오늘 기준 가장 최근 발령을 정답으로 한다.
- basis에 따라간 연결을 "사고 → 권고 → …"처럼 적는다."""),
    "global": ("② 전체 요약", 10, ["incidents.md"], """
유형: 전체 요약(type "global") 질문 10개.
여러 사고를 두루 보고 경향·반복되는 문제·주된 주제를 묻는 질문이다. 사고 몇 건만 읽어서는 답할 수 없어야 한다.
- 7~8개는 범위가 있는 질문이다(기간, 노선·운영기관, 사고 종류, 화물열차 여부 등). 범위를 질문에 분명히 쓴다.
- 2~3개는 범위가 없는 질문이다(예: 전체 자료에서 가장 자주 나오는 문제).
- 정답에는 반복되는 원인·권고 주제를 많이 나온 순으로 2~4개, 각각 대략의 건수와 대표 사례 1~2건을 적는다.
  건수는 표에서 센 값을 쓰고 basis에 세는 기준(원인 유형으로 셌는지, 사고 수인지 원인 수인지)을 적는다."""),
    "aggregate": ("③ 집계", 10, ["incidents.md"], """
유형: 집계(type "aggregate") 질문 10개. 몇 건인지, 어느 쪽이 더 많은지, 가장 많은 것은 무엇인지 묻는다.
- 여러 사고에 걸쳐 센다. 사고 한 건 안에서만 세는 질문(이 사고의 권고는 몇 건)은 10개 중 1개까지만 쓴다.
- 세는 대상을 다양하게: 사고 수, 권고 수, 긴급권고 수, 기관별 권고 수, 연도·노선·운영기관별 사고 수, 가장 많은 것 등.
- 세는 기준을 질문에 적는다: 발생일인지 최종보고서 공개일인지, 기간 경계('N년 이후'는 N년 1월 1일부터 포함).
  사고 종류가 '탈선·충돌'처럼 둘이면 두 종류에 모두 센다.
- count에 정답 수를, answer_items에 센 항목을 모두 적는다(사고를 셌으면 사고, 권고를 셌으면 "사고 제목 / 권고 요약")."""),
    "constraint": ("④ 관계 조건", 10, ["incidents.md"], """
유형: 관계 조건(type "constraint") 질문 10개. 조건 두 개 이상을 함께 걸어 대상을 고르는 질문이다.
- 10개 중 5개 이상은 부정 조건을 넣는다(예: ~이지만 ~는 아닌, ~가 없는, ~를 받지 않은).
- 여러 사고 가운데에서 고르는 질문이 8개 이상이다(사고 한 건 안의 권고 고르기는 2개까지).
- 조건은 관계에서 고른다: 권고를 받은 기관, 긴급권고 여부, 원인 유형, 권고가 겨냥한 원인, 차량 계열, 화물열차, 노선·운영기관, 사고 종류, 기간.
- 정답 대상이 1~12개가 되게 조건을 고른다. count에 수를, answer_items에 대상을 모두 적는다.
- 기간 기준(발생일/공개일)과 경계를 질문에 적는다."""),
}


def prompt(kind: str) -> str:
    _, n, files, rule = TYPES[kind]
    if kind == "aggregate":
        rule += "\n\n" + TYPES["constraint"][3] + "\n\n두 유형을 합쳐 20개를 한 배열로 쓴다."
    body = "\n\n".join(f"===== 자료: {f} =====\n{(MATERIALS / f).read_text(encoding='utf-8')}" for f in files)
    return f"{body}\n\n===== 작성 요청 =====\n{rule.strip()}"


def check(items: list[dict], kinds: tuple[str, ...]) -> list[str]:
    errs = []
    need = ("type", "situation", "context", "question", "answer", "answer_items", "basis", "answerability", "fatal")
    for k in kinds:
        n = sum(1 for x in items if x.get("type") == k)
        if n != 10:
            errs.append(f"{k} {n}개(10개여야 함)")
    for i, x in enumerate(items):
        miss = [f for f in need if f not in x]
        if miss:
            errs.append(f"{i}: 빠진 필드 {miss}")
        q = x.get("question", "")
        if re.search(r"\bI\d{5,}|\b2\d{5}\b|ARAIB|-20\d\d-\d{3,}", q):
            errs.append(f"{i}: 질문에 번호가 있음: {q}")
        if x.get("situation") not in SITUATIONS:
            errs.append(f"{i}: 상황 이름이 목록 밖: {x.get('situation')}")
        if [f for f in x.get("fatal", []) if f not in FATAL]:
            errs.append(f"{i}: fatal이 목록 밖: {x.get('fatal')}")
        if x.get("answerability") not in ("A", "B"):
            errs.append(f"{i}: answerability {x.get('answerability')}")
    return errs


def parse(text: str) -> list[dict]:
    s = text[text.find("["):]
    obj, _ = json.JSONDecoder().raw_decode(s)
    return obj


def run(kind: str, gen: CodexGenerator) -> None:
    out = RAW / f"{kind}.json"
    r = gen(SYSTEM, prompt(kind))
    kinds = ("aggregate", "constraint") if kind == "aggregate" else (kind,)
    try:
        items = parse(r.text)
        errs = check(items, kinds)
    except (ValueError, json.JSONDecodeError) as e:
        items, errs = [], [f"JSON 읽기 실패: {e}"]
    write_text_atomic(out, json.dumps({"writer": f"{WRITER_MODEL} (Codex CLI, effort {gen.effort})", "version": WRITER_VERSION,
                                       "seconds": round(r.seconds), "errors": errs, "items": items, "raw": r.text},
                                      ensure_ascii=False, indent=1))
    print(f"{kind}: {len(items)}개, 검사 {'통과' if not errs else errs}, {r.seconds:.0f}초", flush=True)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=("multihop", "global", "aggregate"))
    ap.add_argument("--effort", default="high")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    kinds = [args.only] if args.only else [k for k in ("multihop", "global", "aggregate") if not (RAW / f"{k}.json").exists()]
    gen = CodexGenerator(WRITER_MODEL, args.effort, timeout=3600)
    with ThreadPoolExecutor(len(kinds) or 1) as pool:
        list(pool.map(lambda k: run(k, gen), kinds))


if __name__ == "__main__":
    main()
