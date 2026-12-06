"""v1 조직 기본 정보 프롬프트를 채운다. 입력: v1/config.json, prompts/06_org.md. 출력: v1/filled/06_org/{문서 ID}.txt"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V1 = ROOT / "evaluation/synthetic/v1"
KIND = {"duty": "업무분장표", "contact": "비상연락망", "order": "인사발령 공문"}
FORM = {
    "duty": "공문 머리(수신·참조·제목) + 부서별 업무와 관할 장소, 책임자·담당자 표",
    "contact": "표 한 장(부서, 직위, 성명, 사무실 전화, 휴대 전화, 메일) + 비상시 보고 순서 몇 줄",
    "order": "인사 공문(발령 사항 표: 발령 부서, 직위, 성명, 비고; 발령일과 시행 문구). 새로 온 사람의 연락처는 비고에 적는다",
}


def blocks():
    text = (ROOT / "evaluation/synthetic/prompts/06_org.md").read_text(encoding="utf-8")
    return re.findall(r"```text\n(.*?)```", text, re.S)


def noise_text(noise, org, cfg):
    out = []
    for n in noise:
        if n == "abbrev":
            out.append(f"역 이름은 몇 곳에서 '역'을 빼고 쓰고(예: '용산역'→'용산'), 사업소·팀 이름은 줄여 쓴다(예: '시설사업소'→'시설사'). "
                       f"기관 이름은 약칭 '{cfg['short'][org]}'으로 쓴다")
        elif n == "old_name":
            out.append(f"기관 이름을 문서 머리나 본문 몇 곳에서 옛 이름 '{cfg['old_name'][org]}'으로 쓴다")
    return "; ".join(out) or "없음"


def data_text(doc, cfg):
    ppl = {p["person_id"]: p for p in cfg["people"]}
    lines = []
    if doc["kind"] in ("duty", "contact"):
        for u in doc["units"]:
            if u["unit_id"] in doc["omitted"]:
                continue
            h, s = ppl[u["head"]], ppl[u["staff"]]
            head_title = h["title"] if u["kind"] != "역" or not u["concurrent_with"] else f"역장(겸임: {u['concurrent_with']}장)"
            if doc["kind"] == "duty":
                lines.append(f"- {u['unit']} | 관할: {', '.join(u['covers'])} | 책임자: {head_title} {h['name']} | 담당자: {s['title']} {s['name']}")
            else:
                for title, p in ((head_title, h), (s["title"], s)):
                    lines.append(f"- {u['unit']} | {title} | {p['name']} | {p['office']} | {p['mobile']} | {p['email']}")
    else:
        units = {u["unit_id"]: u for u in cfg["units"]}
        for c in doc["changes"]:
            u, new, old = units[c["unit_id"]], ppl[c["to"]], ppl[c["from"]]
            role = "책임자" if c["role"] == "head" else "담당자"
            lines.append(f"- {u['name']} {role}({new['title']}) 보임: {new['name']} (사무실 {new['office']}, 휴대 {new['mobile']}, "
                         f"{new["email"]}) / 앞 사람: {old["name"]}(본부 밖으로 전보)")
    return "\n".join(lines)


def main():
    cfg = json.loads((V1 / "config.json").read_text(encoding="utf-8"))
    system, user = blocks()
    out = V1 / "filled/06_org"
    out.mkdir(parents=True, exist_ok=True)
    for doc in cfg["docs"]:
        v = {"기관명": doc["org"], "본부": doc["hq"], "자료": data_text(doc, cfg), "문서_종류": KIND[doc["kind"]],
             "작성일": doc["date"], "양식": FORM[doc["kind"]], "흠_지시": noise_text(doc["noise"], doc["org"], cfg),
             "문서번호": doc.get("number") or f"총무-{doc['date'][:4]}-000 형식의 가상 번호"}
        s, u = system, user
        for k, val in v.items():
            s, u = s.replace("{{" + k + "}}", val), u.replace("{{" + k + "}}", val)
        assert "{{" not in s + u, doc["doc_id"]
        (out / f"{doc['doc_id']}.txt").write_text(f"[시스템 프롬프트]\n{s}\n[사용자 메시지]\n{u}", encoding="utf-8")
    print(f"{len(cfg['docs'])}건 → {out}")


if __name__ == "__main__":
    main()
