"""4. 구조화: Docling 결과에서 절 트리·본문 블록·쪽 정보·보고서 메타데이터를 만든다.

Docling은 제목 계층을 주지 않고(모두 같은 수준), 번호 제목을 놓치거나(본문·목록 항목으로 분류) 본문에 인용된
다른 문서의 조항 번호를 제목으로 잡기도 한다. 그래서 번호 체계(1. / 1.2 / 1.2.3)로 트리를 다시 만든다.

- 제목 후보: Docling `section_header`, 그리고 번호로 시작하는 짧은 본문·목록 항목(마침표로 끝나는 문장은 제외).
- 번호 연속성: 앞 제목의 하위(…1), 같은 수준 다음 번호, 상위 수준 다음 번호만 이어진다(누락 1개까지 허용).
- 후보를 앞에서부터 하나씩 받지 않고, 문서 전체에서 가장 길게 이어지는 번호 사슬을 고른다(Docling 제목은
  가중치 2, 본문·목록 항목은 1). 하나씩 받으면 본문에 인용된 문서의 번호(269328 69쪽 `3. 과업의 특별지침`)가
  우연히 이어질 때 그 뒤의 진짜 제목(2.1.8 … 3. 결론, 4. 안전권고)이 전부 거부된다(structure-v1의 오류).
  사슬에 들지 못한 후보는 본문으로 남긴다(예: 2.2.2.1 다음의 `12.8 철도차량 제작감독`은 인용된 기준 조항).
  단, Docling 제목이면서 번호가 바로 이어지는 후보는 건너뛰지 않는다(부록 번호로 새는 것을 막는다).
- 번호 제목이 나온 뒤의 `[붙임]`·`[붙임2] …`·`부록` 표지는 부록 절(kind=appendix)을 연다. 부록은 번호를 새로
  매기므로 그 뒤의 번호는 본문 사슬 후보에서 빼고 본문으로 둔다. 표지 없이 붙은 부록은 가려내지 못한다.
- 첫 번호 제목 앞의 번호 없는 제목은 앞부분 절(표지·차례·제목·개요)이 된다. 그 뒤의 번호 없는 제목
  (`(2) …` 같은 괄호 소제목 포함)은 본문으로 남긴다.
- 쪽번호(바닥글)가 있는 마지막 쪽 뒤는 뒤표지로 따로 묶는다. 부록 안에서는 문서의 마지막 쪽만 뒤표지로 본다.

structure-v3에서 더한 것 (원본 158건 처리 품질 기록에서 권고 절을 놓친 23건):
- 로마 숫자 장(2007~2009년 양식 `Ⅰ. 개요 … Ⅴ 안전권고`): Ⅰ부터 이어지는 로마 숫자 제목이 3개 이상이면 그것을
  최상위 장으로 삼고, 장마다 다시 1부터 매기는 번호 사슬을 장별로 따로 고른다. `Ⅵ. 부록` 같은 장은 부록을 연다.
- 숫자만 있는 장 제목(230392 `2`, `3.`): Docling 제목이면 번호 후보로 받는다. 제목 글자는 "(제목 없음)"으로 두고,
  최상위 장이면 사고조사 보고서의 표준 장 순서(1 사실정보, 2 분석, 3 결론, 4 안전권고)로 절 종류를 정한다.
- 번호 안의 공백(154302 `1 . 사고개요`, `4. 1 운전구간`)을 허용한다.
- 본문에 인용된 번호 목록(219349 32쪽 `1. 형상관찰 … 4. Report`): 이미 `1.`이 나온 뒤 다시 `1.`부터 시작하는
  후보 묶음은 Docling 제목이어도 건너뛸 수 있게 한다. 그러지 않으면 그 뒤의 진짜 `3. 결론`·`4. 안전권고`가 거부된다.
- 제목 앞에 붙은 절 이름(`사실정보 한국철도공사 …`)을 뗀다.

structure-v4에서 더한 것 (v3 뒤에 남은 3건):
- 번호와 제목이 같은 줄에서 두 항목으로 쪼개진 제목(154298 `Ⅳ .` + `조사결론`, `2 .` + `피해 사항`)을 합친다.
- 본문에 인용된 상위 번호 제목(225623 13쪽 `2.안전관리조직`, 27쪽 `4.운행선 인접공사 안전관리 계획`)은 건너뛸 수
  있게 한다. 그 제목을 잇는 Docling 제목이 나오기 전에 앞 제목을 더 깊은 수준으로 잇는 Docling 제목(1.6 → 1.7)이
  나오면 인용으로 본다. 진짜 본문 끝(3.2 → 4 → 4.1 → 부록 3.1.1)은 4.1이 먼저 4를 이으므로 그대로 막는다.
- 제목 글자가 원문 텍스트에 없는 최상위 장(230392 `2`, `3.`: 차례에도 없음)은 표준 장 이름(분석, 결론)으로 채운다.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from docling_core.types.doc import (ContentLayer, DocItemLabel, DoclingDocument, ListItem, PictureItem,
                                    TableItem, TextItem)

VERSION = "structure-v5"   # v5(2026-12-08): 긴 줄표 쪽번호(– 35 –), 뒤표지 문구로 마지막 쪽 판정

NUMBERED = re.compile(r"^\s*(\d{1,2}(?:\s*\.\s*\d{1,2})*)\s*\.?\s*(?=\D)(.*)$")  # 1 . 사고개요, 4. 1 운전구간
FOOTNOTE_REF = re.compile(r"(?<=[가-힣A-Za-z)])\d{1,2}\)")  # 제목에 붙은 각주 번호: 가드암9) → 가드암
PRINTED_PAGE = re.compile(r"^\s*[-–—]\s*(\d+)\s*[-–—]\s*$")   # v5: 긴 줄표('– 35 –')도 쪽번호다(229654는 대부분 긴 줄표)
# 뒤표지 문구. 쪽번호가 찍힌 뒤표지(9d36a28…의 '- 50 –')도 마지막 쪽이 이 문구면 뒤표지로 본다(v5)
BACK_COVER = re.compile(r"정보의 공개금지|araib\.go\.kr|w w w\.araib")
REPORT_NO = re.compile(r"ARAIB\s*/\s*R?\s*'?\s*(\d{2,4})\s*[-–]\s*(\d{1,3})", re.I)
CAPTION_NO = re.compile(r"^\s*[\[<〈]\s*(그림|사진|표)\s*\d")
UNIT_NOTE = re.compile(r"단위\s*[:：]")
ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ"
ROMAN_HEADING = re.compile(r"^\s*([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])\s*\.?\s*([가-힣].{0,30})$")
BARE_NUMBER = re.compile(r"^\s*(\d{1,2})\s*\.?\s*$")
BARE_ROMAN = re.compile(r"^\s*[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\s*\.?\s*$")
SPLIT_TITLE = re.compile(r"^[가-힣][가-힣\s]{0,20}$")
TITLE_PREFIX = re.compile(r"^(사실\s*정보|개\s*요)\s+")
UNTITLED = "(제목 없음)"
STANDARD_CHAPTERS = {1: "사실정보", 2: "분석", 3: "결론", 4: "안전권고"}  # 사고조사 보고서의 표준 장 순서
APPENDIX = re.compile(r"^\s*(\[\s*(붙\s*임|부\s*록)\s*\d*\s*\]|(붙\s*임|부\s*록)\s*\d*\s*$)")
MAX_HEADING_CHARS = 45

KIND_BY_TITLE = [("개요", "overview"), ("제목", "overview"), ("사실", "facts"), ("분석", "analysis"),
                 ("결론", "conclusion"), ("권고", "recommendation"), ("붙임", "appendix"),
                 ("부록", "appendix")]


@dataclass
class Section:
    section_id: str
    order: int
    number: str | None
    heading: str
    level: int
    path: str
    kind: str
    parent: str | None
    page: int
    toc: bool = False  # 차례. 청크를 만들지 않는다


@dataclass
class Block:
    kind: str  # text | table | figure | footnote
    text: str
    page: int
    section_id: str
    label: str
    page_end: int | None = None


@dataclass
class Structured:
    title: str
    report_no_raw: str | None
    report_no: str | None
    page_headers: dict[int, list[str]]
    printed_pages: dict[int, str]
    sections: list[Section]
    blocks: list[Block]
    notes: list[str] = field(default_factory=list)
    version: str = VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def _kind(title: str) -> str:
    t = re.sub(r"\s", "", title)
    return next((k for key, k in KIND_BY_TITLE if key in t), "other")


def _clean_heading(text: str) -> str:
    text = re.sub(r"\s+", " ", FOOTNOTE_REF.sub("", text)).strip()
    if len(text) > 2 and all(len(t) == 1 for t in text.split(" ")):  # 자간을 벌린 제목: 차 례 → 차례
        text = text.replace(" ", "")
    return text


def normalize_report_no(raw: str | None) -> str | None:
    m = REPORT_NO.search(raw or "")
    if not m:
        return None
    year = int(m.group(1))
    year = year + 2000 if year < 100 else year
    return f"ARAIB/R {year}-{int(m.group(2))}"


def _raw_text(item: TextItem) -> str:
    """목록 항목은 Docling이 번호(marker)를 떼어 text에 둔다. 번호가 있는 원문(orig)을 쓴다."""
    if isinstance(item, ListItem) and item.orig and item.marker and item.orig.lstrip().startswith(item.marker):
        return item.orig.strip()
    return item.text.strip()


def _accept(number: tuple[int, ...], current: tuple[int, ...]) -> bool:
    """번호가 현재 위치에서 이어질 수 있는가. 누락된 제목 1개까지 허용한다."""
    if not current:
        return len(number) == 1 and number[0] in (1, 2)
    for depth in range(len(current) + 1, 0, -1):  # 하위 → 같은 수준 → 상위 순
        if len(number) != depth:
            continue
        prefix = current[:depth - 1]
        if number[:-1] != prefix:
            continue
        prev = current[depth - 1] if depth <= len(current) else 0
        if prev < number[-1] <= prev + 2:
            return True
    return False


def select_headings(cands: list[tuple[tuple[int, ...], bool]]) -> set[int]:
    """번호가 이어지는 가장 무거운 사슬을 고른다. cands: (번호, Docling 제목 여부). 고른 후보의 위치를 돌려준다.

    Docling이 제목으로 본 후보가 번호도 바로 이어지면 건너뛰지 않는다. 그러지 않으면 본문 끝(3.2 → 4 → 4.1)을
    건너뛰고 번호를 새로 매긴 부록(3.1.1 → … → 4 → 4.1)으로 이어지는 더 긴 사슬이 이긴다.
    """
    n = len(cands)
    # 이미 1.이 나온 뒤 다시 1.부터 이어지는 묶음은 본문에 인용된 번호 목록일 수 있다. Docling 제목이어도 약하게 본다
    weak = [False] * n
    seen_two, run_prev = False, None  # 2장 이상으로 진행한 뒤에만 의심한다(표지의 `1호선`을 1장으로 잡은 경우 제외)
    for i, (num, is_header) in enumerate(cands):
        if num == (1,) and seen_two:
            weak[i], run_prev = True, num
        elif run_prev is not None and _accept(num, run_prev):
            weak[i], run_prev = True, num
        else:
            run_prev = None
        seen_two = seen_two or (num[0] >= 2 and is_header and not weak[i])  # 개요의 `2 높은 습도…` 목록은 제외
    cands = [(num, is_header and not weak[i]) for i, (num, is_header) in enumerate(cands)]
    def quoted(j: int, k: int) -> bool:
        """k(j를 잇는 Docling 제목)가 본문에 인용된 번호인가: k를 잇는 Docling 제목보다 먼저, j를 k보다 깊은
        수준으로 잇는 Docling 제목이 나온다(225623: 1.6 → `2.안전관리조직` → 1.7)."""
        for m in range(k + 1, n):
            if not cands[m][1]:
                continue
            if _accept(cands[m][0], cands[k][0]):
                return False
            if len(cands[m][0]) > len(cands[k][0]) and _accept(cands[m][0], cands[j][0]):
                return True
        return False

    # limit[j]: j 다음에 올 수 있는 가장 먼 위치(바로 이어지는 첫 Docling 제목, 인용된 제목은 빼고)
    limit = [next((k for k in range(j + 1, n)
                   if cands[k][1] and _accept(cands[k][0], cands[j][0]) and not quoted(j, k)), n)
             for j in range(n)]
    best: list[float] = [0.0] * n
    prev: list[int | None] = [None] * n
    for i, (num, is_header) in enumerate(cands):
        w = 2.0 if is_header else 1.0
        if _accept(num, ()):
            best[i] = w
        for j in range(i):
            if best[j] and i <= limit[j] and best[j] + w > best[i] and _accept(num, cands[j][0]):
                best[i], prev[i] = best[j] + w, j
    if not n or not max(best):
        return set()
    i: int | None = max(range(n), key=lambda k: (best[k], -k))
    chosen = set()
    while i is not None:
        chosen.add(i)
        i = prev[i]
    return chosen


def _heading_candidate(item: TextItem, text: str) -> tuple[int, ...] | None:
    if item.label == DocItemLabel.SECTION_HEADER and (b := BARE_NUMBER.match(text)):
        return (int(b.group(1)),)  # 숫자만 있는 장 제목
    m = NUMBERED.match(text)
    if not m:
        return None
    title = m.group(2).strip()
    if not title or not re.match(r"[가-힣A-Za-z(]", title):
        return None
    if item.label != DocItemLabel.SECTION_HEADER:
        # 본문·목록 항목은 짧은 제목 꼴일 때만. 번호 붙은 문단(3.1.1 사고 열차는 …였다.)은 제외
        if len(text) > MAX_HEADING_CHARS or re.search(r"(다|것)\.?\s*$", title):
            return None
    return tuple(int(x) for x in re.findall(r"\d+", m.group(1)))


def structure(doc: DoclingDocument, sha256: str, fallback_title: str) -> Structured:
    notes: list[str] = []

    # 머리글·쪽번호(furniture)
    page_headers: dict[int, list[str]] = {}
    printed: dict[int, str] = {}
    for item, _ in doc.iterate_items(included_content_layers={ContentLayer.FURNITURE}):
        if not isinstance(item, TextItem) or not item.prov:
            continue
        page = item.prov[0].page_no
        if item.label == DocItemLabel.PAGE_HEADER:
            page_headers.setdefault(page, []).append(item.text.strip())
        elif item.label == DocItemLabel.PAGE_FOOTER and (m := PRINTED_PAGE.match(item.text)):
            printed[page] = m.group(1)
    last_numbered_page = max(printed) if printed else None
    last_page = max(doc.pages) if doc.pages else None
    back_page = last_page if last_page and any(
        isinstance(it, TextItem) and it.prov and it.prov[0].page_no == last_page and BACK_COVER.search(it.text)
        for it, _ in doc.iterate_items()) else None
    if back_page and last_numbered_page == back_page:   # 뒤표지에 찍힌 쪽번호는 본문의 마지막 쪽이 아니다
        last_numbered_page = max((p for p in printed if p < back_page), default=None)

    all_headers = [h for hs in page_headers.values() for h in hs]
    report_no_raw = next((h for h in all_headers if REPORT_NO.search(h)), None)
    long_headers = Counter(h for h in all_headers if len(h) >= 10 and not REPORT_NO.search(h))
    title = long_headers.most_common(1)[0][0] if long_headers else fallback_title
    title = TITLE_PREFIX.sub("", title)

    sections: list[Section] = []
    blocks: list[Block] = []
    by_number: dict[tuple[int, ...], Section] = {}
    body_started = False
    back_cover: Section | None = None

    def add_section(number: tuple[int, ...] | None, heading: str, page: int) -> Section:
        order = len(sections)
        if number:
            parent = by_number.get(number[:-1])
            level = len(number)
            if roman_mode:  # (장, 1, 2) → 장은 Ⅱ, 그 아래 번호는 장 안에서 다시 매긴 1.2
                num = ROMAN[number[0] - 1] if len(number) == 1 else ".".join(map(str, number[1:]))
                label = f"{num}.{heading}" if len(number) <= 2 else f"{num} {heading}"
            else:
                num = ".".join(map(str, number))
                label = f"{num} {heading}" if len(number) > 1 else f"{num}.{heading}"
        else:
            parent, level, num, label = None, 1, None, heading
        path = f"{parent.path} > {label}" if parent else label
        if parent and roman_mode and len(number or ()) == 2 and _kind(parent.heading) == "other" \
                and _kind(heading) != "other":
            kind = _kind(heading)  # Ⅲ. 본문 아래의 4. 안전권고: 장 이름이 종류를 알려 주지 않으면 제목으로
        elif parent:
            kind = parent.kind
        else:  # 앞부분 절은 제목 대신 그 쪽의 짧은 머리글(예: 제목, 개요)로도 판단한다
            topic = " ".join(h for h in page_headers.get(page, []) if len(h) < 10)
            kind = _kind(heading) if _kind(heading) != "other" else _kind(topic)
        sec = Section(section_id=f"{sha256}:{VERSION}:{order:04d}", order=order, number=num, heading=heading,
                      level=level, path=path, kind=kind, parent=parent.section_id if parent else None, page=page,
                      toc=re.sub(r"\s", "", heading) in ("차례", "목차"))
        sections.append(sec)
        if number:
            by_number[number] = sec
        return sec

    def skip(item, parent) -> bool:
        return (item.label == DocItemLabel.CAPTION and isinstance(parent, (TableItem, PictureItem))) \
                or isinstance(parent, PictureItem)

    # 번호만 있는 제목 바로 뒤, 같은 쪽 같은 줄의 짧은 한글 제목은 그 번호의 제목이다(154298 `Ⅳ .` + `조사결론`)
    merged: dict[str, str] = {}
    consumed: set[str] = set()
    texts = [it for it, _ in doc.iterate_items() if it.prov and isinstance(it, TextItem)]
    for a, b in zip(texts, texts[1:]):
        if a.label == b.label == DocItemLabel.SECTION_HEADER and a.prov[0].page_no == b.prov[0].page_no \
                and (BARE_ROMAN.match(a.text) or BARE_NUMBER.match(a.text)) and SPLIT_TITLE.match(b.text.strip()) \
                and abs(a.prov[0].bbox.t - b.prov[0].bbox.t) < 6:
            merged[a.self_ref] = f"{a.text.strip()} {b.text.strip()}"
            consumed.add(b.self_ref)

    def text_of(item: TextItem) -> str:
        return merged.get(item.self_ref) or _raw_text(item)

    # 0차: 로마 숫자 장(Ⅰ부터 1씩, 누락 1개 허용)이 3개 이상이면 장 단위 양식으로 본다
    roman: dict[str, tuple[int, str]] = {}  # self_ref → (장 번호, 제목)
    last = 0
    for item, _ in doc.iterate_items():
        if not item.prov or not isinstance(item, TextItem) or item.self_ref in consumed:
            continue
        if not (m := ROMAN_HEADING.match(text_of(item))):
            continue
        if (v := ROMAN.index(m.group(1)) + 1) == 1:  # 차례에 먼저 나온 장 목록은 본문의 Ⅰ에서 버린다
            roman, last = {}, 0
        if last < v <= last + 2:
            roman[item.self_ref], last = (v, _clean_heading(m.group(2))), v
    roman_mode = len(roman) >= 3
    if not roman_mode:
        roman = {}

    # 1차: 부록 표지를 찾고, 그 앞의 제목 후보에서 이어지는 사슬을 고른다(로마 숫자 양식은 장마다 따로)
    groups: dict[int, tuple[list[str], list[tuple[tuple[int, ...], bool]]]] = {}
    chapter = 0
    appendix_refs: set[str] = set()
    seen_heading = False
    for item, _ in doc.iterate_items():
        if not item.prov or not isinstance(item, TextItem) or item.self_ref in consumed:
            continue
        if skip(item, item.parent.resolve(doc) if item.parent else None):
            continue
        text = text_of(item)
        if item.self_ref in roman:
            chapter, title_r = roman[item.self_ref]
            seen_heading = True
            if _kind(title_r) == "appendix":
                appendix_refs.add(item.self_ref)
            if appendix_refs:
                continue
            continue
        if seen_heading and APPENDIX.match(text):
            appendix_refs.add(item.self_ref)
        if appendix_refs:
            continue
        if roman_mode and chapter == 0:
            continue  # 첫 장 앞(표지·차례)
        if number := _heading_candidate(item, text):
            refs, cands = groups.setdefault(chapter, ([], []))
            refs.append(item.self_ref)
            cands.append((number, item.label == DocItemLabel.SECTION_HEADER))
            seen_heading = True
    headings: dict[str, tuple[int, ...]] = {}
    for ch, (refs, cands) in groups.items():
        for i in select_headings(cands):
            headings[refs[i]] = ((ch,) if roman_mode else ()) + cands[i][0]

    cur_sec: Section | None = None
    in_appendix = False

    def add_block(kind: str, text: str, page: int, label: str) -> None:
        nonlocal back_cover, cur_sec
        if cur_sec is None:  # 첫 제목 앞의 글
            cur_sec = add_section(None, "표지", page)
        sec = cur_sec
        # 쪽번호 없는 부록 쪽이 이어질 수 있어, 부록 안에서는 마지막 쪽만 뒤표지로 본다
        if last_numbered_page and page > last_numbered_page and body_started \
                and (not in_appendix or page == last_page):
            if back_cover is None:
                back_cover = add_section(None, "뒤표지", page)
            sec = back_cover
        if not text.strip():
            return
        blocks.append(Block(kind=kind, text=text.strip(), page=page, section_id=sec.section_id, label=label))

    for item, _ in doc.iterate_items():
        if not item.prov:
            continue
        page = item.prov[0].page_no

        if isinstance(item, TableItem):
            caption = item.caption_text(doc).strip()
            rows = item.data.num_rows if item.data else 0
            if rows == 0:  # 그림 안 캡처 표: 캡션과 위치만
                add_block("figure", caption, page, "table_empty")
            else:
                md = item.export_to_markdown(doc)  # 캡션이 이미 앞에 들어 있다
                # 표 바로 앞의 짧은 단위 표기(예: (단위: 천원))를 표에 붙인다
                if blocks and blocks[-1].kind == "text" and len(blocks[-1].text) < 40 \
                        and UNIT_NOTE.search(blocks[-1].text) and blocks[-1].page == page:
                    md = blocks.pop().text + "\n" + md
                if caption and caption not in md:
                    md = caption + "\n" + md
                add_block("table", md.strip(), page, "table")
                pages = sorted({p.page_no for p in item.prov})
                if len(pages) > 1 and blocks:
                    blocks[-1].page_end = pages[-1]
            continue
        if isinstance(item, PictureItem):
            caption = item.caption_text(doc).strip()
            if not caption:  # 회전된 쪽은 캡션이 그림 안 글자로 들어간다
                inner = [c.resolve(doc) for c in item.children]
                caption = next((t.text for t in inner if isinstance(t, TextItem) and CAPTION_NO.match(t.text)), "")
            add_block("figure", caption, page, "picture")
            continue
        if not isinstance(item, TextItem):
            continue
        parent = item.parent.resolve(doc) if item.parent else None
        if skip(item, parent):
            continue  # 표·그림 캡션은 블록에 이미 들어감, 그림 안 글자는 버린다
        if item.self_ref in consumed:
            continue  # 앞의 번호 제목에 합침

        text = text_of(item)
        if item.self_ref in appendix_refs:
            in_appendix = True
            cur_sec = add_section(None, _clean_heading(text), page)
            cur_sec.kind = "appendix"
            continue
        if item.self_ref in roman:
            v, heading = roman[item.self_ref]
            cur_sec = add_section((v,), heading, page)
            body_started = True
            continue
        number = None if in_appendix else _heading_candidate(item, text)
        if number and item.self_ref in headings:
            m = NUMBERED.match(text)
            heading = _clean_heading(m.group(2)) if m else ""
            number = headings[item.self_ref]
            if not re.search(r"[가-힣A-Za-z]", heading):  # `2 .`처럼 번호만 있는 제목
                heading = UNTITLED
                if len(number) == 1 and not roman_mode and number[0] in STANDARD_CHAPTERS:
                    heading = STANDARD_CHAPTERS[number[0]]
                notes.append(f"{page}쪽 '{text[:10]}' — 제목 글자가 없어 '{heading}'로 둠")
            cur_sec = add_section(number, heading, page)
            body_started = True
            continue
        if number and item.label == DocItemLabel.SECTION_HEADER:
            notes.append(f"{page}쪽 제목 후보 '{text[:30]}' — 번호가 이어지지 않아 본문으로 둠")
        if item.label in (DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE) and not body_started:
            cur_sec = add_section(None, _clean_heading(text), page)
            continue

        if isinstance(item, ListItem) and not item.marker and blocks and blocks[-1].label == "list_item" \
                and cur_sec and blocks[-1].section_id == cur_sec.section_id:
            blocks[-1].text += " " + text  # 쪽·줄이 바뀌며 끊긴 목록 항목
            if page != blocks[-1].page:
                blocks[-1].page_end = page
            continue
        kind = "footnote" if item.label == DocItemLabel.FOOTNOTE else "text"
        add_block(kind, text, page, item.label.value)

    return Structured(title=title, report_no_raw=report_no_raw, report_no=normalize_report_no(report_no_raw),
                      page_headers=page_headers, printed_pages={p: printed[p] for p in sorted(printed)},
                      sections=sections, blocks=blocks, notes=notes)
