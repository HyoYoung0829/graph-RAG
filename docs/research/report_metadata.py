"""원본 158건의 표지 정보 표를 만든다. 평가 질문의 정답(건수·시점)을 시스템과 독립적으로 정하기 위한 기준이다.

표지(1~2쪽)의 텍스트 층과 파일 이름에서 규칙으로 뽑는다. 인제스트 파이프라인(Docling·청킹)을 쓰지 않는다.
텍스트 층이 없는 스캔본은 파일 이름에서만 뽑고 `source` 열에 표시한다. 규칙이 못 뽑은 칸은 비워 두고 손으로 채운다.

실행 (저장소 루트):
    cd backend && uv run --env-file ../.env python ../docs/research/report_metadata.py
출력: docs/research/report_metadata.csv
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.ingest.stages.fetch import _client, _manifest, _records, fetch  # noqa: E402

OUT = Path(__file__).with_name("report_metadata.csv")
TYPES = ["탈선", "충돌", "화재", "사상", "추돌", "탈출", "단전", "장애", "침수", "전복", "폭발", "누출"]
DATE_KO = re.compile(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일")
DATE_DOT = re.compile(r"(20\d{2}|19\d{2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})\s*\.?")
FILE_DATE6 = re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)")
FILE_DATE_Q = re.compile(r"['’](\d{2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})")
FILE_DATE8 = re.compile(r"(?<!\d)(20\d{2}|19\d{2})(\d{2})(\d{2})(?!\d)")
REPORT_NO = re.compile(r"ARAIB\s*/\s*R\s*['’]?\s*(\d{2,4})\s*[-–]\s*(\d{1,2})")
# 규칙이 못 뽑은 칸을 손으로 확인한 값. 평가 질문의 건수·시점 범위에 드는 보고서만 채운다.
MANUAL = {
    # 스캔본. OCR 본문 표지(1~6쪽)에서 확인: "2024.7. 15", "2023년 10월 18"
    "259542": {"accident_date": "2023-10-18", "published_date": "2024-07-15", "source": "manual"},
}


def _iso(y: str, m: str, d: str) -> str | None:
    y, m, d = int(y), int(m), int(d)
    if y < 100:
        y += 2000
    if not (1990 <= y <= 2030 and 1 <= m <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{m:02d}-{d:02d}"


def _cover_text(pdf: Path) -> str:
    doc = pdfium.PdfDocument(str(pdf))
    try:
        return "\n".join(doc[i].get_textpage().get_text_range() for i in range(min(2, len(doc))))
    finally:
        doc.close()


def _file_date(name: str) -> str | None:
    m = FILE_DATE_Q.search(name)  # ('10.10.29) 형식
    if m and (d := _iso(*m.groups())):
        return d
    m = FILE_DATE8.search(name)
    if m and (d := _iso(*m.groups())):
        return d
    m = FILE_DATE6.search(name)
    return _iso(*m.groups()) if m else None


def row(board_id: str) -> dict:
    src = fetch(board_id)
    name = src.title
    text = _cover_text(src.pdf)
    flat = re.sub(r"\s+", " ", text)
    has_text = len(re.findall(r"[가-힣]", flat)) >= 30
    ko = [_iso(*m.groups()) for m in DATE_KO.finditer(flat)]
    dot = [_iso(*m.groups()) for m in DATE_DOT.finditer(flat)]
    no = REPORT_NO.search(flat)
    report_no = None
    if no:
        y = int(no.group(1))
        report_no = f"{y + 2000 if y < 100 else y}-{int(no.group(2))}"
    kind = "중간" if "중간" in name or "중간" in flat[:300] else "최종"
    out = {
        "board_id": board_id,
        "filename": name,
        "report_kind": kind,
        "accident_date": next((d for d in ko if d), None) or _file_date(name),
        "published_date": next((d for d in dot if d), None),
        "report_no": report_no,
        "accident_type": "·".join(t for t in TYPES if t in name) or None,
        "freight": "화물" in name,
        "source": "cover_text" if has_text else "filename_only",
    }
    return out | MANUAL.get(board_id, {})


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    client, base = _client()
    ids = sorted({r["board_id"] for r in _records(_manifest(client, base, False))})
    rows = []
    for i, b in enumerate(ids, 1):
        rows.append(row(b))
        print(f"{i}/{len(ids)} {b} {rows[-1]['accident_date']} {rows[-1]['published_date']} {rows[-1]['source']}", flush=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"저장: {OUT}")


if __name__ == "__main__":
    main()
