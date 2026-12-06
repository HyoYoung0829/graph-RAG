"""합성 후속 문서의 생성 설정을 고정한다. 생성 전에 한 번 만들고, 결과를 본 뒤 바꾸지 않는다.

입력: evaluation/synthetic/v0/recommendations.json (extract_recommendations.py)
출력: evaluation/synthetic/v0/config.json

- 연쇄 단위: 보고서 × 권고 수신 기관
- 진행 모양: 미리 정한 비율로 시드 무작위 배정
- 문서별 날짜·흠·판정·문서번호를 모두 여기서 정한다. 오늘(TODAY) 이후 날짜의 문서는 만들지 않는다.
"""
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V0 = ROOT / "evaluation/synthetic/v0"
SEED = 20261204
TODAY = date(2026, 12, 4)

# 현장 정비를 하지 않는 정부·지자체. 계획서만, 또는 계획서 → 규정(법령·지침) 개정까지만 이어진다.
GOVERNMENT = {"국토교통부", "서울특별시", "청주시"}
# 운영·시설 기관의 진행 모양 비율 (합 1). 묶음은 같은 기관의 두 연쇄를 짝지어 정비·점검 문서를 함께 쓴다.
OPERATOR_SHARE = {"complete": 1 / 3, "cut": 1 / 4, "fail_retry": 1 / 6, "regulation": 1 / 6, "merged": 1 / 12}
GOVERNMENT_SHARE = {"cut": 1 / 2, "regulation": 1 / 2}
OLD_NAME = {"국가철도공단": "한국철도시설공단", "서울교통공사": "서울메트로"}
SHORT = {"한국철도공사": "코레일", "국가철도공단": "철도공단", "서울교통공사": "서울교통", "부산교통공사": "부산교통",
         "국토교통부": "국토부", "서울특별시": "서울시", "청주시": "청주시", "(주)성신양회": "성신양회"}
NOISE = ["no_ref", "abbrev", "wrong", "old_name"]


def allocate(n, share, rng):
    counts = {k: int(n * v) for k, v in share.items()}
    for k in sorted(share, key=lambda k: -(n * share[k] - counts[k]))[: n - sum(counts.values())]:
        counts[k] += 1
    if "merged" in counts and counts["merged"] % 2:  # 묶음은 짝수
        counts["merged"] -= 1
        counts["complete"] += 1
    labels = [k for k, c in counts.items() for _ in range(c)]
    rng.shuffle(labels)
    return labels


def rec_numbers(text):
    return sorted(set(re.findall(r"4\.\d\.\d+", text)))


def noise_for(doc_kind, agency, recs, rng):
    pool = [x for x in NOISE if x != "old_name" or agency in OLD_NAME]
    picks = rng.sample(pool, 2 if rng.random() < 0.3 else 1)
    out = []
    for p in picks:
        if p == "no_ref":
            out.append("사고나 권고를 가리킬 때 보고서 번호와 권고 번호를 쓰지 않고 '지난번 사고 관련'처럼만 적는다")
        elif p == "abbrev":
            out.append("사고를 노선·역 이름을 줄인 약칭(예: '○○선 건')으로 부르고, 권고는 '2번 권고'처럼 줄여 적는다")
        elif p == "wrong":
            if doc_kind == "plan" and recs:
                r = rng.choice(recs)
                a, b, c = r.split(".")
                out.append(f"권고 번호 '{r}'를 문서의 한 곳에서 '{a}.{b}.{int(c) + 1}'로 잘못 적는다")
            else:
                out.append("앞 문서에서 받은 날짜나 번호 하나를 문서의 한 곳에서 다르게 적는다")
        elif p == "old_name":
            out.append(f"기관 이름을 한 곳 이상 옛 이름 '{OLD_NAME[agency]}'로 적는다")
    return [{"type": p, "instruction": t} for p, t in zip(picks, out)]


