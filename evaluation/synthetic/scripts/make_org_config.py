"""v1 조직 기본 정보의 생성 설정을 고정한다. 생성 전에 한 번 만들고, 결과를 본 뒤 바꾸지 않는다.

입력: data/reference/place_table.csv (backend/app/graph/places.py, 사고 제목의 장소·노선·운영기관)
      v1은 커밋 1fca702의 장소 표(130곳)로 만들었다. 그 뒤 구간 앞쪽 역 규칙으로 장소가 150곳이 됐으므로
      다시 실행하면 설정이 달라진다. v1 설정(v1/config.json)은 고정한 것을 쓴다.
출력: evaluation/synthetic/v1/config.json

무엇을 정하나
- 운영기관마다 본부, 본부마다 관리 단위(역, 시설·전기·차량 사업소, 안전관리팀)와 관할 장소
- 단위마다 책임자·담당자(가상 이름), 사무실·휴대 전화, 메일
- 바뀐 이력: 일부 단위는 기준 기간 중 사람이 바뀐다(인사발령). 작은 역 일부는 이웃 역장이 겸임한다
- 문서: 본부마다 업무분장(2025-01-02), 비상연락망(2025-03-03, 2026-03-02), 바뀐 날짜마다 인사발령
- 문서마다 넣을 흠(약칭, 옛 기관 이름, 누락)

가상 연락처는 실제와 겹치지 않는 형식만 쓴다. 전화는 국번이 0으로 시작(실제로 배정하지 않는 형식), 메일은 예약 도메인 .example.
"""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V1 = ROOT / "evaluation/synthetic/v1"
SEED = 20261205
TODAY = date(2026, 12, 5)
PERIOD = (date(2025, 1, 2), date(2026, 11, 30))   # 사람이 바뀌는 기간
REGULAR = ["2025-07-01", "2026-01-02", "2026-07-01"]  # 정기 인사일
CHANGE_SHARE = 0.25     # 기간 중 책임자나 담당자가 바뀌는 단위 비율
CONCURRENT_SHARE = 0.10  # 이웃 역장이 겸임하는 작은 역 비율

AREA = {  # 지역번호
    "수도권": "031", "강원": "033", "충청": "042", "호남": "062", "대구경북": "053", "부산경남": "051",
    "서울": "02", "부산": "051", "인천": "032", "충남": "041",
}
# 한국철도공사는 지역 본부로 나눈다. 노선 기본값 + 역 예외.
KORAIL_LINE_REGION = {
    "1호선": "수도권", "4호선": "수도권", "경원선": "수도권", "경의선": "수도권", "경인선": "수도권", "과천선": "수도권",
    "분당선": "수도권", "안산선": "수도권", "경춘선": "수도권", "남부화물기지선": "수도권",
    "강릉선": "강원", "영동선": "강원", "정선선": "강원", "태백선": "강원",
    "충북선": "충청", "장항선": "충청", "경부선": "충청",
    "광주선": "호남", "전라선": "호남", "호남선": "호남",
    "대구선": "대구경북", "영천삼각선": "대구경북", "중앙선": "대구경북", "경부고속선": "대구경북",
    "경전선": "부산경남", "동해남부선": "부산경남", "울산항선": "부산경남", "진해선": "부산경남",
}
KORAIL_STATION_REGION = {
    **{s: "수도권" for s in "구로역 노량진역 서울역 서정리역 성균관대역 송탄역 수원역 영등포역 오산역 용산역 의왕역 광명역 "
       "양평역 지평역 원덕역".split()},
    **{s: "충청" for s in "도담역".split()},
    **{s: "대구경북" for s in "청도역 남성현역 아포역 대구역 김천구미역 동대구역 신경주역".split()},
    **{s: "부산경남" for s in "상동역 밀양역 미전신호소 부산역 경주역".split()},
}
REGION_NAME = {"수도권": "수도권본부", "강원": "강원본부", "충청": "충청본부", "호남": "호남본부",
               "대구경북": "대구경북본부", "부산경남": "부산경남본부"}
OTHER = {  # 운영기관: (본부 이름, 지역번호, 노선→본부 나누기 함수)
    "서울교통공사": ("서울", lambda lines: "1~4호선 운영본부" if any(l in lines for l in
                                                         ("서울교통공사 2호선", "서울교통공사 3호선", "서울교통공사 4호선", "서울교통공사 과천선"))
                     else "5~8호선 운영본부"),
    "부산교통공사": ("부산", lambda lines: "운영본부"),
    "공항철도": ("인천", lambda lines: "운영본부"),
    "서울시메트로9호선": ("서울", lambda lines: "운영본부"),
    "에스알": ("충청", lambda lines: "고속철도운영본부"),
    "한국중부발전": ("충남", lambda lines: "서천발전본부 철도운영팀"),
}
SEOUL_1_4 = {"창동기지": ["서울교통공사 4호선"]}  # 제목에 노선이 없는 기지
DOMAIN = {"한국철도공사": "korail.example", "서울교통공사": "seoulmetro.example", "부산교통공사": "busanmetro.example",
          "공항철도": "arex.example", "서울시메트로9호선": "metro9.example", "에스알": "srail.example",
          "한국중부발전": "komipo.example"}
