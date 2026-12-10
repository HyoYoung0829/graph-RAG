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
# 사내 문서 번호: "코레일-안전-2024-0706", "철도공단-점검-2025-0526"(기관-종류-연도-번호). 조사보고서 번호와 겹치지 않는다
DOC_NO = re.compile(r"[가-힣A-Za-z]+-(?:안전|정비|점검|규정)-20\d\d-\d{3,4}")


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
    months: list[str] = field(default_factory=list)  # 사고 발생 연월(YYYY-MM). "작년 8월 ~ 사고"를 기준일로 풀어 쓴 것
    pub_months: list[str] = field(default_factory=list)   # 보고서 공개 연월(YYYY-MM). "작년 8월에 발표된 보고서"
    report_nos: list[str] = field(default_factory=list)   # 글에 적힌 보고서 번호('ARAIB/R 2024-8'). 그래프에 없어도 남긴다
    doc_nos: list[str] = field(default_factory=list)      # 글에 적힌 사내 문서 번호('코레일-안전-2024-0706')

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


YEAR_WORDS = {"재작년": 2, "지난해": 1, "작년": 1, "올해": 0, "금년": 0}
# (연도 말)? M월 (D일)? — 연도 말은 "2025년" 또는 YEAR_WORDS. 앞뒤가 숫자면 받지 않는다("12개월", "2025-08").
MONTH = re.compile(r"(?:(20\d\d)년|(재작년|지난해|작년|올해|금년))?\s*(?<!\d)(\d{1,2})월(?:\s*(\d{1,2})일)?")
# 날짜 말 바로 뒤에 오면 그 날짜는 보고서가 나온 날이다(사고 날짜가 아니다). "작년 8월에 발표된", "올해 3월 공개한"
PUB_AFTER = re.compile(r"^\s*(?:에|중에|쯤|경)?\s*(?:공개|발표|공표|발간|발행|게시|나온|나왔)")
# 날짜 말 뒤 같은 문장 안에 사고를 뜻하는 말이 다른 일(점검·회의 등)보다 먼저 와야 사고 날짜로 본다.
# "올해 9월 점검에서 미흡"의 9월은 사고 날짜가 아니다.
ACCIDENT_AFTER = re.compile("사고|탈선|충돌|추돌|화재|사상|사망|부상|치인|치여|단전|폭발|불이 나|선로를 벗어|났|발생")
OTHER_EVENT = re.compile("점검|회의|계획|발령|공문|이행|조치|교육|훈련|개정|시행|정비|인사")
WINDOW = 30


def _accident_date_phrase(after: str) -> bool:
    after = re.split(r"[.?!\n]", after, maxsplit=1)[0][:WINDOW]
    acc, other = ACCIDENT_AFTER.search(after), OTHER_EVENT.search(after)
    return bool(acc) and not (other and other.start() < acc.start())


def resolve_dates(text: str, as_of: str | None) -> tuple[list[str], list[str], list[str]]:
    """글의 연월 말을 기준일로 풀어 (사고 날짜, 사고 연월, 공개 연월)로 나눈다(link-v4).

    - "작년 8월" = 기준일 연도 - 1의 8월. "8월"처럼 연도가 없으면 기준일까지 가장 가까운 8월(기준일이 3월이면 작년 8월).
    - 일까지 있으면 날짜(YYYY-MM-DD)로, 없으면 연월(YYYY-MM)로 낸다.
    - 바로 뒤에 공개·발표·공표가 오면 공개 연월로 따로 낸다. 사고 발생일과 맞춰 보지 않는다.
    - 그 밖에는 같은 문장에서 뒤따르는 말이 사고일 때만 사고 날짜로 낸다(점검·회의 날짜는 버린다).
    기준일이 없으면 연도를 적은 말("2025년 8월")만 푼다.
    """
    dates, months, pubs = [], [], []
    last_year = None   # 앞에서 연도를 적었으면 뒤의 "11월 18일"은 같은 해다("2024년 9월 1일 … 11월 18일", 2026-12-08)
    for m in MONTH.finditer(text):
        year, word, mon, day = m.groups()
        mon = int(mon)
        if not 1 <= mon <= 12:
            continue
        if year:
            y = last_year = int(year)
        elif last_year:
            y = last_year
        elif word:
            if not as_of:
                continue
            y = int(as_of[:4]) - YEAR_WORDS[word]
        else:
            if not as_of:
                continue
            y = int(as_of[:4]) - (mon > int(as_of[5:7]))
        ym = f"{y:04d}-{mon:02d}"
        if as_of and ym > as_of[:7]:   # 기준일보다 뒤의 달은 지나간 사고를 가리킬 수 없다
            continue
        if PUB_AFTER.match(text[m.end():]):
            pubs.append(ym)
        elif not _accident_date_phrase(text[m.end():]):
            continue
        elif day and 1 <= int(day) <= 31:
            dates.append(f"{ym}-{int(day):02d}")
        else:
            months.append(ym)
    return sorted(set(dates)), sorted(set(months)), sorted(set(pubs))


