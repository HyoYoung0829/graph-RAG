"""5단계 검사: 엔티티 해소와 관계 추출 결과를 손으로 만든 표본·기존 조사표와 대조하고, 고정 Cypher로 건수를 센다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python -m app.graph.check
"""
from __future__ import annotations

import csv
import json
import sys

from ..ingest.config import ROOT
from ..ingest.stages.load import driver
from . import orgs
from .extract import EXTRACTED
from .facts import CAUSE_TYPES, FACTS

GOLD = ROOT / "evaluation/datasets/graph_extract_gold.json"
FACTS_GOLD = ROOT / "evaluation/datasets/graph_facts_gold.json"
CURATED = ROOT / "data/reference/incident_metadata.csv"     # 표본 조사 때 사람이 확인한 26건
PAIRS = ROOT / "data/reference/temporal_pairs.csv"          # 중간·최종 보고서 4쌍
FINAL = ROOT / "evaluation/datasets/rail_scenario_final.jsonl"

# 건수 질문의 고정 Cypher. 조건은 평가 세트 정답의 해석을 그대로 옮겼다.
COUNTS = {
    "s1-5": ("""MATCH (rep:Report)-[:ABOUT]->(i:Incident)
                WHERE i.freight AND i.accident_type CONTAINS '탈선'
                  AND i.accident_date >= '2020-11-06' AND i.accident_date <= '2025-11-06'
                  AND rep.published_date <= '2025-11-06'
                RETURN i.incident_id AS incident, collect(rep.report_id) AS reports""",
             "화물열차 탈선, 2020-11-06~2025-11-06 발생, 기준일까지 보고서 공개"),
    "s2-4": ("""MATCH (rep:Report)-[:ABOUT]->(i:Incident)
                WHERE i.freight AND i.accident_type CONTAINS '탈선'
                  AND i.accident_date >= '2021-12-04' AND rep.published_date <= '2026-12-04'
                RETURN i.incident_id AS incident, collect(rep.report_id) AS reports""",
             "화물열차 탈선, 2021-12-04 이후 발생, 기준일까지 보고서 공개"),
    "s3-1": ("""MATCH (rep:Report)-[:ABOUT]->(i:Incident)
                WHERE rep.published_date >= '2026-07-01' AND rep.published_date <= '2026-09-30'
                RETURN i.incident_id AS incident, collect(rep.report_id) AS reports""",
             "2026-07-01~09-30 공개 보고서(공개 기준)"),
}


def _load_extract() -> dict:
    return {json.loads(l)["board_id"]: json.loads(l) for l in
            EXTRACTED.read_text(encoding="utf-8").splitlines() if l}


def gold_check(ext: dict) -> list[str]:
    out = []
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["reports"]
    tot = {"rec": [0, 0, 0], "cause": [0, 0, 0], "link": [0, 0, 0]}  # 맞음, 정답 수, 추출 수
    for b, g in gold.items():
        x = ext[b]

        def rec_key(r):
            return [f"{r['number']}|{orgs.normalize(t)[0]}" for t in r["recipients"]]
        rk = {}
        for r in x["recommendations"]:
            for k in rec_key(r):
                rk[k] = r
        hit = sum(1 for gr in g["recommendations"]
                  if (r := rk.get(f"{gr['number']}|{gr['recipient']}")) and gr["key"].replace(" ", "") in r["text"].replace(" ", ""))
        tot["rec"][0] += hit; tot["rec"][1] += len(g["recommendations"]); tot["rec"][2] += len(x["recommendations"])
        ch = sum(1 for gc in g["causes"] if any(c["kind"] == gc["kind"] and gc["key"] in c["text"] for c in x["causes"]))
        tot["cause"][0] += ch; tot["cause"][1] += len(g["causes"]); tot["cause"][2] += len(x["causes"])
        by_rec = {r["id"]: r for r in x["recommendations"]}
        by_cause = {c["id"]: c for c in x["causes"]}
        got = set()
        for l in x["links"]:
            r, c = by_rec[l["rec"]], by_cause[l["cause"]]
            for gr, gc in g["links"] + g["ambiguous_links"]:
                num, _, org = gr.partition("|")
                if r["number"] == num and (not org or f"{num}|{org}" in rec_key(r)) and gc in c["text"]:
                    got.add((gr, gc))
        correct = sum(1 for gl in g["links"] if tuple(gl) in got)
        amb = {tuple(a) for a in g["ambiguous_links"]}
        wrong = len(x["links"]) - len(got)  # 정답에도 애매 목록에도 없는 연결
        tot["link"][0] += correct; tot["link"][1] += len(g["links"]); tot["link"][2] += len(x["links"]) - len(got & amb)
        out.append(f"  {b}: 권고 {hit}/{len(g['recommendations'])} (추출 {len(x['recommendations'])}), "
                   f"원인 {ch}/{len(g['causes'])} (추출 {len(x['causes'])}), 연결 {correct}/{len(g['links'])} "
                   f"(애매 연결 {len(got & amb)}, 표본 밖 연결 {wrong})")
    out.insert(0, f"정답 표본 {len(gold)}건: 권고 {tot['rec'][0]}/{tot['rec'][1]}, 원인 {tot['cause'][0]}/{tot['cause'][1]}, "
                  f"연결 {tot['link'][0]}/{tot['link'][1]}")
    return out


