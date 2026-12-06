"""설정 파일과 권고 원문으로 프롬프트 빈칸을 채워, GPT Astra에 그대로 붙여 넣을 파일을 만든다.

사용: python evaluation/synthetic/scripts/fill_prompts.py 01    (계획서)
      python evaluation/synthetic/scripts/fill_prompts.py next  (02 규정·03 정비·04 점검)
출력: evaluation/synthetic/v0/filled/{단계}/{doc_id}.txt

next는 앞 문서가 검사(check_responses.py)를 통과한 문서만 채우고 나머지는 기다린다.
그래서 "채우기 → run_codex.py → check_responses.py"를 단계마다 되풀이한다.
  02·03(첫 정비) → 04(첫 점검) → 03(재정비, 미흡 점검표를 받음) → 04(재점검)
각 문서에는 앞 문서 본문이나 인계 목록만 넘기고 보고서 제목·권고 원문은 넘기지 않는다.
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
PROMPTS = ROOT / "evaluation/synthetic/prompts"


def blocks(name):
    return re.findall(r"```text\n(.*?)```", (PROMPTS / name).read_text(encoding="utf-8"), re.S)


def fill(template, values):
    out = template
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    missing = re.findall(r"\{\{[^}]+\}\}", out)
    if missing:
        raise ValueError(f"채우지 못한 빈칸: {missing}")
    return out


def report_titles():
    m = json.load(open(ROOT / "data/processed/ingest/manifest.json", encoding="utf-8"))["files"]
    out = {}
    for v in m.values():
        f = glob.glob(str(ROOT / f"data/processed/ingest/structure/{v['sha256']}.structure-v2.json"))
        if f:
            title = json.load(open(f[0], encoding="utf-8"))["title"] or ""
            out[v["board_id"]] = re.sub(r"^(사실정보|개요)\s+", "", title)  # 표지 제목 앞에 절 이름이 붙은 경우
    return out


def stage01():
    common = blocks("00_common.md")[0]
    system_t, user_t = blocks("01_plan.md")
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))
    recs = {r["board_id"]: r for r in json.load(open(V0 / "recommendations.json", encoding="utf-8"))}
    titles = report_titles()
    out_dir = V0 / "filled/01_plan"
    out_dir.mkdir(parents=True, exist_ok=True)
    (V0 / "responses/01_plan").mkdir(parents=True, exist_ok=True)
    n = 0
    for c in cfg["chains"]:
        doc = c["docs"][0]
        r = recs[c["board_id"]]
        agency_text = next(a["text"] for a in r["agencies"] if a["agency"] == c["agency"])
        extra = []
        if doc.get("need_regulation"):
            extra.append("조치 항목 중 최소 1개는 사규·지침 개정으로 처리한다")
        if doc.get("need_field_work"):
            extra.append("조치 항목 중 최소 1개는 설비·차량·선로의 현장 작업으로 처리한다")
        values = {
            "공통규칙": common.strip(),
            "기관명": c["agency"],
            "보고서_제목": titles.get(c["board_id"], r["title"]),
            "보고서_번호": f"ARAIB/R {r['report_no']}" if r["report_no"] else "미기재",
            "공표일": r["published_date"],
            "권고_원문": f"(보고서 {r['pages'][0]}쪽)\n{agency_text}",
            "작성일": doc["date"],
            "다룰_권고": "전부",
            "흠_지시": " / ".join(x["instruction"] for x in doc["noise"]),
            "문서번호_형식": doc["doc_no"],
            "추가_지시": " / ".join(extra) or "없음",
        }
        text = ("[시스템 프롬프트]\n" + fill(system_t, values).strip() + "\n\n[사용자 메시지]\n"
                + fill(user_t, values).strip() + "\n")
        (out_dir / f"{doc['doc_id']}.txt").write_text(text, encoding="utf-8")
        n += 1
    print(f"01 계획서 프롬프트 {n}개 → {out_dir.relative_to(ROOT)}")


STAGE_DIR = {"regulation": "02_regulation", "maintenance": "03_maintenance", "inspection": "04_inspection"}
MARK = "※ 합성 자료: 실험용으로 생성한 가상 문서이며 실제 기관의 기록이 아님"


def done_doc(doc_id):
    """검사를 통과한 앞 단계 문서 본문(첫 줄 합성 자료 표시는 뺀다). 없으면 None."""
    f = V0 / f"docs/{doc_id}.md"
    if not f.exists():
        return None
    return "\n".join(l for l in f.read_text(encoding="utf-8").splitlines() if l.strip() != MARK).strip()


def handoff_items(chain_id, key):
    """그 연쇄 계획서의 인계 목록에서 key가 true인 항목. 계획서가 아직 없으면 None."""
    f = V0 / f"handoff/{chain_id}-01-plan.json"
    if not f.exists():
        return None
    return [x for x in json.load(open(f, encoding="utf-8")) if x.get(key)]


def as_list(items):
    return "\n".join(f"- {x['요약']}" for x in items)


def next_stage():
    """앞 단계 문서가 준비된 02·03·04 문서의 프롬프트를 채운다. 응답이 이미 있는 문서는 건너뛴다."""
    common = blocks("00_common.md")[0].strip()
    tpl = {k: blocks(f"{v}.md") for k, v in STAGE_DIR.items()}
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))
    titles = report_titles()
    made, waiting = [], []
    for c in cfg["chains"]:
        for i, doc in enumerate(c["docs"]):
            kind = doc["kind"]
            if kind == "plan" or doc.get("skipped"):
                continue
            stage = STAGE_DIR[kind]
            if (V0 / f"responses/{stage}/{doc['doc_id']}.txt").exists():
                continue
            noise = [x["instruction"] for x in doc["noise"]]
            if any(x["type"] == "abbrev" for x in doc["noise"]):
                # 뒤 단계에는 보고서 제목을 넘기지 않으므로, 약칭에 쓸 노선 이름만 준다 (v0에서 '○○선'이 그대로 나온 문제)
                route = re.findall(r"(\S+선)\s", titles.get(c["board_id"], ""))
                if route:
                    noise.append(f"약칭에 쓸 노선 이름은 '{route[0]}'이다")
            values = {"공통규칙": common, "기관명": c["agency"],
                      "흠_지시": " / ".join(noise),
                      "문서번호_형식": doc["doc_no"]}
            if kind == "regulation":
                items = handoff_items(c["chain_id"], "규정_개정")
                if items is None:
                    waiting.append(doc["doc_id"]); continue
                values |= {"규정_인계_항목": as_list(items), "작성일": doc["date"],
                           "개정_대상_규정": "넘겨받은 요청에 적힌 사규·지침 (이름이 없으면 현실적인 이름을 정한다)",
                           "시행일": doc["effective_date"]}
            elif kind == "maintenance":
                chains = [c["chain_id"]] + ([doc["with_chain"]] if doc.get("with_chain") else [])
                lists = [handoff_items(x, "현장_작업") for x in chains]
                prev = "해당 없음"
                if doc.get("retry"):  # 바로 앞 문서가 미흡 판정 점검표
                    prev = done_doc(c["docs"][i - 1]["doc_id"])
                if any(x is None for x in lists) or prev is None:
                    waiting.append(doc["doc_id"]); continue
                values |= {"작업_지시_요약": as_list([x for l in lists for x in l]),
                           "이전_점검_미흡_내용": prev, "작업_시작일": doc["work_start"],
                           "작업_종료일": doc["work_end"], "작업_대상": "작업 지시에 적힌 설비·차량·선로",
                           "현장_부서": "현장 정비 부서"}
            else:  # inspection: 바로 앞 문서가 그 점검 대상 정비 기록
                prev_doc = c["docs"][i - 1]
                assert prev_doc["kind"] == "maintenance", doc["doc_id"]
                record = done_doc(prev_doc["doc_id"])
                if record is None:
                    waiting.append(doc["doc_id"]); continue
                values |= {"정비_작업_기록": record, "점검일": doc["date"], "판정": doc["verdict"],
                           "미흡_항목_수": str(doc["failed_items"])}
            system_t, user_t = tpl[kind]
            text = ("[시스템 프롬프트]\n" + fill(system_t, values).strip() + "\n\n[사용자 메시지]\n"
                    + fill(user_t, values).strip() + "\n")
            out = V0 / f"filled/{stage}/{doc['doc_id']}.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            made.append((stage, doc["doc_id"]))
    sys.stdout.reconfigure(encoding="utf-8")
    for s in STAGE_DIR.values():
        print(f"{s}: 채움 {sum(1 for x, _ in made if x == s)}건")
    print(f"앞 단계 문서를 기다리는 문서 {len(waiting)}건")


KIND_KO = {"plan": "개선조치 계획서", "regulation": "규정 개정 공문", "maintenance": "정비 작업 일지",
           "inspection": "점검표"}
# scenario는 질문의 맥락이다(s3: 12-04에 여는 3분기 안전회의). 빼면 "이번 분기"를 기준일의 4분기로 읽는다
QUESTION_KEYS = ["id", "as_of", "scenario", "question", "answerability", "expected_behavior", "answer", "evidence"]


def stage05():
    """정답 작성 프롬프트. 합성 문서 전체를 날짜순으로 넣는다. 인계 목록과 설정 파일(의도한 연결)은 넣지 않는다."""
    system_t, user_t = blocks("05_answer.md")
    user_t = user_t.replace("   (문서마다 \"### 문서 ID / 종류 / 작성일\" 머리줄 뒤 본문)", "")
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))
    docs = sorted((d for c in cfg["chains"] for d in c["docs"] if not d.get("skipped")),
                  key=lambda d: (d["date"], d["doc_id"]))
    parts = []
    for d in docs:
        body = done_doc(d["doc_id"])
        if body is None:
            raise SystemExit(f"검사를 통과한 문서가 없다: {d['doc_id']}")
        parts.append(f"### {d['doc_id']} / {KIND_KO[d['kind']]} / {d['date']}\n{body}")
    qs = [json.loads(l) for l in open(ROOT / "evaluation/datasets/rail_scenario_final.jsonl", encoding="utf-8")]
    qtext = "\n".join(json.dumps({k: q.get(k) for k in QUESTION_KEYS}, ensure_ascii=False) for q in qs)
    values = {"질문_JSONL": qtext, "합성_문서_전체": "\n\n".join(parts)}
    text = ("[시스템 프롬프트]\n" + system_t.strip() + "\n\n[사용자 메시지]\n" + fill(user_t, values).strip() + "\n")
    out = V0 / "filled/05_answer/answers.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"05 정답 프롬프트: 문서 {len(parts)}건, 질문 {len(qs)}개, {len(text):,}자 → {out.relative_to(ROOT)}")


if __name__ == "__main__":
    {"01": stage01, "next": next_stage, "05": stage05}[sys.argv[1]]()