def link(text: str, cat: Catalog, as_of: str | None = None) -> Linked:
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
            no = f"ARAIB/R {y}-{int(n)}"
            if no not in out.report_nos:
                out.report_nos.append(no)
            rid = cat.report_nos.get(no)
            if rid and rid not in out.reports:
                out.reports.append(rid)
    for t, words in TYPE_WORDS.items():
        if any(w in text for w in words):
            out.accident_types.append(t)
    out.freight = any(w in text for w in FREIGHT_WORDS)
    out.doc_nos = list(dict.fromkeys(DOC_NO.findall(text)))
    dates, out.months, out.pub_months = resolve_dates(text, as_of)
    out.dates = sorted(set(re.findall(r"20\d\d-\d\d-\d\d", text)) | set(dates))
    return out


def candidate_incidents(drv, linked: Linked, as_of: str | None = None, limit: int = 10) -> list[dict]:
    """연결한 값으로 후보 사고를 고른다. 장소·보고서·기관 중 하나는 맞아야 후보가 된다.

    점수: 맞은 장소 수 2점씩, 보고서 번호 3점, 발생일(날짜 또는 연월) 3점, 공개 연월 3점, 기관 1점, 노선 1점,
    사고 종류 1점, 화물 여부 1점.
    글에 날짜·보고서 번호가 있는데 맞는 후보가 없으면, 그 사고는 기준일에 그래프로 알 수 없는 사고다(target_missing).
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
            OPTIONAL MATCH (r3:Report)-[:ABOUT]->(i) WHERE $as_of IS NULL OR r3.published_date <= $as_of
            RETURN i.incident_id AS incident, i.title AS title, i.accident_date AS date,
                   i.accident_type AS type, i.freight AS freight, places, reports, orgs, lines,
                   collect(DISTINCT r3.published_date) AS published""",
                     places=linked.places, reports=linked.reports, orgs=linked.orgs, lines=linked.lines,
                     as_of=as_of).data()
    for r in rows:
        type_hit = bool(r["type"]) and any(t in r["type"] for t in linked.accident_types)
        r["date_match"] = date_match(r["date"], linked)
        r["pub_match"] = any(p and p[:7] in linked.pub_months for p in r.pop("published", None) or [])
        r["score"] = (2 * len(r["places"]) + 3 * r["date_match"] + 3 * r["pub_match"] + 3 * len(r["reports"])
                      + len(r["orgs"]) + len(r["lines"]) + type_hit + (linked.freight and bool(r["freight"])))
    return pin(rows)[:limit]


def date_match(accident_date: str | None, linked: Linked) -> bool:
    """사고 발생일이 글의 날짜와 같거나 글의 연월 안에 든다."""
    return bool(accident_date) and (accident_date in linked.dates or accident_date[:7] in linked.months)


def pin(rows: list[dict]) -> list[dict]:
    """글이 날짜나 보고서 번호로 사고를 가리키고 그와 맞는 후보가 있으면, 그 후보들 안에서만 순위를 매긴다(link-v3).

    점수만 더하면 같은 역의 다른 사고가 장소·기관·노선 점수를 더 받아 날짜가 맞는 사고를 앞지를 수 있다.
    날짜·보고서 번호는 사고 하나를 가리키는 말이라 다른 속성보다 앞선다. 맞는 후보가 없으면 그대로 둔다(target_missing이 판단).
    """
    hit = [r for r in rows if pinned(r)]
    return sorted(hit or rows, key=lambda r: (-r["score"], r["date"] or ""))


def pinned(c: dict | None) -> bool:
    """후보가 날짜(발생일·공개 연월)나 보고서 번호로 짚힌 사고인가."""
    return bool(c and (c.get("date_match") or c.get("pub_match") or c.get("reports")))


