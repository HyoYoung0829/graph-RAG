"""합성 대상 보고서(2024-01-01 이후 공개 최종보고서)에서 기관별 안전권고 원문을 뽑는다.

입력: data/processed/ingest/chunk/*.chunk-v1.jsonl (structure-v2), data/reference/report_metadata.csv
출력: evaluation/synthetic/v0/recommendations.json
"""
import csv, glob, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SINCE = "2024-01-01"
AGENCY = re.compile(r"(?m)^\s*4\s*\.\s*(\d)\s*\.?\s*([^\n]{2,30}?)\s*에\s*대하여")
BACK_COVER = re.compile(r"이\s*보고서는\s*사고조사\s*과정에서")  # 뒷면 안내문. 뒤에 표시 없는 부록이 붙기도 한다
FOOTNOTE = re.compile(r"^\s*\d{1,2}\)\s")
# 제목이 구조화에서 빠진 경우. 근거는 원문 문장으로 확인했다.
MANUAL = {
    # 4.1 제목 없이 "한국철도공사에 대해 다음과 같이 권고한다"(p.55) 뒤에 4.1.x가 이어진다
    "259129": [("4.1", "한국철도공사", None)],
    # OCR에서 "4.2 국가철도공단에 대하여" 제목이 빠졌다. 개요(p.3) "한국철도공사에 4건, 국가철도공단에 1건"
    "264913": [("4.1", "한국철도공사", "4.2.1"), ("4.2", "국가철도공단", None)],
}


def targets():
    rows = list(csv.DictReader(open(ROOT / "data/reference/report_metadata.csv", encoding="utf-8-sig")))
    return [r for r in rows if r["report_kind"] == "최종" and (r["published_date"] or "") >= SINCE]


def section_text(sha):
    """'4.안전권고' 절 아래 청크를 순서대로 잇는다. 절 제목도 줄로 넣어 기관 경계를 남긴다."""
    lines, pages, last = [], [], None
    for l in open(glob.glob(str(ROOT / f"data/processed/ingest/chunk/{sha}*.jsonl"))[0], encoding="utf-8"):
        c = json.loads(l)
        top = c["section_path"].split(" > ")[0]
        if not re.match(r"\s*4\s*\.?\s*안전\s*권고", top) or c["kind"] == "table":
            continue
        if pages and c["page_start"] > pages[0] + 4:  # 권고 절은 길어야 몇 쪽. 뒤에 붙은 표시 없는 부록을 끊는다
            break
        head = c["section_path"].split(" > ")[-1]
        if head != last:
            lines.append(head); last = head
        lines.append(c["text"]); pages.append(c["page_start"])
    return "\n".join(lines), sorted(set(pages))


def clean(text):
    m = BACK_COVER.search(text)
    if m:
        text = text[:m.start()]
    out, seen = [], set()
    for line in text.splitlines():
        key = line.strip()
        if not key or FOOTNOTE.match(key) or key in seen:  # 청크 겹침으로 같은 줄이 두 번 나온다
            continue
        seen.add(key); out.append(line)
    return "\n".join(out)


def manual_split(text, spec):
    out, rest = [], text
    for num, name, until in spec:
        if until:
            i = rest.find(until)
            part, rest = rest[:i], rest[i:]
        else:
            part = rest
        out.append({"number": num, "agency": name, "text": part.strip(), "manual": True})
    return out


def split_agencies(text):
    marks = [(m.start(), m.group(1), re.sub(r"\s+", "", m.group(2))) for m in AGENCY.finditer(text)]
    out, seen = [], set()
    for i, (pos, n, name) in enumerate(marks):
        if n in seen:  # 같은 4.N 제목이 절 제목 줄과 본문에 두 번 나온다
            continue
        seen.add(n)
        nxt = next((p for p, k, _ in marks[i + 1:] if k != n), len(text))
        out.append({"number": f"4.{n}", "agency": name, "text": text[pos:nxt].strip()})
    return out


def main():
    m = json.load(open(ROOT / "data/processed/ingest/manifest.json", encoding="utf-8"))["files"]
    b2s = {v["board_id"]: v["sha256"] for v in m.values()}
    res = []
    for r in targets():
        text, pages = section_text(b2s[r["board_id"]])
        text = clean(text)
        b = r["board_id"]
        agencies = manual_split(text, MANUAL[b]) if b in MANUAL else split_agencies(text)
        res.append({"board_id": r["board_id"], "title": r["filename"], "report_no": r["report_no"],
                    "accident_date": r["accident_date"], "published_date": r["published_date"],
                    "pages": pages, "agencies": agencies, "raw": text})
    out = ROOT / "evaluation/synthetic/v0/recommendations.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.stdout.reconfigure(encoding="utf-8")
    for x in res:
        print(x["board_id"], x["pages"], [(a["number"], a["agency"], len(a["text"])) for a in x["agencies"]])


if __name__ == "__main__":
    main()