def main():
    rng = random.Random(SEED)
    recs = json.load(open(V0 / "recommendations.json", encoding="utf-8"))
    chains = []
    for r in recs:
        for a in r["agencies"]:
            chains.append({"chain_id": f"{r['board_id']}-{a['number']}", "board_id": r["board_id"],
                           "agency": a["agency"], "published_date": r["published_date"],
                           "recommendations": rec_numbers(a["text"])})
    gov = [c for c in chains if c["agency"] in GOVERNMENT]
    ops = [c for c in chains if c["agency"] not in GOVERNMENT]
    for group, share in ((ops, OPERATOR_SHARE), (gov, GOVERNMENT_SHARE)):
        for c, p in zip(group, allocate(len(group), share, rng)):
            c["pattern"] = p

    # 묶음 짝: 같은 기관끼리 우선, 남으면 아무 운영 기관끼리
    merged = [c for c in ops if c["pattern"] == "merged"]
    rng.shuffle(merged)
    merged.sort(key=lambda c: c["agency"])
    for x, y in zip(merged[::2], merged[1::2]):
        x["merged_with"], y["merged_with"] = y["chain_id"], x["chain_id"]

    seq = {}

    def docno(agency, dept, d):
        k = (agency, d.year)
        seq[k] = seq.get(k, rng.randint(100, 900)) + rng.randint(1, 40)
        return f"{SHORT.get(agency, agency)}-{dept}-{d.year}-{seq[k]:04d}"

    def add(c, kind, d, dept, **kw):
        doc = {"doc_id": f"{c['chain_id']}-{len(c['docs']) + 1:02d}-{kind}", "kind": kind, "date": d.isoformat(),
               "doc_no": docno(c["agency"], dept, d),
               "noise": noise_for(kind, c["agency"], c["recommendations"], rng), **kw}
        if d > TODAY:
            doc["skipped"] = "오늘 이후 날짜"
        c["docs"].append(doc)
        return d

    by_id = {c["chain_id"]: c for c in chains}
    for c in chains:
        c["docs"] = []
        pub = date.fromisoformat(c["published_date"])
        plan = add(c, "plan", pub + timedelta(days=rng.randint(14, 45)), "안전",
                   need_regulation=c["pattern"] == "regulation",
                   need_field_work=c["pattern"] in ("complete", "fail_retry", "regulation", "merged")
                   and c["agency"] not in GOVERNMENT)
        if c["pattern"] == "cut":
            continue
        if c["pattern"] == "regulation":
            reg = add(c, "regulation", plan + timedelta(days=rng.randint(20, 60)), "규정")
            c["docs"][-1]["effective_date"] = (reg + timedelta(days=rng.randint(14, 30))).isoformat()
            if c["agency"] in GOVERNMENT:
                continue
        if c["pattern"] == "merged":
            continue  # 공동 정비·점검 문서는 짝의 계획서가 모두 나온 뒤 아래에서 만든다
        start = plan + timedelta(days=rng.randint(14, 60))
        end = start + timedelta(days=rng.randint(3, 20))
        add(c, "maintenance", end, "정비", work_start=start.isoformat(), work_end=end.isoformat(),
            with_chain=c.get("merged_with"))
        insp = add(c, "inspection", end + timedelta(days=rng.randint(7, 30)), "점검",
                   verdict="미흡" if c["pattern"] == "fail_retry" else "적합",
                   failed_items=rng.randint(1, 2) if c["pattern"] == "fail_retry" else 0)
        if c["pattern"] == "fail_retry":
            start2 = insp + timedelta(days=rng.randint(14, 40))
            end2 = start2 + timedelta(days=rng.randint(3, 15))
            add(c, "maintenance", end2, "정비", work_start=start2.isoformat(), work_end=end2.isoformat(), retry=True)
            add(c, "inspection", end2 + timedelta(days=rng.randint(7, 30)), "점검", verdict="적합", failed_items=0,
                retry=True)

    # 묶음: 두 계획서 중 늦은 쪽 날짜 이후에, 늦은 쪽 연쇄에 공동 정비·점검 문서를 둔다
    for c in chains:
        if c["pattern"] != "merged":
            continue
        other = by_id[c["merged_with"]]
        mine, theirs = date.fromisoformat(c["docs"][0]["date"]), date.fromisoformat(other["docs"][0]["date"])
        if (mine, c["chain_id"]) < (theirs, other["chain_id"]):
            continue
        start = mine + timedelta(days=rng.randint(14, 60))
        end = start + timedelta(days=rng.randint(3, 20))
        add(c, "maintenance", end, "정비", work_start=start.isoformat(), work_end=end.isoformat(),
            with_chain=other["chain_id"])
        add(c, "inspection", end + timedelta(days=rng.randint(7, 30)), "점검", verdict="적합", failed_items=0)

    cfg = {"version": "synthetic-v0", "seed": SEED, "today": TODAY.isoformat(),
           "operator_share": OPERATOR_SHARE, "government_share": GOVERNMENT_SHARE,
           "government": sorted(GOVERNMENT), "chains": chains}
    json.dump(cfg, open(V0 / "config.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from collections import Counter
    print("연쇄", len(chains), Counter(c["pattern"] for c in chains))
    docs = [d for c in chains for d in c["docs"]]
    print("문서", len(docs), Counter(d["kind"] for d in docs if "skipped" not in d), "생략", sum("skipped" in d for d in docs))


if __name__ == "__main__":
    main()