def strong(c: dict | None) -> bool:
    """후보가 사고를 직접 가리키는 말(날짜·보고서 번호·장소)로 잡힌 사고인가. 기관·노선·종류만 맞은 후보는 약하다(link-v5).

    "코레일 화차 베어링 개선계획"처럼 사고 대신 계획 이름으로 물으면 기관·화물만 맞은 엉뚱한 사고가 1순위가 된다(ns-01~03).
    """
    return bool(c and (pinned(c) or c.get("places")))


def target_missing(linked: Linked, candidates: list[dict]) -> bool:
    """글이 날짜·연월·보고서 번호로 사고를 가리키는데 그와 맞는 후보가 없다(기준일에 아직 보고서가 없음 등).

    이때 장소·기관만 맞는 다른 사고를 출발점으로 삼지 않는다(link-v4). 가리키는 말이 여럿이면 하나라도 맞으면 된다.
    """
    asked = bool(linked.dates or linked.months or linked.pub_months or linked.report_nos)
    return asked and not any(pinned(c) for c in candidates)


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


# --- 사내 문서에서 출발하기 (link-v5, 2026-12-08) ---
# 질문이 사고 대신 사내 계획 이름·문서 번호로 권고를 가리키면(vd-12, ns-01~03) 사고 후보로는 출발점을 못 찾는다.
# 사내 문서(InternalDoc)는 자기가 다룬 권고에 ADDRESSES_REC로 이어져 있으므로 문서 → (앞 문서들) → 권고로 거슬러 올라간다.
ANCHOR_SOURCE = "synthetic-v0"
ANCHOR_MIN_SIM = 0.70     # 질문과 문서 조각의 가장 높은 코사인 유사도. 개발용 24문항 + ns 5개에서 정했다
ANCHOR_MARGIN = 0.04      # 다른 사고의 문서와 이만큼은 벌어져야 한다(비슷한 화차 베어링 계획 셋이 0.01 안에 몰림)

CHAIN_RECS = """
MATCH (d:InternalDoc) WHERE d.doc_no IN $nos AND d.source = $source AND d.date <= $as_of
MATCH (d)-[:FOLLOWS*0..8]->(a:InternalDoc) WHERE a.date <= $as_of
MATCH (a)-[e:ADDRESSES_REC]->(x:Recommendation)<-[:ISSUED]-(r:Report)-[:ABOUT]->(i:Incident)
WHERE coalesce(e.how, 'direct') <> 'inherited' AND r.published_date <= $as_of
WITH d, collect(DISTINCT x.rec_id) AS recs, collect(DISTINCT i.incident_id) AS incidents
RETURN d.doc_no AS doc_no, d.date AS date, d.kind AS kind, d.title AS title, recs, incidents
ORDER BY doc_no
"""

DOC_SIM = """
MATCH (d:InternalDoc)-[:HAS_CHUNK]->(c:Chunk) WHERE d.source = $source AND d.date <= $as_of
WITH d, max(vector.similarity.cosine(c.embedding, $qv)) AS sim
MATCH (d)-[e:ADDRESSES_REC]->(:Recommendation)<-[:ISSUED]-(r:Report)-[:ABOUT]->(i:Incident)
WHERE coalesce(e.how, 'direct') <> 'inherited' AND r.published_date <= $as_of
RETURN d.doc_no AS doc_no, sim, collect(DISTINCT i.incident_id) AS incidents
ORDER BY sim DESC LIMIT 30
"""


def pick_doc(rows: list[dict], min_sim: float = ANCHOR_MIN_SIM, margin: float = ANCHOR_MARGIN) -> dict | None:
    """유사도 순 문서 목록 → 출발 문서. 1위가 min_sim 이상이고, 1위와 사고가 겹치지 않는 문서 중 최고보다 margin 이상 높을 때만.

    같은 연쇄(계획 → 일지 → 점검표)는 같은 사고라 서로 경쟁하지 않는다. 순수 함수라 그래프 없이 시험한다.
    """
    if not rows or rows[0]["sim"] < min_sim:
        return None
    top = set(rows[0]["incidents"])
    rival = next((r["sim"] for r in rows[1:] if not top & set(r["incidents"])), 0.0)
    return rows[0] if rows[0]["sim"] - rival >= margin else None


