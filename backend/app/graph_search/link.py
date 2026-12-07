"""출발 노드 연결: 질문 글에서 그래프의 값을 찾아 출발점(장소·기관·노선·차량 계열·보고서·사고 종류)을 정한다.

규칙만 쓴다. 그래프의 값 목록(Place.name 등)을 글자 그대로 찾고, 몇 가지 표기 차이만 받아 준다.
- 역 이름은 "역"을 뗀 이름도 받는다("도담" → '도담역'). 단 앞이 한글이면 받지 않는다("북영천"의 "영천").
- 보고서 번호는 "ARAIB 2026-5", "2024-1 보고서"를 'ARAIB/R 2026-5'로 맞춘다.
- 기관은 짧은 이름도 받는다("철도공사" → '한국철도공사').
- 사고 종류는 풀어 쓴 말도 받는다("선로를 벗어난" → 탈선). 목록은 아래 TYPE_WORDS에 고정한다.
겹치는 글자는 긴 것을 먼저 잡는다("코레일공항철도"를 "코레일"로 잡지 않는다).

기준일(as_of)이 있으면 그날까지 보고서가 하나라도 공개된 사고만 후보로 낸다. 사고 당일 질문(s1)에서는
그 사고가 아직 그래프에 "없는" 것으로 다뤄야 하기 때문이다. 이때도 장소·종류는 출발점으로 남는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

TYPE_WORDS: dict[str, list[str]] = {
    "탈선": ["탈선", "선로를 벗어", "레일 밖으로 벗어", "선로 이탈"],
    "충돌": ["충돌", "부딪"],
    "화재": ["화재", "불이 나", "불이 난"],
    "사상": ["사상", "치인", "치여", "사망", "부상"],
    "단전": ["단전", "전기가 끊"],
    "폭발": ["폭발"],
}
FREIGHT_WORDS = ["화물", "화차"]

ORG_ALIASES: dict[str, str] = {
    "철도공사": "한국철도공사", "코레일": "한국철도공사",
    "철도시설공단": "국가철도공단", "철도공단": "국가철도공단",
    "서울메트로": "서울교통공사", "서울도시철도공사": "서울교통공사",
    "교통안전공단": "한국교통안전공단", "코레일공항철도": "공항철도",
}

REPORT_NO = re.compile(r"(?<![\d-])(20\d\d)-(\d{1,3})(?![\d-])")


@dataclass
class Catalog:
    places: list[str]
    orgs: list[str]
    lines: dict[str, str]          # line_id -> 노선 이름
    classes: list[str]
    report_nos: dict[str, str]     # 'ARAIB/R 2026-5' -> report_id


@dataclass
class Linked:
    places: list[str] = field(default_factory=list)
    orgs: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    reports: list[str] = field(default_factory=list)
    accident_types: list[str] = field(default_factory=list)
    freight: bool = False
    dates: list[str] = field(default_factory=list)   # 글에 적힌 날짜(YYYY-MM-DD). 사고 발생일과 맞춰 본다
    date_prefixes: list[str] = field(default_factory=list)  # 기준일로 해석한 상대 연월

    def empty(self) -> bool:
        return not (self.places or self.orgs or self.lines or self.classes or self.reports)


def catalog(drv) -> Catalog:
    with drv.session() as s:
        places = [r["v"] for r in s.run("MATCH (p:Place) RETURN p.name AS v")]
        orgs = [r["v"] for r in s.run("MATCH (o:Organization) RETURN o.name AS v")]
        lines = {r["i"]: r["n"] for r in s.run("MATCH (l:Line) RETURN l.line_id AS i, l.name AS n")}
        classes = [r["v"] for r in s.run("MATCH (k:VehicleClass) RETURN k.name AS v")]
        reps = {r["n"]: r["b"] for r in s.run(
            "MATCH (r:Report) WHERE r.report_no IS NOT NULL RETURN r.report_no AS n, r.report_id AS b")}
    return Catalog(places, orgs, lines, classes, reps)


def _surface_forms(cat: Catalog) -> list[tuple[str, str, str]]:
    """(찾을 글자, 종류, 그래프 값). 긴 글자부터."""
    forms: list[tuple[str, str, str]] = []
    for p in cat.places:
        forms.append((p, "place", p))
        if p.endswith("역") and len(p) >= 3:
            forms.append((p[:-1], "place", p))
    for o in cat.orgs:
        forms.append((o, "org", o))
    for alias, canon in ORG_ALIASES.items():
        if canon in cat.orgs:
            forms.append((alias, "org", canon))
    for k in cat.classes:
        forms.append((k, "class", k))
        m = re.match(r"(\d{4})호대", k)
        if m:
            forms.append((m.group(1) + "호대", "class", k))
    for line_id, name in cat.lines.items():
        # 노선 이름만으로는 운영기관이 갈린다("1호선"). 고유한 이름만 받는다.
        if sum(n == name for n in cat.lines.values()) == 1 and len(name) >= 3:
            forms.append((name, "line", line_id))
    return sorted(forms, key=lambda f: -len(f[0]))


def link(text: str, cat: Catalog, as_of: str | None = None, date_text: str | None = None) -> Linked:
    out = Linked()
    taken: list[tuple[int, int]] = []
    for surface, kind, value in _surface_forms(cat):
        for m in re.finditer(re.escape(surface), text):
            a, b = m.span()
            if any(a < y and x < b for x, y in taken):
                continue
            if kind == "place" and a > 0 and re.match(r"[가-힣]", text[a - 1]):
                continue
            taken.append((a, b))
            bucket = {"place": out.places, "org": out.orgs, "class": out.classes, "line": out.lines}[kind]
            if value not in bucket:
                bucket.append(value)
    if "ARAIB" in text or "보고서" in text:
        for y, n in REPORT_NO.findall(text):
            rid = cat.report_nos.get(f"ARAIB/R {y}-{int(n)}")
            if rid and rid not in out.reports:
                out.reports.append(rid)
    for t, words in TYPE_WORDS.items():
        if any(w in text for w in words):
            out.accident_types.append(t)
    out.freight = any(w in text for w in FREIGHT_WORDS)
    out.dates = sorted(set(re.findall(r"20\d\d-\d\d-\d\d", text)))
    current = date_text if date_text is not None else text
    # 공개 시점의 상대 날짜는 사고 발생일로 오해하지 않는다.
    if as_of and "사고" in current and not any(w in current for w in ("공개", "발표", "발행", "공표")):
        for when, month in re.findall(r"(작년|올해|재작년)\s*(\d{1,2})월", current):
            if 1 <= int(month) <= 12:
                year = int(as_of[:4]) - {"올해": 0, "작년": 1, "재작년": 2}[when]
                out.date_prefixes.append(f"{year:04d}-{int(month):02d}")
    return out


def candidate_incidents(drv, linked: Linked, as_of: str | None = None, limit: int = 10) -> list[dict]:
    """연결한 값으로 후보 사고를 고른다. 장소·보고서·기관 중 하나는 맞아야 후보가 된다.

    점수: 맞은 장소 수 2점씩, 보고서 번호 3점, 발생일 3점, 기관 1점, 노선 1점, 사고 종류 1점, 화물 여부 1점.
    글에 날짜가 있는데 발생일이 맞는 후보가 없으면, 그 사고는 기준일에 그래프로 알 수 없는 사고다(target_missing).
    """
    if linked.empty():
        return []
    rows = []
    with drv.session() as s:
        rows = s.run("""
            MATCH (i:Incident)
            WHERE $as_of IS NULL OR i.first_published <= $as_of
            OPTIONAL MATCH (i)-[:AT]->(p:Place) WHERE p.name IN $places
            WITH i, collect(DISTINCT p.name) AS places
            OPTIONAL MATCH (r:Report)-[:ABOUT]->(i)
            WHERE r.report_id IN $reports AND ($as_of IS NULL OR r.published_date <= $as_of)
            WITH i, places, collect(DISTINCT r.report_id) AS reports
            OPTIONAL MATCH (i)<-[:ABOUT]-(r2:Report)-[:ISSUED]->(:Recommendation)-[:TO]->(o:Organization)
            WHERE o.name IN $orgs AND ($as_of IS NULL OR r2.published_date <= $as_of)
            WITH i, places, reports, collect(DISTINCT o.name) AS orgs
            OPTIONAL MATCH (i)-[:ON_LINE]->(l:Line) WHERE l.line_id IN $lines
            WITH i, places, reports, orgs, collect(DISTINCT l.line_id) AS lines
            WHERE size(places) + size(reports) + size(orgs) + size(lines) > 0
            RETURN i.incident_id AS incident, i.title AS title, i.accident_date AS date,
                   i.accident_type AS type, i.freight AS freight, places, reports, orgs, lines""",
                     places=linked.places, reports=linked.reports, orgs=linked.orgs, lines=linked.lines,
                     as_of=as_of).data()
    for r in rows:
        type_hit = bool(r["type"]) and any(t in r["type"] for t in linked.accident_types)
        r["date_match"] = r["date"] in linked.dates or bool(r["date"] and any(r["date"].startswith(p) for p in linked.date_prefixes))
        r["score"] = (2 * len(r["places"]) + 3 * r["date_match"] + 3 * len(r["reports"]) + len(r["orgs"]) + len(r["lines"])
                      + type_hit + (linked.freight and bool(r["freight"])))
    return pin(rows)[:limit]


def pin(rows: list[dict]) -> list[dict]:
    """글이 날짜나 보고서 번호로 사고를 가리키고 그와 맞는 후보가 있으면, 그 후보들 안에서만 순위를 매긴다(link-v3).

    점수만 더하면 같은 역의 다른 사고가 장소·기관·노선 점수를 더 받아 날짜가 맞는 사고를 앞지를 수 있다.
    날짜·보고서 번호는 사고 하나를 가리키는 말이라 다른 속성보다 앞선다. 맞는 후보가 없으면 그대로 둔다(target_missing이 판단).
    """
    hit = [r for r in rows if r.get("date_match") or r.get("reports")]
    return sorted(hit or rows, key=lambda r: (-r["score"], r["date"] or ""))


def pinned(c: dict | None) -> bool:
    """후보가 날짜나 보고서 번호로 짚힌 사고인가."""
    return bool(c and (c.get("date_match") or c.get("reports")))


def target_missing(linked: Linked, candidates: list[dict]) -> bool:
    """글이 특정 날짜의 사고를 가리키는데 그 사고가 후보에 없다(기준일에 아직 보고서가 없음 등)."""
    return bool(linked.dates or linked.date_prefixes) and not any(c["date_match"] for c in candidates)


TIE_TEXT = """
MATCH (i:Incident) WHERE i.incident_id IN $ids
OPTIONAL MATCH (i)<-[:ABOUT]-(r:Report)-[:FOUND_CAUSE|ISSUED]->(x)
WHERE $as_of IS NULL OR r.published_date <= $as_of
WITH i, collect(x.text) AS texts
RETURN i.incident_id AS id, i.title + '\n' + reduce(s = '', t IN texts | s + t + '\n') AS text
"""


def break_ties(drv, cands: list[dict], query: str, embed, as_of: str | None = None) -> list[dict]:
    """1순위 점수가 같은 후보가 여럿이면 질문 글과 사고 내용(제목·원인·권고)의 유사도로 순서를 정한다(link-v2, 2026-12-06).

    같은 역에 사고가 둘 이상이면 장소만으로는 점수가 같다. 예전에는 발생일이 이른 사고가 앞섰다.
    embed(texts, input_type)는 KURE 임베더. 동점이 아니면 순서를 바꾸지 않는다.
    """
    if len(cands) < 2 or cands[0]["score"] != cands[1]["score"]:
        return cands
    top = [c for c in cands if c["score"] == cands[0]["score"]]
    with drv.session() as s:
        texts = {r["id"]: r["text"][:2000] for r in s.run(TIE_TEXT, ids=[c["incident"] for c in top], as_of=as_of)}
    import numpy as np
    q = np.array(embed([query], "query")[0])
    docs = np.array(embed([texts.get(c["incident"], c["title"]) for c in top], "document"))
    sims = docs @ q / (np.linalg.norm(docs, axis=1) * np.linalg.norm(q) + 1e-9)
    for c, sim in zip(top, sims):
        c["tie_sim"] = round(float(sim), 4)
    top.sort(key=lambda c: -c["tie_sim"])
    return top + cands[len(top):]
