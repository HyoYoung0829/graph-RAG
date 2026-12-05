"""합성 문서 연결을 생성 설정(정답)과 대조한다. 그래프 적재·검색 코드는 정답을 읽지 않고, 이 파일만 읽는다.

v0 (후속 조치 문서 105건)
- 머리 정보: 문서번호·날짜·종류·점검 판정이 정답과 같은가.
- 권고 연결: 문서가 직접 고른 보고서(권고의 보고서)가 정답 연쇄의 보고서와 같은가. 정비 일지·점검표는 권고를
  직접 고르지 않아도 된다. 앞 문서를 따라 올라가 닿는 보고서(전파)로도 잰다.
- 앞 문서: 고른 앞 문서가 같은 연쇄의 앞선 문서인가(바로 앞이 아니어도 같은 연쇄면 맞음).
v1 (조직 정보 71건)
- 단위의 관할 장소가 정답과 같은가.
- 날짜별(정기 인사일, 바뀐 날, 기준일 등) 단위·역할마다 담당자가 정답과 같은가.

실행: cd backend && uv run --env-file ../.env python -m app.followup.check
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from .docs import load_all
from .link import LINKS, effective
from .orgchart import build, unit_name

SYN = ROOT / "evaluation/synthetic"


def v0_gold() -> tuple[dict, dict]:
    c = json.loads((SYN / "v0/config.json").read_text(encoding="utf-8"))
    chains = {ch["chain_id"]: ch for ch in c["chains"]}
    reports, chain_of = {}, {}
    for ch in c["chains"]:
        for j, d in enumerate(ch["docs"]):
            f = d["doc_id"] + ".md"
            rs = {ch["board_id"]} | ({chains[d["with_chain"]]["board_id"]} if d.get("with_chain") else set())
            reports[f] = rs
            chain_of[f] = {"chain": ch["chain_id"], "earlier": {x["doc_no"] for x in ch["docs"][:j]}, "first": j == 0}
    return reports, chain_of


def check_v0(drv) -> list[str]:
    out = ["[v0 후속 조치 문서]"]
    docs = {d.file: d for d in load_all(("synthetic-v0",))}
    c = json.loads((SYN / "v0/config.json").read_text(encoding="utf-8"))
    g = {x["doc_id"] + ".md": x for ch in c["chains"] for x in ch["docs"]}
    head_bad = [f for f, d in docs.items() if (d.doc_no, d.date, d.kind, d.verdict) !=
                (g[f]["doc_no"], g[f]["date"], g[f]["kind"], g[f].get("verdict"))]
    out.append(f"머리 정보(번호·날짜·종류·판정) {len(docs) - len(head_bad)}/{len(docs)}" + (f" 틀림 {head_bad}" if head_bad else ""))
    if not LINKS.exists():
        return out + ["연결 결과 없음 (link.py를 먼저 돌린다)"]
    raw = {json.loads(l)["file"]: json.loads(l) for l in LINKS.read_text(encoding="utf-8").splitlines() if l}
    gold0, _ = v0_gold()
    raw_wrong = sum(bool({r["rec_id"].split(":")[0] for r in raw[f]["recs"]} - gold0[f]) for f in raw)
    out.append(f"Luna가 고른 그대로: 권고 연결이 정답 밖 보고서를 포함한 문서 {raw_wrong}/{len(raw)}")
    links = {f: effective(v, docs[f].kind) for f, v in raw.items()}
    out.append("아래는 업무 흐름 규칙(link.effective)을 적용한 적재 기준")
    gold_r, chain_of = v0_gold()
    by_no = {d.doc_no: f for f, d in docs.items()}
    direct = {f: {r["rec_id"].split(":")[0] for r in links[f]["recs"]} for f in links}
    status = Counter(l["status"] for l in links.values())

    def reach(f: str, seen=()) -> set[str]:
        if f in seen:
            return set()
        rs = set(direct.get(f, ()))
        for x in links[f]["follows"]:
            if x["doc_no"] in by_no:
                rs |= reach(by_no[x["doc_no"]], seen + (f,))
        return rs

    rows = Counter()
    wrong = []
    for f in sorted(links):
        k = docs[f].kind
        gr = gold_r[f]
        d, r = direct[f], reach(f)
        rows[(k, "직접 맞음")] += bool(d) and d <= gr
        rows[(k, "직접 틀림")] += bool(d - gr)
        rows[(k, "직접 없음")] += not d
        rows[(k, "전파 맞음")] += bool(r) and r <= gr and gr <= r
        rows[(k, "전파 일부")] += bool(r & gr) and not (r <= gr and gr <= r)
        rows[(k, "전파 못 닿음")] += not (r & gr)
        fl = {x["doc_no"] for x in links[f]["follows"]}
        ch = chain_of[f]
        rows[(k, "앞 문서 맞음")] += bool(fl) and fl <= ch["earlier"] | {
            x for x in fl if by_no.get(x) and gold_r.get(by_no[x], set()) & gr}
        rows[(k, "앞 문서 틀림")] += bool(fl - ch["earlier"] - {
            x for x in fl if by_no.get(x) and gold_r.get(by_no[x], set()) & gr})
        rows[(k, "앞 문서 빠짐")] += not fl and not ch["first"]
        if not (r & gr) or (r - gr):
            wrong.append(f"  {f}: 정답 {sorted(gr)} 직접 {sorted(d)} 전파 {sorted(r)} 앞 문서 {sorted(fl)}")
    out.append(f"Luna 응답 {dict(status)}")
    kinds = ["plan", "regulation", "maintenance", "inspection"]
    n = Counter(docs[f].kind for f in links)
    for k in kinds:
        out.append(f"- {k} {n[k]}건: " + ", ".join(f"{m} {rows[(k, m)]}" for m in
                   ("직접 맞음", "직접 틀림", "직접 없음", "전파 맞음", "전파 일부", "전파 못 닿음",
                    "앞 문서 맞음", "앞 문서 틀림", "앞 문서 빠짐")))
    tot = sum(rows[(k, "전파 맞음")] for k in kinds)
    out.append(f"보고서까지 정확히 닿음(전파) {tot}/{len(links)}")
    if wrong:
        out += ["보고서 연결이 틀리거나 못 닿은 문서"] + wrong
    return out


def check_v1(drv) -> list[str]:
    out = ["[v1 조직 정보]"]
    with drv.session() as s:
        places = {r["n"] for r in s.run("MATCH (p:Place) RETURN p.name AS n")}
    units, asg, issues = build(load_all(("synthetic-v1",)), places)
    c = json.loads((SYN / "v1/config.json").read_text(encoding="utf-8"))
    people = {p["person_id"]: p["name"] for p in c["people"]}
    hk = lambda org, hq, n: f"{org}|" + re.sub(r"\s|팀$", "", hq) + "|" + unit_name(n)
    mine = {hk(u.org, u.hq, u.name): u for u in units.values()}

    def holder(key, role, day):
        xs = [a for a in asg if a.unit_key == key and a.role == role and a.date <= day]
        return max(xs, key=lambda a: a.date).name if xs else None

    def truth(u, role, day):
        who = u.get(role)
        for ch in sorted(c["changes"], key=lambda x: x["date"]):
            if ch["unit_id"] == u["unit_id"] and ch["role"] == role and ch["date"] <= day:
                who = ch["to"]
        return people.get(who)

    days = sorted({"2025-01-02", "2025-06-01", "2025-11-06", "2026-12-04"} | {ch["date"] for ch in c["changes"]})
    ok = n = cov = 0
    missing, bad = [], []
    for u in c["units"]:
        m = mine.get(hk(u["org"], u["hq"], u["name"]))
        if not m:
            missing.append(u["name"])
            continue
        cov += set(m.covers) == set(u["covers"])
        for day in days:
            for role in ("head", "staff"):
                if not u.get(role):
                    continue
                n += 1
                t, got = truth(u, role, day), holder(m.key, role, day)
                ok += t == got
                if t != got:
                    bad.append(f"  {u['org']} {u['hq']} {u['name']} {role} {day}: 정답 {t}, 읽은 것 {got}")
    out.append(f"단위 {len(c['units'])}개 중 못 찾음 {len(missing)}, 관할 장소 일치 {cov}")
    out.append(f"날짜 {len(days)}개 × 단위·역할 담당자 일치 {ok}/{n}")
    out.append(f"규칙이 못 맞춘 것 {len(issues)}건")
    out += [f"  {i}" for i in issues] + (["담당자가 틀린 칸"] + bad if bad else [])
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    drv = driver()
    try:
        lines = check_v0(drv) + [""] + check_v1(drv)
    finally:
        drv.close()
    print("\n".join(lines))


if __name__ == "__main__":
    main()