OLD_NAME = {"서울교통공사": "서울메트로", "공항철도": "코레일공항철도"}
SHORT = {"한국철도공사": "코레일", "서울교통공사": "서울교통", "부산교통공사": "부산교통", "서울시메트로9호선": "메트로9",
         "공항철도": "공철", "에스알": "SR", "한국중부발전": "중부발전"}

SURNAMES = list("김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국")
SYLL = list("가건경근기길남다도동라래련민범병보상서석선성세소수승시아안연영예오온용우운원유윤은이인재정조준지진찬창채철태한해현형호화환효후훈희")


def names(rng):
    seen = set()
    while True:
        n = rng.choice(SURNAMES) + rng.choice(SYLL) + rng.choice(SYLL)
        if n[1] != n[2] and n not in seen:
            seen.add(n)
            yield n


def phone(rng, area, used):
    while True:
        p = f"{area}-0{rng.randint(100, 999)}-{rng.randint(1000, 9999)}"
        if p not in used:
            used.add(p)
            return p


def mobile(rng, used):
    while True:
        p = f"010-0{rng.randint(100, 999)}-{rng.randint(1000, 9999)}"
        if p not in used:
            used.add(p)
            return p


def rand_date(rng, a, b):
    return a + timedelta(days=rng.randint(0, (b - a).days))


