"""엔티티 해소(사고): 보고서 158건에 날짜·종류·장소를 붙이고 같은 사고의 보고서를 하나로 묶는다. LLM을 쓰지 않는다.

- 공개일: 공식 게시판 등록일(board_registered.csv). 2007~2010년 보고서는 2011-01-07에 한꺼번에 등록돼 실제 공개일이
  아니므로 published_basis에 표시한다.
- 발생일: 보고서 앞부분의 "YYYY년 M월 D일(요일) HH시" 형태(발생 일시)를 먼저 쓰고, 표지 사고명 뒤 괄호 날짜, 그다음 앞부분의 첫 한글 날짜를 쓴다. 파일 이름의 날짜는 공개일인 경우가 있어
  (율촌역 중간보고서 _170501) 마지막에만 쓴다. 어디서 왔는지 accident_date_source에 남긴다.
- 같은 사고: 발생일이 같고 제목의 장소(역·선 이름)가 하나 이상 겹치면 같은 사고다. 날짜가 다르면 장소가 같아도
  다른 사고다(같은 역의 다른 날 사고를 합치지 않는다). 사고 ID는 묶인 보고서 중 가장 작은 게시물 번호에서 만든다.
  보고서가 나중에 추가돼도 먼저 있던 보고서의 사고 ID가 바뀌지 않는다.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from dataclasses import asdict, dataclass, field

from ..ingest.config import ROOT

META = ROOT / "data/reference/report_metadata.csv"
BOARD = ROOT / "data/reference/board_registered.csv"
BULK_REGISTERED = "2011-01-07"


def published_dates() -> dict[str, str]:
    """게시물 번호 → 공개일(게시판 등록일). 그래프의 Report.published_date와 같은 출처다. 158건 모두 날짜가 있다.

    report_metadata.csv의 published_date는 58건이 비어 있고 43건이 게시판과 달라 기준일 판단에 쓰지 않는다.
    """
    with open(BOARD, encoding="utf-8") as f:
        return {r["board_id"]: r["board_registered_date"]
                for r in csv.DictReader(l for l in f if not l.startswith("#"))}

WEEKDAY_TIME = re.compile(
    r"(\d{4})\s*[년.]\s*(\d{1,2})\s*[월.]\s*(\d{1,2})\s*일?\s*\.?\s*[(（]\s*[월화수목금토일]\s*(?:요일)?\s*[)）]\s*,?\s*"
    r"(?:\d{1,2}\s*[시:]|오전|오후|새벽)")
TITLE_DATE = re.compile(r"사고\s*[(（]\s*'?(\d{2,4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})\s*\.?\s*[)）]")
KO_DATE = re.compile(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일")
PLACE = re.compile(r"[가-힣A-Za-z0-9]+(?:역|선|기지|신호소|건널목|조차장|터널)")
LINE = re.compile(r"([가-힣A-Za-z0-9]+?(?:선|호선))(?:\s|\(|$)")
GENERIC = {"구내", "사이", "열차", "본선", "상선", "하선", "인입선", "측선", "전용선"}


def _iso(y: str, m: str, d: str) -> str | None:
    try:
        return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


def places(title: str) -> set[str]:
    """제목의 장소 이름. "도담역", "중앙선"처럼 끝말이 붙은 단어만. "상계역구내"는 "상계역"으로 자른다."""
    t = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", title)
    out = set()
    for w in re.split(r"[\s~～∼\-–·,_]+", t):
        w = re.sub(r"(구내|사이|간|부근|에서)$", "", w)
        if PLACE.fullmatch(w) and w not in GENERIC and len(w) >= 3 and not w.endswith(("탈선", "노선")):
            out.add(w)
    return out


def accident_date_from_text(text: str, before: str | None) -> tuple[str | None, str]:
    """보고서 앞부분에서 발생일을 찾는다. before(공개일)보다 앞선 날짜만 인정한다."""
    def ok(d: str | None) -> bool:
        return bool(d) and (before is None or d < before)
    for m in WEEKDAY_TIME.finditer(text):
        if ok(d := _iso(*m.groups()[:3])):
            return d, "본문 발생 일시"
    for m in TITLE_DATE.finditer(text):
        y = m.group(1) if len(m.group(1)) == 4 else "20" + m.group(1)
        if ok(d := _iso(y, m.group(2), m.group(3))):
            return d, "표지 사고명 괄호 날짜"
    for m in KO_DATE.finditer(text):
        if ok(d := _iso(*m.groups())):
            return d, "본문 첫 한글 날짜"
    return None, ""


@dataclass
class ReportMeta:
    board_id: str
    title: str
    report_kind: str            # 중간 / 최종
    report_no: str | None
    published_date: str
    published_basis: str        # 게시판 등록일 / 일괄 등록일(실제 공개일 아님)
    accident_date: str | None
    accident_date_source: str
    accident_type: str | None
    freight: bool
    line: str | None
    places: list[str] = field(default_factory=list)
    incident_id: str = ""


@dataclass
class Incident:
    incident_id: str
    accident_date: str | None
    accident_type: str | None
    freight: bool
    line: str | None
    places: list[str]
    title: str                  # 대표 제목(최종보고서가 있으면 그 제목)
    report_ids: list[str]
    has_final: bool
    first_published: str        # 처음 보고서가 공개된 날


def group_reports(reports: list[ReportMeta]) -> list[list[ReportMeta]]:
    """같은 사고 묶기: 발생일이 같고 장소가 겹치면 하나로. 최종보고서는 사고마다 하나라서, 최종보고서가 이미 든 묶음에는
    다른 최종보고서를 넣지 않는다(같은 날 같은 역의 별개 사고 대비. 2026-12-06 자료에는 없음).

    장소를 못 뽑은 보고서는 어느 묶음에도 들지 않고 따로 남는다(자료에 없음. 생기면 같은 사고가 두 번 세어진다).
    """
    groups: list[list[ReportMeta]] = []
    for r in sorted(reports, key=lambda r: r.board_id):
        home = next((g for g in groups if r.accident_date and g[0].accident_date == r.accident_date
                     and any(set(r.places) & set(x.places) for x in g)
                     and not (r.report_kind == "최종" and any(x.report_kind == "최종" for x in g))), None)
        (home.append(r) if home else groups.append([r]))
    return groups


def mismatches(groups: list[list[ReportMeta]]) -> list[str]:
    """한 사고로 묶인 보고서끼리 사고 종류·화물 여부·노선이 다르면 알린다. 사고 노드는 최종보고서 값을 쓰므로, 다르면
    중간보고서만 공개된 기준일에 최종보고서의 속성이 보인다(검사 1번). 2026-12-06 자료 16쌍에는 없다."""
    out = []
    for g in groups:
        for attr in ("accident_type", "freight", "line"):
            vals = {getattr(r, attr) for r in g}
            if len(vals) > 1:
                out.append(f"{'·'.join(r.board_id for r in g)}의 {attr}가 다르다: {sorted(map(str, vals))}")
    return out


def build(front_text: dict[str, str], titles: dict[str, str]) -> tuple[list[ReportMeta], list[Incident]]:
    """front_text: 게시물별 앞부분 본문(첫 청크 몇 개). titles: 그래프의 보고서 제목."""
    meta = {r["board_id"]: r for r in csv.DictReader(open(META, encoding="utf-8-sig"))}
    board = {r["board_id"]: r["board_registered_date"] for r in
             csv.DictReader(l for l in open(BOARD, encoding="utf-8") if not l.startswith("#"))}
    reports = []
    for b, m in sorted(meta.items()):
        pub = board[b]
        bulk = pub == BULK_REGISTERED and (m["report_no"] or "2010")[:4] < "2011"
        acc, src = accident_date_from_text(front_text.get(b, ""), pub)
        if not acc and m["accident_date"] and m["accident_date"] < pub:
            acc, src = m["accident_date"], "표지 정보 표"
        title = m["filename"]
        line = next((lm for s in (titles.get(b) or "", title)
                     if (lm := LINE.search(re.sub(r"^\S*\d{6,}\S*\s*|\([^)]*\)", " ", s)))), None)
        reports.append(ReportMeta(
            board_id=b, title=titles.get(b) or title, report_kind=m["report_kind"], report_no=m["report_no"] or None,
            published_date=pub, published_basis="일괄 등록일(실제 공개일 아님)" if bulk else "게시판 등록일",
            accident_date=acc, accident_date_source=src, accident_type=m["accident_type"] or None,
            freight=m["freight"] == "True", line=line.group(1) if line else None,
            places=sorted(places(title) | places(titles.get(b, "")))))

    groups = group_reports(reports)
    for w in mismatches(groups):
        print(f"경고(사고 묶기): {w}")
    incidents = []
    for g in groups:
        iid = f"I{g[0].board_id}"
        for r in g:
            r.incident_id = iid
        rep = next((r for r in g if r.report_kind == "최종"), g[0])
        incidents.append(Incident(
            incident_id=iid, accident_date=g[0].accident_date, accident_type=rep.accident_type,
            freight=any(r.freight for r in g), line=rep.line, places=sorted({p for r in g for p in r.places}),
            title=rep.title, report_ids=[r.board_id for r in g], has_final=any(r.report_kind == "최종" for r in g),
            first_published=min(r.published_date for r in g)))
    return reports, incidents


def to_rows(items) -> list[dict]:
    return [asdict(x) for x in items]
