"""엔티티 해소(장소·노선·운영기관): 사고 제목에서 운영기관, 노선, 장소를 규칙으로 정리한다. LLM을 쓰지 않는다.

- 운영기관: 제목 첫머리의 기관 이름을 orgs.normalize로 지금 이름에 모은다. 첫머리가 노선 이름이거나("중앙선 원덕역…")
  "서울 7호선"처럼 지역만 있으면 노선으로 정한다.
- 노선: 운영기관이 다르면 이름이 같아도 다른 노선이다(서울 1호선과 부산 1호선). "제2호선", "서울3호선",
  "부산교통공사1호선"은 "2호선", "3호선", "1호선"으로 모은다. 노선 ID는 "운영기관 노선명"이다.
- 장소: 제목의 역·기지·신호소·건널목·터널. 구간 앞쪽 역("북영천-화산역")은 "역"을 붙여 더한다. 노선 이름은 장소에서 뺀다. 같은 역을 여러 기관이 쓰면(신도림역) 장소는
  하나이고, 사고마다 어느 기관 노선에서 났는지가 다르다.

실행 (저장소 루트): cd backend && uv run python -m app.graph.places   → data/reference/place_table.csv
"""
from __future__ import annotations

import csv
import re
import sys
from collections import defaultdict

from ..ingest.config import ROOT
from . import orgs

INCIDENTS = ROOT / "data/reference/incident_table.csv"
PLACE_TABLE = ROOT / "data/reference/place_table.csv"

# 제목 첫머리가 기관 이름이 아닐 때. (첫머리 패턴, 운영기관)
PREFIX_RULES = [
    (r"^서울시?메트로\s*9\s*호선|^서울9호선", "서울시메트로9호선"),
    (r"^서울\s*[1-8]\s*호선|^서울$", "서울교통공사"),
    (r"^(한국철도공사|철도공사)", "한국철도공사"),
    (r"^부산교통공사", "부산교통공사"),
    (r"^(코레일)?공항철도", "공항철도"),
    (r"^\(주\)에스알|^에스알", "에스알"),
    (r"^한국중부발전", "한국중부발전"),
]
# 국가철도(일반·고속선)는 한국철도공사가 운영한다. 첫머리가 노선 이름인 제목에 쓴다.
KORAIL_LINE = re.compile(r"^[가-힣]+(선|고속선)$")
STATION_KIND = [("기지", "차량기지"), ("신호소", "신호소"), ("건널목", "건널목"), ("터널", "터널"), ("역", "역")]


def operator(title: str) -> str | None:
    words = [w for w in title.split() if w != "분석"]
    head = words[0] if words else ""
    for pat, org in PREFIX_RULES:
        if re.search(pat, head):
            return org
    canon, _ = orgs.normalize(head)
    if canon != head or re.search(r"공사|공단|\(주\)|메트로", head):
        return canon
    if KORAIL_LINE.match(head):
        return "한국철도공사"
    return None


def line_name(line: str | None) -> str | None:
    if not line or not line.endswith("선") or line.endswith("탈선"):
        return None
    m = re.search(r"(\d+)\s*호선$", line)
    return f"{m.group(1)}호선" if m else line


RANGE = re.compile(r"([가-힣]{2,})\s*[~～∼\-–]\s*[가-힣]+역")


def range_starts(title: str) -> set[str]:
    """구간 앞쪽 역. "북영천-화산역 사이", "범계～금정역간"처럼 앞 역에는 "역"을 붙이지 않고 쓴다."""
    out = set()
    for m in RANGE.finditer(re.sub(r"\([^)]*\)", " ", title)):
        w = m.group(1)
        if not w.endswith(("역", "선", "기지")) and not re.search(r"(공사|공단|사고|열차)$", w):
            out.add(w + "역")
    return out


def kind(place: str) -> str:
    return next((k for suf, k in STATION_KIND if place.endswith(suf)), "기타")


def build(rows: list[dict] | None = None):
    """사고 표에서 (사고별 정리, 장소 표, 노선 표)를 만든다."""
    from .meta import places as title_places
    rows = rows or list(csv.DictReader(open(INCIDENTS, encoding="utf-8-sig")))
    per_incident, place_rows, line_rows = [], defaultdict(lambda: {"incidents": [], "operators": set(), "lines": set()}), {}
    for r in rows:
        op = operator(r["title"])
        ln = line_name(r["line"])
        found = title_places(r["title"]) | range_starts(r["title"])
        lines_in_title = {line_name(p) for p in found if p.endswith("선")} - {None}
        if not ln and len(lines_in_title) == 1:
            ln = next(iter(lines_in_title))
        stations = sorted(p for p in found if not p.endswith("선"))
        line_id = f"{op} {ln}" if op and ln else None
        per_incident.append({"incident_id": r["incident_id"], "operator": op, "line_id": line_id, "places": stations})
        if line_id:
            line_rows[line_id] = {"line_id": line_id, "name": ln, "operator": op}
        for p in stations:
            d = place_rows[p]
            d["incidents"].append(r["incident_id"])
            if op:
                d["operators"].add(op)
            if line_id:
                d["lines"].add(line_id)
    places = [{"place": p, "kind": kind(p), "operators": sorted(d["operators"]), "lines": sorted(d["lines"]),
               "incidents": d["incidents"]} for p, d in sorted(place_rows.items())]
    return per_incident, places, sorted(line_rows.values(), key=lambda x: x["line_id"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    per_incident, places, lines = build()
    with open(PLACE_TABLE, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["place", "kind", "operators", "lines", "incidents"])
        for p in places:
            w.writerow([p["place"], p["kind"], ";".join(p["operators"]), ";".join(p["lines"]), ";".join(p["incidents"])])
    no_op = [x["incident_id"] for x in per_incident if not x["operator"]]
    no_line = [x["incident_id"] for x in per_incident if not x["line_id"]]
    print(f"장소 {len(places)} · 노선 {len(lines)} · 운영기관 없음 {no_op} · 노선 없음 {no_line}")


if __name__ == "__main__":
    main()
