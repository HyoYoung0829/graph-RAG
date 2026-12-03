"""5. 청킹: 구조화 결과를 검색 단위로 나눈다 (docs/INGEST_DESIGN.md 청킹 규칙).

- 절 경계를 넘지 않는다. 본문은 블록(문단) 단위로 모아 목표 길이에서 자르고, 같은 절 안에서는
  앞 청크의 마지막 문장을 다음 청크 앞에 겹쳐 넣는다.
- 표는 표 하나가 청크 하나다(캡션·단위 표기 포함). 너무 길면 머리 행을 반복해 행 단위로 나눈다.
- 그림은 캡션만 청크로 만든다. 캡션 없는 그림은 버린다.
- 차례와 뒤표지는 청크를 만들지 않는다.
- `text`는 원문만 담는다. 임베딩할 때 붙이는 제목·절 경로는 embed_text()가 만든다.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .structure import Block, Section, Structured

VERSION = "chunk-v1"
TARGET = 700  # 한국어 글자 수. 기준선 실험에서 조정한다
MAX = 1000
TABLE_MAX = 2500
OVERLAP_MAX = 200
EMBED_FORMAT = "embed-v1"
SENTENCE_END = re.compile(r"(?<=[다요음함됨임것]\.)\s+|(?<=[?!])\s+")  # 날짜(2025. 8. 15.)에서는 자르지 않는다


@dataclass
class Chunk:
    chunk_id: str
    order: int
    section_id: str
    section_path: str
    kind: str  # text | table | figure
    text: str
    page_start: int
    page_end: int
    printed_pages: list[str]
    header_text: str
    from_ocr: bool
    chunker_version: str = VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def embed_text(chunk: Chunk, title: str) -> str:
    """임베딩 입력. 본문에 사고 이름이 없는 청크도 어느 사고인지 알 수 있게 제목과 절 경로를 붙인다."""
    return f"[{title}] {chunk.section_path}\n{chunk.text}"


def _sentences(text: str) -> list[str]:
    return [p.strip() for p in SENTENCE_END.split(text) if p.strip()] or [text]


def _split_long(text: str) -> list[str]:
    if len(text) <= MAX:
        return [text]
    pieces, buf = [], ""
    for s in _sentences(text):
        if buf and len(buf) + len(s) + 1 > TARGET:
            pieces.append(buf)
            buf = ""
        buf = f"{buf} {s}".strip()
    if buf:
        pieces.append(buf)
    return pieces


def _split_table(text: str) -> list[str]:
    if len(text) <= TABLE_MAX:
        return [text]
    lines = text.split("\n")
    head_end = next((i for i, l in enumerate(lines) if re.match(r"^\|[-:| ]+\|$", l)), 0) + 1
    head, rows = lines[:head_end], lines[head_end:]
    pieces, buf = [], []
    for r in rows:
        if buf and len("\n".join(head + buf + [r])) > TABLE_MAX:
            pieces.append("\n".join(head + buf))
            buf = []
        buf.append(r)
    if buf:
        pieces.append("\n".join(head + buf))
    return pieces


def chunk(st: Structured, sha256: str, from_ocr: bool) -> list[Chunk]:
    sections = {s.section_id: s for s in st.sections}
    skip = {s.section_id for s in st.sections if s.toc or s.heading == "뒤표지"}
    chunks: list[Chunk] = []

    def emit(sec: Section, kind: str, text: str, pages: list[int]) -> None:
        lo, hi = min(pages), max(pages)
        span = range(lo, hi + 1)
        headers = []
        for p in span:
            for h in st.page_headers.get(p, []):
                if h not in headers:
                    headers.append(h)
        chunks.append(Chunk(
            chunk_id=f"{sha256}:{VERSION}:{len(chunks):04d}", order=len(chunks), section_id=sec.section_id,
            section_path=sec.path, kind=kind, text=text, page_start=lo, page_end=hi,
            printed_pages=[st.printed_pages[p] for p in span if p in st.printed_pages],
            header_text=" | ".join(headers), from_ocr=from_ocr))

    def pages_of(b: Block) -> list[int]:
        return [b.page] + ([b.page_end] if b.page_end else [])

    # 절별로 연속 블록을 모은다 (문서 순서 유지)
    groups: list[tuple[Section, list[Block]]] = []
    for b in st.blocks:
        if b.section_id in skip:
            continue
        if not groups or groups[-1][0].section_id != b.section_id:
            groups.append((sections[b.section_id], []))
        groups[-1][1].append(b)

    for sec, blocks in groups:
        buf: list[str] = []
        buf_pages: list[int] = []
        overlap = ""

        def flush() -> None:
            nonlocal buf, buf_pages, overlap
            if not buf:
                return
            body = "\n".join(buf)
            emit(sec, "text", (overlap + "\n" + body).strip() if overlap else body, buf_pages)
            last = _sentences(body)[-1]
            overlap = last if len(last) <= OVERLAP_MAX else ""
            buf, buf_pages = [], []

        for b in blocks:
            if b.kind == "table":
                flush()
                for piece in _split_table(b.text):
                    emit(sec, "table", piece, pages_of(b))
                continue
            if b.kind == "figure":
                if b.text:
                    emit(sec, "figure", b.text, pages_of(b))
                continue
            for piece in _split_long(b.text):
                if buf and len("\n".join(buf)) + len(piece) > TARGET:
                    flush()
                buf.append(piece)
                buf_pages.extend(pages_of(b))
        flush()
    return chunks
