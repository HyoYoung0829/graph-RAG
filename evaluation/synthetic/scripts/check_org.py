"""v1 조직 기본 정보 응답 검사. 통과한 문서를 v1/docs/에 옮기고 결과를 v1/checks/06_org.json에 쓴다.

검사
- 첫 줄이 합성 자료 표시인가
- 넘긴 사람 이름·전화·메일이 모두 문서에 있는가(빠짐)
- 넘기지 않은 전화·메일 형식이 문서에 있는가(지어냄). 전화는 국번이 0으로 시작하는 가상 형식만 허용
- 흠 지시(약칭·옛 이름)가 반영됐는가
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V1 = ROOT / "evaluation/synthetic/v1"
MARK = "※ 합성 자료: 실험용으로 생성한 가상 문서이며 실제 기관의 기록이 아님"
PHONE = re.compile(r"\b0\d{1,2}-\d{3,4}-\d{4}\b")
MAIL = re.compile(r"[\w.]+@[\w.-]+")


def expected(doc, cfg):
    ppl = {p["person_id"]: p for p in cfg["people"]}
    if doc["kind"] == "order":
        ids = [c["to"] for c in doc["changes"]]
        olds = [ppl[c["from"]]["name"] for c in doc["changes"]]
    else:
        ids = [x for u in doc["units"] if u["unit_id"] not in doc["omitted"] for x in (u["head"], u["staff"])]
        olds = []
    ps = [ppl[i] for i in dict.fromkeys(ids)]
    names = [p["name"] for p in ps] + olds
    contacts = [] if doc["kind"] == "duty" else [x for p in ps for x in (p["office"], p["mobile"], p["email"])]
    return names, contacts


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = json.loads((V1 / "config.json").read_text(encoding="utf-8"))
    res, ok = {}, 0
    (V1 / "docs").mkdir(exist_ok=True)
    for doc in cfg["docs"]:
        f = V1 / f"responses/06_org/{doc['doc_id']}.txt"
        if not f.exists() or not f.read_text(encoding="utf-8").strip():
            res[doc["doc_id"]] = {"status": "응답 없음"}
            continue
        t = f.read_text(encoding="utf-8").strip()
        errs = []
        if t.splitlines()[0].strip() != MARK:
            errs.append("첫 줄 합성 표시 없음")
        names, contacts = expected(doc, cfg)
        miss = [x for x in names + contacts if x not in t]
        if miss:
            errs.append(f"빠짐 {miss}")
        allowed = set(contacts)
        made = [x for x in PHONE.findall(t) + MAIL.findall(t) if x not in allowed]
        if made:
            errs.append(f"넘기지 않은 연락처 {made}")
        if any(not re.match(r"^0\d{1,2}-0", x) for x in PHONE.findall(t)):
            errs.append("가상 형식이 아닌 전화번호")
        if "old_name" in doc["noise"] and cfg["old_name"][doc["org"]] not in t:
            errs.append("옛 이름 흠 없음")
        if "abbrev" in doc["noise"] and cfg["short"][doc["org"]] not in t:
            errs.append("약칭 흠 없음")
        res[doc["doc_id"]] = {"status": "ok" if not errs else "오류", "errors": errs}
        if not errs:
            ok += 1
            (V1 / "docs" / f"{doc['doc_id']}.md").write_text(t + "\n", encoding="utf-8")
    (V1 / "checks").mkdir(exist_ok=True)
    (V1 / "checks/06_org.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"통과 {ok}/{len(cfg['docs'])}")
    for k, v in res.items():
        if v["status"] != "ok":
            print(k, v)


if __name__ == "__main__":
    main()