def _nospace(t: str) -> str:
    return "".join((t or "").split())


def graph_gold_check(drv) -> list[str]:
    """정답 표본을 적재된 그래프(권고 보정 rec_fixes 적용 뒤)와 대조한다(2026-12-08).

    gold_check는 추출 결과를 보므로 적재 때 고친 것(번호 채우기·나누기·긴급권고 추가)이 빠진다. 여기서는 권고를
    수신기관 + 정답 핵심어(원문 그대로의 짧은 구절)로, 원인을 종류 + 핵심어로 찾고 권고→원인(ADDRESSES)을 잰다.
    애매 연결은 맞음에도 틀림에도 세지 않는다.
    """
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["reports"]
    tot = {"rec": [0, 0], "cause": [0, 0], "link": [0, 0, 0]}   # 맞음, 정답 수 (연결은 + 그래프 연결 수)
    out = []
    with drv.session() as s:
        for b, g in gold.items():
            recs = s.run("""MATCH (:Report {report_id: $b})-[:ISSUED]->(x:Recommendation)
                            OPTIONAL MATCH (x)-[:TO]->(o)
                            RETURN x.rec_id AS id, x.text + ' ' + reduce(a = '', p IN coalesce(x.parts, []) | a + ' ' + p) AS text,
                                   collect(o.name) AS to""", b=b).data()
            causes = s.run("MATCH (:Report {report_id: $b})-[:FOUND_CAUSE]->(c) RETURN c.cause_id AS id, c.kind AS kind, c.text AS text",
                           b=b).data()
            links = {(r["r"], r["c"]) for r in s.run("""MATCH (:Report {report_id: $b})-[:ISSUED]->(x)-[:ADDRESSES]->(c)
                                                        RETURN x.rec_id AS r, c.cause_id AS c""", b=b)}

            def find_rec(gr):
                k = _nospace(gr["key"])
                return next((r["id"] for r in recs if k in _nospace(r["text"])
                             and orgs.normalize(gr["recipient"])[0] in r["to"]), None)

            def gold_rec(ref):
                num, _, org = ref.partition("|")
                return next((gr for gr in g["recommendations"] if gr["number"] == num
                             and (not org or gr["recipient"] == org)), None)

            def find_cause(key):
                k = _nospace(key)
                return next((c["id"] for c in causes if k in _nospace(c["text"])), None)

            rh = sum(1 for gr in g["recommendations"] if find_rec(gr))
            ch = sum(1 for gc in g["causes"] if (cid := find_cause(gc["key"]))
                     and next(c["kind"] for c in causes if c["id"] == cid) == gc["kind"])

            def pair(l):
                gr = gold_rec(l[0])
                return (find_rec(gr) if gr else None, find_cause(l[1]))
            want = {pair(l) for l in g["links"]}
            amb = {pair(l) for l in g.get("ambiguous_links", [])}
            hit = len({p for p in want if None not in p} & links)
            judged = links - amb
            tot["rec"][0] += rh; tot["rec"][1] += len(g["recommendations"])
            tot["cause"][0] += ch; tot["cause"][1] += len(g["causes"])
            tot["link"][0] += hit; tot["link"][1] += len(g["links"]); tot["link"][2] += len(judged)
            out.append(f"  {b}: 권고 {rh}/{len(g['recommendations'])} (그래프 {len(recs)}), 원인 {ch}/{len(g['causes'])} "
                       f"(그래프 {len(causes)}), 연결 {hit}/{len(g['links'])} (그래프 연결 중 애매 제외 {len(judged)}, 표본 밖 {len(judged) - hit})")
    p = tot["link"][0] / tot["link"][2] if tot["link"][2] else 0
    r = tot["link"][0] / tot["link"][1] if tot["link"][1] else 0
    out.insert(0, f"정답 표본 {len(gold)}건 ↔ 그래프: 권고 {tot['rec'][0]}/{tot['rec'][1]}, 원인 {tot['cause'][0]}/{tot['cause'][1]}, "
                  f"연결 재현율 {r:.2f} ({tot['link'][0]}/{tot['link'][1]}), 정밀도 {p:.2f} ({tot['link'][0]}/{tot['link'][2]})")
    return out


