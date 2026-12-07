"""합성 후속 문서(v0 후속 조치, v1 조직 정보)를 읽어 머리 정보와 원문 조각을 만든다. LLM을 쓰지 않는다.

정답이 들어 있는 생성 설정(config.json)과 파일 이름(보고서 번호가 들어 있다)은 읽지 않는다. 그래프와 검색은
실제 업무처럼 문서 본문만 보고 만든다. 파일 이름은 정답 대조(check.py)와 추적용으로만 doc.file에 남긴다.

머리 정보(규칙): 문서번호, 작성일(점검표는 점검일), 제목, 문서 종류, 작성 기관, 점검표의 종합 판정과 점검 대상(범위),
본문이 인용한 다른 문서번호. 원문 조각: 문단은 그대로, 표는 머리행을 붙인 행 단위로 나누고 800자에서 자른다.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..ingest.config import ROOT

SYN = ROOT / "evaluation/synthetic"
SOURCES = {"synthetic-v0": SYN / "v0/docs", "synthetic-v1": SYN / "v1/docs"}
MARK = "※ 합성 자료"
MAX_CHUNK = 800

# 문서번호 앞머리 → 지금 기관 이름(그래프의 Organization.name)
PREFIX_ORG = {"코레일": "한국철도공사", "철도공단": "국가철도공단", "국토부": "국토교통부", "부산교통": "부산교통공사",
              "서울교통": "서울교통공사", "서울시": "서울특별시", "성신양회": "성신양회", "청주시": "청주시"}
DOC_NO = re.compile(r"(?<![가-힣])((?:%s)-(?:안전|규정|정비|점검)-\d{4}-\d{3,4})" % "|".join(PREFIX_ORG))
HEAD = r"[ \t:：　]*"


@dataclass
class SynDoc:
    doc_id: str          # 본문 해시로 만든 ID. 파일 이름의 보고서 번호를 쓰지 않는다
    file: str            # 정답 대조용 파일 이름(그래프 연결에는 쓰지 않음)
    source: str
    text: str
    title: str = ""
    doc_no: str | None = None
    date: str | None = None
    kind: str | None = None        # plan, regulation, maintenance, inspection (v0) / duty, contact, order (v1)
    org: str | None = None
    verdict: str | None = None     # 점검표 종합 판정: 적합, 미흡
    scope: str | None = None       # 점검표의 점검 대상(범위). 적합 판정은 이 범위만 확인한 것이다
    cites: list[str] = field(default_factory=list)
    chunks: list[dict] = field(default_factory=list)


def _field(text: str, *names: str) -> str | None:
    for n in names:
        m = re.search(rf"(?m)^\s*\**{n}\**{HEAD}(.+?)\s*$", text)
        if m:
            return m.group(1).strip()
    return None


def _date(v: str | None) -> str | None:
    """'2025-03-03', '2025. 3. 3.' 꼴을 'YYYY-MM-DD'로."""
    m = re.search(r"(\d{4})\s*[-.]\s*(\d{1,2})\s*[-.]\s*(\d{1,2})", v or "")
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None


def _kind(text: str, title: str, doc_no: str | None) -> str | None:
    if doc_no:
        k = doc_no.split("-")[1]
        return {"안전": "plan", "규정": "regulation", "정비": "maintenance", "점검": "inspection"}[k]
    if "업무분장" in title:
        return "duty"
    if "비상연락망" in text[:300]:
        return "contact"
    if re.search(r"발령|보임", title) or re.search(r"발령|보임", text[:600]):
        return "order"
    return None


def _title(lines: list[str]) -> str:
    t = _field("\n".join(lines), "제목")
    if t:
        return t
    for ln in lines[1:6]:  # 첫 줄은 합성 표시
        s = ln.strip().strip("*").strip()
        if s and not re.match(r"(문서번호|공문번호|작성일)", s) and "|" not in s:
            return s
    return ""


def split_chunks(text: str) -> list[str]:
    """문단과 표 행 단위. 표 행에는 머리행을 붙여 행만 떼어 읽어도 뜻이 남게 한다."""
    out: list[str] = []
    lines = [ln.rstrip() for ln in text.splitlines() if not ln.startswith(MARK)]
    i = 0
    para: list[str] = []

    def flush():
        s = "\n".join(para).strip()
        if s:
            while len(s) > MAX_CHUNK:
                cut = s.rfind(" ", 0, MAX_CHUNK)
                cut = cut if cut > MAX_CHUNK // 2 else MAX_CHUNK
                out.append(s[:cut].strip())
                s = s[cut:].strip()
            out.append(s)
        para.clear()

    while i < len(lines):
        ln = lines[i]
        if ln.lstrip().startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            head = rows[0]
            body = [r for r in rows[1:] if not re.fullmatch(r"\|[\s:\-|]+\|", r)]
            for r in body or [head]:
                para.append(head if r == head else f"{head}\n{r}")
                flush()
            continue
        if not ln.strip():
            flush()
        else:
            para.append(ln)
        i += 1
    flush()
    return out


def parse(path: Path, source: str) -> SynDoc:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    doc_no_raw = _field(text, "문서번호", "공문번호")
    m = DOC_NO.search(doc_no_raw or "")
    doc_no = m.group(1) if m else None
    if doc_no_raw and not doc_no:          # v1처럼 앞머리가 없는 번호(총무-2025-001)는 원문 그대로
        doc_no = re.split(r"\s{2,}|　", doc_no_raw)[0].strip()
    head = "\n".join(lines[:12])
    if not doc_no:
        m2 = re.search(r"문서번호\s*([^\s　]+)", head)
        doc_no = m2.group(1) if m2 else None
    date = None
    for n in ("작성일자", "작성일", "점검일", "시행일자", "발령일"):
        date = _date(_field(text, n))
        if date:
            break
    if not date:
        m3 = re.search(r"(?:작성일|발령일)[^\n]{0,4}?(\d{4}[-.]\s*\d{1,2}[-.]\s*\d{1,2})", head)
        date = _date(m3.group(1)) if m3 else None
    if not date:                        # 작성일이 없는 작업 일지는 작업 기간의 끝날
        v = _field(text, "작업 기간")
        ds = re.findall(r"\d{4}-\d{2}-\d{2}", v or "")
        date = ds[-1] if ds else None
    title = _title(lines)
    org = PREFIX_ORG.get(doc_no.split("-")[0]) if doc_no and DOC_NO.fullmatch(doc_no or "") else None
    verdict = None
    v = _field(text, "종합 판정", "종합판정")
    if not v:                           # "2. 종합 판정" 제목 아래 "판정: 적합"
        m4 = re.search(r"종합\s*판정\s*\n+\s*-?\s*판정[ \t:：　]*(\S+)", text)
        v = m4.group(1) if m4 else None
    if v:
        verdict = "미흡" if "미흡" in v or "부적합" in v else "적합" if "적합" in v else None
    cites = sorted({c for c in DOC_NO.findall(text) if c != doc_no})
    doc = SynDoc(doc_id="", file=path.name, source=source, text=text, title=title, doc_no=doc_no, date=date,
                 kind=_kind(text, title, doc_no if org else None), org=org, verdict=verdict, cites=cites)
    if doc.kind == "inspection":
        doc.scope = _field(text, r"점검\s*대상", r"점검\s*범위")
        if not doc.scope:               # "1. 점검 범위" 제목 아래 "- ..." 줄들
            m5 = re.search(r"(?m)^\s*\d+\.\s*점검\s*(?:범위|대상)\s*\n((?:\s*-.*\n?)+)", text)
            doc.scope = " / ".join(ln.strip(" -") for ln in m5.group(1).splitlines() if ln.strip()) if m5 else None
    doc.doc_id = "S" + hashlib.sha256(text.encode()).hexdigest()[:10]
    doc.chunks = [{"chunk_id": f"{doc.doc_id}:{n:03d}", "order": n, "text": t}
                  for n, t in enumerate(split_chunks(text))]
    return doc


def _verdict(cell: str) -> str | None:
    return "미흡" if "미흡" in cell or "부적합" in cell else "적합" if "적합" in cell else None


def inspection_rows(text: str) -> list[dict]:
    """점검표 표에서 항목 행마다 {item, row, verdict}. 머리행에 '판정' 칸이 있는 표만 읽는다(규칙, LLM 없음).

    종합 판정은 항목 판정을 모은 것이라, 권고마다 그 권고를 점검한 행의 판정을 따로 쓰려고 둔다(261009: 교육 항목은
    적합인데 종합 미흡이 모든 권고에 퍼졌다).
    """
    rows = []
    cells = lambda ln: [c.strip() for c in ln.strip().strip("|").split("|")]
    lines = [ln for ln in text.splitlines() if "|" in ln]
    head = None
    for ln in lines:
        cs = cells(ln)
        if head is None:
            if "판정" in cs:
                head = cs
            continue
        if re.fullmatch(r"[\s:\-|]+", ln):
            continue
        if len(cs) != len(head) or "판정" in cs:
            head = cs if "판정" in cs else None
            continue
        v = _verdict(cs[head.index("판정")])
        item_col = head.index("점검 항목") if "점검 항목" in head else 0
        if v:
            rows.append({"item": cs[item_col], "row": " | ".join(cs), "verdict": v})
    return rows


def load_all(sources: tuple[str, ...] = tuple(SOURCES)) -> list[SynDoc]:
    return [parse(p, s) for s in sources for p in sorted(SOURCES[s].glob("*.md"))]


def embed_text(doc: SynDoc, chunk: str) -> str:
    """임베딩·키워드 색인 입력. 실제 보고서가 제목을 붙이듯 문서 제목과 번호·날짜를 붙인다."""
    return f"{doc.title} ({doc.doc_no or ''}, {doc.date or ''})\n{chunk}"