def main():
    rng = random.Random(SEED)
    rows = list(csv.DictReader(open(ROOT / "data/reference/place_table.csv", encoding="utf-8")))
    # 장소 → (운영기관, 본부). 한 장소를 여러 기관이 쓰면 기관마다 따로 관리한다.
    hq = {}  # (기관, 본부) -> {"area":..., "places": [...]}
    for r in rows:
        for op in r["operators"].split(";"):
            if not op:
                continue
            lines = [l for l in r["lines"].split(";") if l.startswith(op)]
            if op == "한국철도공사":
                region = KORAIL_STATION_REGION.get(r["place"])
                if not region:
                    region = next((KORAIL_LINE_REGION[l.split(" ", 1)[1]] for l in lines
                                   if l.split(" ", 1)[1] in KORAIL_LINE_REGION), "수도권")
                key, area = (op, REGION_NAME[region]), AREA[region]
            else:
                a, f = OTHER[op]
                key, area = (op, f(lines or SEOUL_1_4.get(r["place"], []))), AREA[a]
            hq.setdefault(key, {"area": area, "places": []})["places"].append(
                {"place": r["place"], "kind": r["kind"], "lines": [l.split(" ", 1)[1] for l in lines]})

    gen, used = names(rng), set()
    units, people, changes = [], [], []

    def person(org, area, title):
        p = {"person_id": f"P{len(people) + 1:04d}", "name": next(gen), "title": title,
             "office": phone(rng, area, used), "mobile": mobile(rng, used)}
        p["email"] = f"p{p['person_id'][1:]}@{DOMAIN[org]}"
        people.append(p)
        return p["person_id"]

    for (org, h), d in sorted(hq.items()):
        area, places = d["area"], sorted(d["places"], key=lambda x: x["place"])
        stations = [p for p in places if p["kind"] in ("역", "신호소", "건널목")]
        depots = [p["place"] for p in places if p["kind"] == "차량기지"]
        uid = lambda: f"U{len(units) + 1:03d}"
        # 본부 안전관리팀: 본부 전체
        units.append({"unit_id": uid(), "org": org, "hq": h, "name": "안전관리팀", "kind": "안전",
                      "covers": [p["place"] for p in places], "head": person(org, area, "팀장"),
                      "staff": person(org, area, "차장")})
        # 시설·전기 사업소: 역이 많으면 둘로 나눈다(노선 순으로 반씩)
        groups = [stations] if len(stations) <= 10 else [stations[: len(stations) // 2], stations[len(stations) // 2:]]
        for kind, label in (("시설", "시설사업소"), ("전기", "전기사업소")):
            for i, g in enumerate(groups, 1):
                if not g:
                    continue
                name = label if len(groups) == 1 else f"{label} 제{i}"
                units.append({"unit_id": uid(), "org": org, "hq": h, "name": name, "kind": kind,
                              "covers": [p["place"] for p in g], "head": person(org, area, "소장"),
                              "staff": person(org, area, "과장")})
        units.append({"unit_id": uid(), "org": org, "hq": h, "name": "차량사업소", "kind": "차량",
                      "covers": depots or ["본부 소속 차량"], "head": person(org, area, "소장"),
                      "staff": person(org, area, "과장")})
        # 역: 역마다 역장·운영 담당. 일부 작은 역은 이웃 역장이 겸임
        prev = None
        for p in stations:
            if p["kind"] != "역":
                continue
            concurrent = prev is not None and rng.random() < CONCURRENT_SHARE
            head = prev["head"] if concurrent else person(org, area, "역장")
            u = {"unit_id": uid(), "org": org, "hq": h, "name": p["place"], "kind": "역", "covers": [p["place"]],
                 "head": head, "staff": person(org, area, "운영과장"),
                 "concurrent_with": prev["name"] if concurrent else None}
            units.append(u)
            prev = u if not concurrent else prev

    # 바뀐 이력: 단위의 책임자나 담당자가 기간 중 새 사람으로 바뀐다
    for u in units:
        if rng.random() >= CHANGE_SHARE or u.get("concurrent_with"):
            continue
        role = rng.choice(["head", "staff"])
        old = next(p for p in people if p["person_id"] == u[role])
        area = old["office"].split("-")[0]
        new = person(u["org"], area, old["title"])
        # 정기 인사(1월·7월 첫 근무일)가 대부분이고 일부는 수시 인사(달의 첫 근무일)
        if rng.random() < 0.8:
            when = date.fromisoformat(rng.choice(REGULAR))
        else:
            when = rand_date(rng, PERIOD[0] + timedelta(days=30), PERIOD[1])
            when = date(when.year, when.month, 1)
            while when.weekday() >= 5:
                when += timedelta(days=1)
        changes.append({"unit_id": u["unit_id"], "role": role, "from": old["person_id"], "to": new, "date": when.isoformat()})

    def holder(u, role, on):
        pid = u[role]
        for c in sorted(changes, key=lambda c: c["date"]):
            if c["unit_id"] == u["unit_id"] and c["role"] == role and c["date"] <= on:
                pid = c["to"]
        if role == "head" and u.get("concurrent_with"):
            base = next(x for x in units if x["org"] == u["org"] and x["hq"] == u["hq"] and x["name"] == u["concurrent_with"])
            return holder(base, "head", on)
        return pid

    # 문서
    docs = []
    noise_pool = ["abbrev", "old_name", "omit"]
    for (org, h) in sorted(hq):
        us = [u for u in units if u["org"] == org and u["hq"] == h]
        for kind, on in (("duty", "2025-01-02"), ("contact", "2025-03-03"), ("contact", "2026-03-02")):
            pool = [n for n in noise_pool if n != "old_name" or org in OLD_NAME]
            if kind == "duty":
                pool = [n for n in pool if n != "omit"]
            noise = rng.sample(pool, 1)
            snap = [{"unit_id": u["unit_id"], "unit": u["name"], "kind": u["kind"], "covers": u["covers"],
                     "concurrent_with": u.get("concurrent_with"),
                     "head": holder(u, "head", on), "staff": holder(u, "staff", on)} for u in us]
            omitted = []
            if "omit" in noise:
                cand = [s["unit_id"] for s in snap if s["kind"] == "역"] or [s["unit_id"] for s in snap]
                omitted = rng.sample(cand, min(len(cand), max(1, len(cand) // 8)))
            docs.append({"doc_id": f"{org}-{h}-{kind}-{on}".replace(" ", "_").replace("~", "-"), "kind": kind,
                         "org": org, "hq": h, "date": on, "units": snap, "noise": noise, "omitted": omitted})
        for when in sorted({c["date"] for c in changes if any(u["unit_id"] == c["unit_id"] for u in us)}):
            if when > TODAY.isoformat():
                continue
            cs = [c for c in changes if c["date"] == when and any(u["unit_id"] == c["unit_id"] for u in us)]
            pool = [n for n in ["abbrev", "old_name"] if n != "old_name" or org in OLD_NAME]
            docs.append({"doc_id": f"{org}-{h}-order-{when}".replace(" ", "_").replace("~", "-"), "kind": "order",
                         "org": org, "hq": h, "date": when, "changes": cs, "noise": rng.sample(pool, 1),
                         "number": f"인사-{when[:4]}-{rng.randint(100, 999)}"})

    V1.mkdir(parents=True, exist_ok=True)
    out = {"seed": SEED, "today": TODAY.isoformat(), "hq": [{"org": o, "hq": h, "area": d["area"]} for (o, h), d in sorted(hq.items())],
           "units": units, "people": people, "changes": changes, "docs": docs,
           "old_name": OLD_NAME, "short": SHORT}
    (V1 / "config.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print(f"본부 {len(hq)} · 단위 {len(units)} · 사람 {len(people)} · 바뀜 {len(changes)} · 문서 {len(docs)} "
          f"{dict(Counter(d['kind'] for d in docs))}")


if __name__ == "__main__":
    main()