def recipient_check(ext: dict) -> list[str]:
    """표본 조사 때 사람이 확인한 수신기관(일부만 확인한 칸 포함)이 추출된 수신기관에 모두 있는가."""
    out, ok, n = [], 0, 0
    for r in csv.DictReader(open(CURATED, encoding="utf-8-sig")):
        b, want = r["게시물ID"], {orgs.normalize(x)[0] for x in r["권고수신기관_확인분"].split(";") if x.strip() and x != "미검증"}
        if not want or b not in ext:
            continue
        got = {orgs.normalize(t)[0] for rec in ext[b]["recommendations"] for t in rec["recipients"]}
        n += 1
        if want <= got:
            ok += 1
        else:
            out.append(f"  {b}: 확인분 {sorted(want)} / 추출 {sorted(got)}")
    return [f"수신기관 대조(표본 조사 확인분): {ok}/{n}건 일치"] + out


def date_check(drv) -> list[str]:
    with drv.session() as s:
        got = {r["b"]: r for r in s.run(
            "MATCH (r:Report)-[:ABOUT]->(i:Incident) RETURN r.report_id AS b, r.accident_date AS d, i.incident_id AS i").data()}
    out, ok, n = [], 0, 0
    for r in csv.DictReader(open(CURATED, encoding="utf-8-sig")):
        if r["발생일"] and r["게시물ID"] in got:
            n += 1
            if got[r["게시물ID"]]["d"] == r["발생일"]:
                ok += 1
            else:
                out.append(f"  {r['게시물ID']}: 표본 {r['발생일']} / 그래프 {got[r['게시물ID']]['d']}")
    pairs: dict[str, set] = {}
    for r in csv.DictReader(open(PAIRS, encoding="utf-8-sig")):
        pairs.setdefault(r["incident_id"], set()).add(got[r["board_id"]]["i"])
    merged = sum(1 for v in pairs.values() if len(v) == 1)
    return [f"발생일 대조(표본 조사): {ok}/{n}건 일치", *out,
            f"중간·최종 보고서 쌍(조사 기록 4쌍): {merged}/{len(pairs)}쌍이 한 사고로 묶임"]


