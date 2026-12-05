"""v1 조직 정보(업무분장표, 비상연락망, 인사발령)를 규칙으로 읽어 관리 단위·담당자·관할 장소로 만든다.

문서 양식은 세 가지 표다. 문서마다 흠(기관 약칭·옛 이름, 역 이름에서 "역" 빼기, 사업소 줄임, 연락망에서 일부 단위
빠짐)이 있어 이름을 다음 순서로 맞춘다. 생성 설정(정답)은 읽지 않는다.

- 기관: 머리줄의 기관 표기를 지금 이름으로(코레일 → 한국철도공사, 서울메트로 → 서울교통공사 등).
- 본부: 머리줄에서 기관 표기와 "비상연락망"을 뺀 나머지.
- 관리 단위: 업무분장표의 부서 이름이 기준이다. 다른 문서의 부서 이름은 같은 본부 안에서 그대로 → "역"을 붙여서
  → 앞부분이 같은 것(시설사 → 시설사업소) 순으로 맞춘다. 발령 부서 앞의 본부 이름은 뗀다.
- 장소: 그래프의 Place 이름과 그대로 → "역"을 붙여서 맞춘다. 맞지 않으면 버리고 기록한다.
- 역할: 업무분장표의 책임자 직위와 같으면 책임자(head), 담당자 직위와 같으면 담당자(staff).

같은 단위·역할에 날짜가 다른 기록이 여럿이면 기준일까지의 가장 늦은 기록이 그날의 담당이다(temporal.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .docs import SynDoc

ORG_ALIAS: list[tuple[str, str]] = [
    ("공항철도", r"코레일공항철도|공항철도|공철"),
    ("한국철도공사", r"한국철도공사|코레일"),
    ("서울교통공사", r"서울교통공사|서울교통|서울메트로"),
    ("부산교통공사", r"부산교통공사|부산교통"),
    ("서울시메트로9호선", r"서울시메트로\s*9호선|메트로9"),
    ("에스알", r"에스알|SR"),
    ("한국중부발전", r"한국중부발전|중부발전"),
]
EMAIL = re.compile(r"[\w.]+@[\w.]+\.example")
PHONE = re.compile(r"0\d{1,2}-0\d{3}-\d{4}")


@dataclass
class Unit:
    org: str
    hq: str
    name: str
    covers: list[str] = field(default_factory=list)       # 그래프 Place 이름
    covers_raw: list[str] = field(default_factory=list)
    head_title: str | None = None
    staff_title: str | None = None

    @property
    def key(self) -> str:
        return f"{self.org}|{self.hq}|{self.name}"


@dataclass
class Assignment:
    unit_key: str
    role: str            # head, staff
    title: str
    name: str
    org: str
    date: str
    doc_id: str
    chunk_id: str | None
    office: str | None = None
    mobile: str | None = None
    email: str | None = None


def header(doc: SynDoc) -> tuple[str | None, str]:
    """(기관, 본부). 머리줄은 합성 표시 다음 첫 줄."""
    line = next((ln.strip().strip("*").strip() for ln in doc.text.splitlines()[1:] if ln.strip()), "")
    line = re.sub(r"\s*비상연락망.*$", "", line)
    line = re.sub(r"\s*문서번호.*$", "", line).strip()
    for org, pat in ORG_ALIAS:
        m = re.match(rf"\s*({pat})\s*", line)
        if m:
            return org, re.sub(r"\s+", " ", line[m.end():]).strip()
    return None, line


def table(text: str) -> list[dict]:
    rows = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 2:
        return []
    cells = lambda r: [c.strip() for c in r.strip("|").split("|")]
    head = cells(rows[0])
    return [dict(zip(head, cells(r))) for r in rows[1:] if not re.fullmatch(r"\|[\s:\-|]+\|", r)]


def _title_name(s: str) -> tuple[str, str]:
    parts = s.split()
    return (" ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else ("", s)


def resolve_place(raw: str, places: set[str]) -> str | None:
    raw = raw.strip()
    for c in (raw, raw + "역"):
        if c in places:
            return c
    return None


def unit_name(raw: str) -> str:
    """부서 이름의 줄임을 풀어 한 이름으로 모은다(업무분장표에도 줄임이 있다): 시설사 → 시설사업소, 안전팀 → 안전관리팀."""
    s = re.sub(r"\s+", " ", raw.strip())
    s = re.sub(r"(시설|전기|차량)사(?!업소)", r"\1사업소", s)
    s = re.sub(r"^안전(팀|관리)$", "안전관리팀", s)
    return s


OUTSIDE = re.compile(r"(본부|사)\s*(밖|외)$")   # 다른 본부로 나간 사람의 행. 이 본부의 배치가 아니다


def resolve_unit(raw: str, hq: str, units: dict[str, Unit]) -> list[Unit]:
    """맞는 단위 목록. 하나면 확정, 여럿이면 모호(시설사 → 시설사업소 제1·제2), 없으면 못 맞춤."""
    name = raw.strip()
    for tok in hq.split():
        name = re.sub(rf"^{re.escape(tok)}\s*", "", name)
    name = unit_name(name)
    pool = list(units.values())
    first: list[Unit] = []
    for cond in (lambda u: u.name == name, lambda u: u.name == name + "역",
                 lambda u: len(name) >= 2 and u.name.startswith(name),
                 lambda u: len(u.name) >= 2 and name.startswith(u.name)):
        hit = [u for u in pool if cond(u)]
        if len(hit) == 1:
            return hit
        first = first or hit
    return first


def by_predecessor(cands: list[Unit], text: str, title: str, date: str, asg: list[Assignment]) -> Unit | None:
    """모호할 때: 본문이 "전임 ○○"로 적은 사람이 그날 그 직위로 있던 단위를 고른다."""
    hits = []
    for u in cands:
        xs = [a for a in asg if a.unit_key == u.key and a.title == title and a.date <= date]
        if xs and f"전임" in text and max(xs, key=lambda a: a.date).name in text:
            hits.append(u)
    return hits[0] if len(hits) == 1 else None


def _chunk_of(doc: SynDoc, needle: str) -> str | None:
    return next((c["chunk_id"] for c in doc.chunks if needle in c["text"]), None)


def _role(unit: Unit, title: str) -> str:
    if title == unit.head_title:
        return "head"
    if title == unit.staff_title:
        return "staff"
    return "head" if re.search(r"(팀장|소장|역장|본부장|처장)$", title) else "staff"


def build(docs: list[SynDoc], places: set[str]) -> tuple[dict[str, Unit], list[Assignment], list[str]]:
    """v1 문서 → (단위, 배치 기록, 못 맞춘 것 기록)."""
    units: dict[str, dict[str, Unit]] = {}     # 본부 키 → 단위 이름 → Unit
    out: list[Assignment] = []
    issues: list[str] = []
    order = {"duty": 0, "contact": 1, "order": 2}
    for doc in sorted(docs, key=lambda d: (order.get(d.kind, 9), d.date or "")):
        org, hq = header(doc)
        if not org:
            issues.append(f"{doc.file}: 기관을 못 읽음 '{hq}'")
            continue
        hk = f"{org}|{re.sub(r'[\s]|팀$', '', hq)}"
        pool = units.setdefault(hk, {})
        rows = table(doc.text)
        if doc.kind == "duty":
            for r in rows:
                name = unit_name(r.get("부서") or r.get("소속") or "")
                u = Unit(org, hq, name)
                cover = next((v for k, v in r.items() if k.startswith("관할")), "")
                for p in [x for x in re.split(r"[,·、]\s*", cover) if x.strip()]:
                    hit = resolve_place(p, places)
                    (u.covers.append(hit) if hit else issues.append(f"{doc.file}: 장소 '{p}' 못 맞춤"))
                    u.covers_raw.append(p.strip())
                for col, role in (("책임자", "head"), ("담당자", "staff")):
                    if r.get(col):
                        t, n = _title_name(r[col])
                        setattr(u, f"{role}_title", t)
                        out.append(Assignment(u.key, role, t, n, org, doc.date, doc.doc_id, _chunk_of(doc, n)))
                pool[name] = u
        elif doc.kind in ("contact", "order"):
            for r in rows:
                raw = r.get("부서") or r.get("발령 부서") or ""
                if OUTSIDE.search(raw.strip()):
                    continue
                t, n = r.get("직위", ""), r.get("성명", "")
                cands = resolve_unit(raw, hq, pool)
                u = cands[0] if len(cands) == 1 else by_predecessor(cands, doc.text, t, doc.date, out)
                if not u:
                    what = "모호" if cands else "못 맞춤"
                    issues.append(f"{doc.file}: 부서 '{raw}' {what}" + (f" ({', '.join(c.name for c in cands)})" if cands else ""))
                    continue
                note = " ".join(r.values())
                ph = PHONE.findall(note)
                mail = EMAIL.search(note)
                out.append(Assignment(u.key, _role(u, t), t, n, org, doc.date, doc.doc_id, _chunk_of(doc, n),
                                      office=ph[0] if ph else None,
                                      mobile=next((p for p in ph if p.startswith("010")), None),
                                      email=mail.group(0) if mail else None))
        else:
            issues.append(f"{doc.file}: 문서 종류를 모름")
    flat = {u.key: u for pool in units.values() for u in pool.values()}
    return flat, out, issues