def doc_anchor(drv, as_of: str, doc_nos: list[str] | None = None, query: str | None = None, embed=None) -> dict | None:
    """질문의 사내 문서 번호(먼저) 또는 질문과 가장 가까운 사내 문서 → 그 문서와 앞 문서들이 다룬 권고.

    반환: {how: 'doc_no'|'similar', docs: [{doc_no, date, kind, title}], recs, incidents, sim?} 또는 None.
    기준일 뒤 문서는 번호가 적혀 있어도 쓰지 않는다(missing_docs로 따로 낸다).
    """
    with drv.session() as s:
        if doc_nos:
            rows = s.run(CHAIN_RECS, nos=doc_nos, source=ANCHOR_SOURCE, as_of=as_of).data()
            if rows:
                return {"how": "doc_no", "docs": [{k: r[k] for k in ("doc_no", "date", "kind", "title")} for r in rows],
                        "recs": sorted({x for r in rows for x in r["recs"]}),
                        "incidents": sorted({x for r in rows for x in r["incidents"]})}
        if not (query and embed):
            return None
        qv = embed([query], "query")[0]
        top = pick_doc(s.run(DOC_SIM, qv=qv, source=ANCHOR_SOURCE, as_of=as_of).data())
        if not top:
            return None
        rows = s.run(CHAIN_RECS, nos=[top["doc_no"]], source=ANCHOR_SOURCE, as_of=as_of).data()
    if not rows:
        return None
    r = rows[0]
    return {"how": "similar", "docs": [{k: r[k] for k in ("doc_no", "date", "kind", "title")}], "recs": r["recs"],
            "incidents": r["incidents"], "sim": round(top["sim"], 3)}


def anchor_note(anchor: dict) -> str:
    docs = ", ".join(f"{d['doc_no']}({d['date']} 「{d['title']}」)" for d in anchor["docs"])
    if anchor["how"] == "doc_no":
        return f"질문에 적힌 사내 문서 {docs}와 그 앞 문서들이 다룬 권고에서 출발했다"
    if anchor["how"] == "vector":
        return (f"질문에 장소·날짜·문서 번호가 없어, 문서 검색 상위 조각이 가리킨 사내 문서 {docs}와 그 앞 문서들이 다룬 "
                "권고에서 출발했다")
    return (f"질문이 사고를 특정하지 않아, 질문과 가장 가까운 사내 문서 {docs}와 그 앞 문서들이 다룬 권고에서 출발했다"
            f"(유사도 {anchor['sim']}). 질문이 가리킨 계획이 이 문서가 아니면 이 결과는 해당하지 않는다")


# 질문이 출발 사고와 다른 사고를 함께 가리키는 말(2026-12-08, vd-09: "같은 해 경부고속선 사고가 또 있었던 것 같은데 그거랑 구분해서").
# v2(같은 날 저녁): 새 질문 8개(companion_holdout, 코드를 보지 않은 서브에이전트가 씀)에서 규칙이 1건만 잡아 고쳤다.
# "섞이지 않게·따로 봐" 같은 말을 놓쳤고, 두 번째 사고를 묘사한 말이 출발 사고 찾기에 섞여 출발 사고부터 틀렸다.
OTHER_CUE = re.compile(r"구분|또 있|다른 사고|헷갈|별개|혼동|섞이|섞지|따로|말고")
SAME_YEAR = re.compile(r"같은 해|그해|그 해|같은 년도|같은 연도")
BEFORE = re.compile(r"몇 년 전|예전|이전에|전에도|과거에")
NEAR = re.compile(r"비슷한 시기|같은 시기|그 무렵|그즈음|그 즈음|비슷한 때")
YEAR = re.compile(r"((?:19|20)\d\d)년")
# v3(같은 날 밤, 같은 8개 중 틀린 둘을 보고 고침): "같은 구간에서"는 출발 사고의 노선·장소를 물려받고,
# 열차 종류 말(회송·화물…)이 제목에 있으면 동점을 가른다. 종류 값이 비어 있는 사고의 점수가 null이 되어 맨 위로 가던 것도 고쳤다.
SAME_SPOT = re.compile(r"같은 (?:구간|역|곳|장소|노선|선로|자리|지점)|그 (?:구간|역|노선|자리)")
TRAIN = re.compile(r"회송|화물|무궁화|KTX|SRT|ITX|새마을|전동|구원|입환|모터카|궤도")