def coverage(ext: dict, drv) -> list[str]:
    with drv.session() as s:
        kinds = {r["b"]: r["k"] for r in s.run("MATCH (r:Report) RETURN r.report_id AS b, r.report_kind AS k").data()}
        g = s.run("""MATCH (i:Incident) WITH count(i) AS inc
                     MATCH (r:Report) WITH inc, count(r) AS rep
                     OPTIONAL MATCH (o:Organization) RETURN inc, rep, count(o) AS org""").single()
        top = s.run("""MATCH (rec:Recommendation)-[:TO]->(o:Organization)
                       RETURN o.name AS o, count(rec) AS n ORDER BY n DESC LIMIT 8""").data()
    final = [b for b, k in kinds.items() if k == "최종"]
    no_rec = [b for b in final if not ext.get(b, {}).get("recommendations")]
    no_cause = [b for b in final if not ext.get(b, {}).get("causes")]
    status = {}
    for x in ext.values():
        status[x["status"]] = status.get(x["status"], 0) + 1
    dropped = sum(len(x.get("dropped", [])) for x in ext.values())
    recs = sum(len(x["recommendations"]) for x in ext.values())
    causes = sum(len(x["causes"]) for x in ext.values())
    links = sum(len(x["links"]) for x in ext.values())
    no_to = sum(1 for x in ext.values() for r in x["recommendations"] if not r["recipients"])
    linked = sum(1 for x in ext.values() for r in x["recommendations"] if any(l["rec"] == r["id"] for l in x["links"]))
    return [f"그래프: 사고 {g['inc']}, 보고서 {g['rep']}, 기관 {g['org']}",
            f"추출 상태: {status}, 원문 대조로 버린 항목 {dropped}",
            f"원인 {causes}, 권고 {recs} (수신기관 미상 {no_to}), 권고→원인 {links} (원인과 이어진 권고 {linked}/{recs})",
            f"최종보고서 {len(final)}건 중 권고 0건 {len(no_rec)} {no_rec}, 원인 0건 {len(no_cause)} {no_cause}",
            "권고 많이 받은 기관: " + ", ".join(f"{t['o']} {t['n']}" for t in top)]


def count_check(drv) -> list[str]:
    final = {json.loads(l)["id"]: json.loads(l) for l in FINAL.read_text(encoding="utf-8").splitlines() if l.strip()}
    out = []
    with drv.session() as s:
        for qid, (q, desc) in COUNTS.items():
            rows = s.run(q).data()
            got = {b for r in rows for b in r["reports"]}
            want = set(final[qid]["expected_reports"])
            mark = "일치" if got == want else "불일치"
            out.append(f"  {qid} ({desc}): 사고 {len(rows)}건, 보고서 {len(got)} / 정답 {len(want)} → {mark}"
                       + (f" 빠짐 {sorted(want - got)} 더 있음 {sorted(got - want)}" if got != want else ""))
    return ["건수 질문 고정 Cypher:"] + out


