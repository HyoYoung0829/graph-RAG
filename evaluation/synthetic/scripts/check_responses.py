"""생성된 응답을 검사하고, 다음 단계가 쓸 형태(문서 본문, 인계 목록)로 정리한다.

사용: python evaluation/synthetic/scripts/check_responses.py 01_plan
출력: evaluation/synthetic/v0/docs/{문서 ID}.md (본문, 첫 줄은 합성 자료 표시)
      evaluation/synthetic/v0/handoff/{문서 ID}.json (01 계획서의 인계 목록)
      evaluation/synthetic/v0/checks/{단계}.json (문서별 검사 결과)

검사는 기계적으로 확인할 수 있는 것만 한다. 흠 가운데 오기·옛 기관명은 문자열로 확인하고,
번호 누락·약칭은 사람이 본다(경고로만 남긴다).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fill_prompts import report_titles  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
MARK = "※ 합성 자료: 실험용으로 생성한 가상 문서이며 실제 기관의 기록이 아님"


def config_docs():
    cfg = json.load(open(V0 / "config.json", encoding="utf-8"))
    return {d["doc_id"]: (c, d) for c in cfg["chains"] for d in c["docs"]}


def split_plan(text):
    if "=== 인계 ===" not in text:
        raise ValueError("'=== 인계 ===' 구분선 없음")
    doc, hand = text.split("=== 인계 ===", 1)
    doc = doc.replace("=== 문서 ===", "")
    m = re.search(r"\[.*\]", hand, re.S)
    if not m:
        raise ValueError("인계 JSON 배열 없음")
    return doc, json.loads(m.group(0))


def normalize(doc):
    lines = [l for l in doc.strip().splitlines() if l.strip() != MARK]
    return MARK + "\n" + "\n".join(lines).strip() + "\n"


def fill_route(body, chain, titles):
    """약칭 흠에서 노선 이름을 몰라 예시 자리표시 '○○선'을 그대로 쓴 경우, 보고서 제목의 노선 이름으로 바꾼다.
    (뒤 단계에는 보고서 제목을 넘기지 않아 생긴 문제. 사용자 결정으로 기계 치환, 2026-12-04)"""
    if "○○선" not in body:
        return body, None
    routes = re.findall(r"(\S+선)\s", titles.get(chain["board_id"], ""))
    if not routes:
        return body, None
    return body.replace("○○선", routes[0]), f"'○○선' {body.count('○○선')}곳 → '{routes[0]}'"


def check(stage, doc_id, text, chain, doc):
    errors, warnings, handoff = [], [], None
    if MARK not in [l.strip() for l in text.splitlines()[0:3]]:
        errors.append("첫 줄 합성 자료 표시 없음")
    body = text
    if stage == "01_plan":
        try:
            body, handoff = split_plan(text)
        except (ValueError, json.JSONDecodeError) as e:
            errors.append(f"인계 목록: {e}")
        if handoff is not None:
            if doc.get("need_regulation") and not any(x.get("규정_개정") for x in handoff):
                errors.append("규정 개정 항목이 필요한데 없음")
            if doc.get("need_field_work") and not any(x.get("현장_작업") for x in handoff):
                errors.append("현장 작업 항목이 필요한데 없음")
    for n in doc["noise"]:
        t = n["type"]
        if t == "wrong":
            m = re.search(r"'([\d.]+)'로 잘못", n["instruction"])
            if m and m.group(1) not in body:
                errors.append(f"오기 흠 '{m.group(1)}' 없음")
        elif t == "old_name":
            m = re.search(r"옛 이름 '([^']+)'", n["instruction"])
            if m and m.group(1) not in body:
                errors.append(f"옛 기관명 '{m.group(1)}' 없음")
        elif t == "no_ref":
            # 오기 흠이 함께 있으면 잘못 적은 번호는 일부러 보이는 것이므로 그 번호는 뺀다
            wrong = {m.group(1) for x in doc["noise"] if x["type"] == "wrong"
                     for m in [re.search(r"'([\d.]+)'로 잘못", x["instruction"])] if m}
            seen = set(re.findall(r"\b4\.\d\.\d", body)) - wrong
            if "ARAIB" in body or seen:
                warnings.append("번호 누락 흠인데 보고서·권고 번호가 보임")
    if doc["date"] not in body:
        warnings.append(f"작성일 {doc['date']}이 본문에 없음")
    return errors, warnings, normalize(body), handoff


def main():
    stage = sys.argv[1]
    docs = config_docs()
    (V0 / "docs").mkdir(exist_ok=True)
    (V0 / "handoff").mkdir(exist_ok=True)
    (V0 / "checks").mkdir(exist_ok=True)
    results = {}
    titles = report_titles()
    for f in sorted((V0 / f"responses/{stage}").glob("*.txt")):
        if f.stat().st_size == 0:  # 생성 중
            continue
        chain, doc = docs[f.stem]
        errors, warnings, body, handoff = check(stage, f.stem, f.read_text(encoding="utf-8"), chain, doc)
        body, fix = fill_route(body, chain, titles)
        if "○○" in body:
            errors.append("자리표시 '○○'가 남아 있음")
        results[f.stem] = {"errors": errors, "warnings": warnings} | ({"fix": fix} if fix else {})
        if not errors:
            (V0 / f"docs/{f.stem}.md").write_text(body, encoding="utf-8")
            if handoff is not None:
                json.dump(handoff, open(V0 / f"handoff/{f.stem}.json", "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
    json.dump(results, open(V0 / f"checks/{stage}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.stdout.reconfigure(encoding="utf-8")
    bad = {k: v for k, v in results.items() if v["errors"]}
    warn = {k: v["warnings"] for k, v in results.items() if v["warnings"]}
    fixes = {k: v["fix"] for k, v in results.items() if "fix" in v}
    print(f"{stage}: {len(results)}건, 오류 {len(bad)}건, 경고 {len(warn)}건, 치환 {len(fixes)}건")
    for k, v in fixes.items():
        print("  치환", k, v)
    for k, v in bad.items():
        print("  오류", k, v["errors"])
    for k, v in warn.items():
        print("  경고", k, v)


if __name__ == "__main__":
    main()