def split_other(text: str) -> tuple[str, str | None]:
    """질문 → (출발 사고를 찾을 글, 두 번째 사고를 가리킨 문장). 첫 문장 뒤의 문장에 OTHER_CUE가 있을 때만 뗀다.
    한 문장 안에서 두 사고를 함께 말하면 떼지 않는다(어느 쪽이 출발인지 문장 구조에 달려 보수적으로 둔다)."""
    sents = [x for x in re.split(r"(?<=[.?!。])\s+", text.strip()) if x]
    for i, sent in enumerate(sents):
        if i and OTHER_CUE.search(sent):
            return " ".join(sents[:i] + sents[i + 1:]), sent
    return text, None


def companion(drv, clause: str | None, start: str, as_of: str | None = None, cat: Catalog | None = None) -> dict | None:
    """두 번째 사고를 가리킨 문장(split_other) → 그 사고 하나. 없거나 하나로 정해지지 않으면 None.

    문장 안의 노선 이름(운영기관이 둘인 이름도 받음), 장소, 기관, 사고 종류와 때 말("같은 해", "몇 년 전", "비슷한 시기",
    "2016년")로 찾는다. 노선·장소·기관 중 하나는 맞아야 한다. 출발 사고는 뺀다. 점수가 가장 높은 사고가 하나일 때만 낸다.
    """
    if not clause:
        return None
    with drv.session() as s:
        st = s.run("MATCH (i:Incident {incident_id: $id}) RETURN i.accident_date AS d", id=start).single()
        if not st or not st["d"]:
            return None
        names = [r["n"] for r in s.run("MATCH (l:Line) RETURN DISTINCT l.name AS n") if r["n"] and len(r["n"]) >= 3 and r["n"] in clause]
        names = [n for n in names if not any(n != m and n in m for m in names)]
        lk = link(clause, cat, as_of) if cat else Linked()
        places, orgs, types = list(lk.places), lk.orgs, lk.accident_types
        if SAME_SPOT.search(clause) and not (names or places):
            sp = s.run("""MATCH (i:Incident {incident_id: $id}) OPTIONAL MATCH (i)-[:ON_LINE]->(l:Line)
                          OPTIONAL MATCH (i)-[:AT]->(p:Place)
                          RETURN collect(DISTINCT l.name) AS l, collect(DISTINCT p.name) AS p""", id=start).single()
            names, places = sp["l"], sp["p"]
        kinds = sorted(set(TRAIN.findall(clause)))
        if not (names or places or orgs):
            return None
        sy = int(st["d"][:4])
        years = [int(y) for y in YEAR.findall(clause)]
        lo, hi, before = None, None, bool(BEFORE.search(clause))
        if years:
            lo, hi = min(years), max(years)
        elif SAME_YEAR.search(clause):
            lo = hi = sy
        elif NEAR.search(clause):
            lo, hi = sy - 1, sy + 1
        rows = s.run("""
            MATCH (i:Incident) WHERE i.incident_id <> $start AND ($as_of IS NULL OR i.first_published <= $as_of)
              AND ($lo IS NULL OR toInteger(left(i.accident_date, 4)) >= $lo) AND ($hi IS NULL OR toInteger(left(i.accident_date, 4)) <= $hi)
              AND (NOT $before OR i.accident_date < $sd)
            OPTIONAL MATCH (i)-[:ON_LINE]->(l:Line) WHERE l.name IN $names
            OPTIONAL MATCH (i)-[:AT]->(p:Place) WHERE p.name IN $places
            WITH i, count(DISTINCT l) > 0 AS line_hit, count(DISTINCT p) > 0 AS place_hit,
                 coalesce(any(o IN $orgs WHERE i.title STARTS WITH o), false) AS org_hit,
                 coalesce(any(t IN $types WHERE i.accident_type CONTAINS t), false) AS type_hit,
                 coalesce(any(k IN $kinds WHERE i.title CONTAINS k), false) AS kind_hit
            WHERE line_hit OR place_hit OR org_hit
            RETURN i.incident_id AS incident, i.title AS title, i.accident_date AS date,
                   2 * toInteger(line_hit) + 2 * toInteger(place_hit) + toInteger(org_hit) + toInteger(type_hit)
                   + toInteger(kind_hit) AS score
            ORDER BY score DESC, date""", start=start, as_of=as_of, names=names, places=places, orgs=orgs, types=types, kinds=kinds,
                     lo=lo, hi=hi, before=before, sd=st["d"]).data()
    if not rows or (len(rows) > 1 and rows[1]["score"] == rows[0]["score"]):
        return None
    return rows[0]