def facts_check(drv) -> list[str]:
    """5단계 보강: 차량·원인 유형 정답 표본, 채워진 정도, 새 관계로 묻는 예시."""
    if not FACTS.exists():
        return ["차량·원인 유형: 추출 결과 없음"]
    fx = {json.loads(l)["board_id"]: json.loads(l) for l in FACTS.read_text(encoding="utf-8").splitlines() if l}
    gold = json.loads(FACTS_GOLD.read_text(encoding="utf-8"))["reports"]
    out, vh, vn, th, tn = [], 0, 0, 0, 0
    for b, g in gold.items():
        x = fx.get(b, {"vehicles": [], "cause_types": []})
        for gv in g["vehicles"]:
            vn += 1
            ok = any(v["role"] == gv["role"] and v["train_no"] == gv["train_no"] and v["train_type"] == gv["train_type"]
                     and all(m in f"{v['model']} {v['formation']}" for m in gv["model_has"])
                     and v["vehicle_class"] == gv["vehicle_class"] for v in x["vehicles"])
            vh += ok
            if not ok:
                out.append(f"  {b} 차량 틀림: 정답 {gv} / 추출 {x['vehicles']}")
        got = {c["cause"]: c["types"] for c in x["cause_types"]}
        for cid, allowed in g["cause_types"].items():
            tn += 1
            ok = bool(got.get(cid)) and got[cid][0] in allowed
            th += ok
            if not ok:
                out.append(f"  {b} {cid} 유형 틀림: 허용 {allowed} / 추출 {got.get(cid)}")
    out.insert(0, f"차량·원인 유형 정답 표본 {len(gold)}건: 차량 {vh}/{vn}, 원인 유형(주된 유형) {th}/{tn}")
    status = {}
    for x in fx.values():
        status[x["status"]] = status.get(x["status"], 0) + 1
    with drv.session() as s:
        g = s.run("""MATCH (r:Report) WITH count(r) AS rep
                     OPTIONAL MATCH (r2:Report) WHERE (r2)-[:INVOLVED]->(:Vehicle) WITH rep, count(r2) AS with_v
                     OPTIONAL MATCH (v:Vehicle) WITH rep, with_v, count(v) AS v
                     OPTIONAL MATCH (c:Cause) WITH rep, with_v, v, count(c) AS c
                     OPTIONAL MATCH (c2:Cause) WHERE (c2)-[:OF_TYPE]->() WITH rep, with_v, v, c, count(c2) AS typed
                     OPTIONAL MATCH (i:Incident) WHERE (i)-[:ON_LINE]->() WITH rep, with_v, v, c, typed, count(i) AS on_line
                     OPTIONAL MATCH (i2:Incident) WHERE (i2)-[:AT]->() WITH rep, with_v, v, c, typed, on_line, count(i2) AS at
                     OPTIONAL MATCH (p:Place) WITH rep, with_v, v, c, typed, on_line, at, count(p) AS places
                     OPTIONAL MATCH (l:Line) RETURN rep, with_v, v, c, typed, on_line, at, places, count(l) AS lines""").single()
        cls = s.run("""MATCH (k:VehicleClass)<-[:OF_CLASS]-(:Vehicle)<-[:INVOLVED]-(:Report)-[:ABOUT]->(i:Incident)
                       WITH k, count(DISTINCT i) AS n WHERE n > 1
                       RETURN k.name AS k, n ORDER BY n DESC""").data()
        types = s.run("""MATCH (c:Cause)-[:OF_TYPE {rank: 1}]->(k:CauseType)
                         RETURN k.name AS k, count(c) AS n ORDER BY n DESC""").data()
        tt = s.run("MATCH (v:Vehicle) RETURN v.train_type AS t, count(*) AS n ORDER BY n DESC").data()
        yongsan = s.run("""MATCH (i:Incident)-[:AT]->(:Place {name: '용산역'}) MATCH (r:Report)-[:ABOUT]->(i)
                           WHERE r.published_date <= '2025-11-06'
                           RETURN i.incident_id AS i, i.accident_date AS d, i.title AS t ORDER BY d""").data()
        k8500 = s.run("""MATCH (k:VehicleClass {name: '8500호대 기관차'})<-[:OF_CLASS]-(:Vehicle)<-[:INVOLVED]-(r:Report)-[:ABOUT]->(i:Incident)
                         WHERE r.published_date <= '2025-11-06'
                         RETURN DISTINCT i.incident_id AS i, i.accident_date AS d ORDER BY d""").data()
    return out + [
        f"추출 상태: {status}, 버리거나 비운 항목 {sum(len(x.get('dropped', [])) for x in fx.values())}",
        f"차량 {g['v']}대 (차량이 있는 보고서 {g['with_v']}/{g['rep']}), 종류: " + ", ".join(f"{t['t']} {t['n']}" for t in tt),
        f"유형이 붙은 원인 {g['typed']}/{g['c']}. 주된 유형: " + ", ".join(f"{t['k']} {t['n']}" for t in types),
        f"장소 {g['places']}곳, 노선 {g['lines']}개. 장소가 붙은 사고 {g['at']}, 노선이 붙은 사고 {g['on_line']}",
        "둘 이상의 사고에 나온 차량 계열: " + ", ".join(f"{c['k']} {c['n']}건" for c in cls),
        f"예시 질의(기준일 2025-11-06): 용산역 사고 {[(r['i'], r['d']) for r in yongsan]}, "
        f"8500호대 기관차 사고 {len(k8500)}건 {[r['i'] for r in k8500]}",
        f"원인 유형 목록: {', '.join(CAUSE_TYPES)}"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ext = _load_extract()
    drv = driver()
    try:
        for block in (coverage(ext, drv), date_check(drv), gold_check(ext), graph_gold_check(drv), recipient_check(ext), count_check(drv),
                      facts_check(drv)):
            print("\n".join(block), end="\n\n")
    finally:
        drv.close()


if __name__ == "__main__":
    main()
