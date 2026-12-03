"""이미지 PDF OCR 엔진 비교 (10쪽, 손으로 만든 정답 대비).

시험 쪽은 결과를 보기 전에 규칙으로 골랐다: 이미지 PDF 유형별로 문서를 정하고, 각 문서에서
전체 쪽수의 40% 지점 쪽을 고르되 OCR 글자 300자 미만(그림 위주)이면 다음 쪽으로 넘겼다.
앞선 탐색에서 이미 본 쪽은 뺐다. Microsoft Print To PDF 6건 중 실제 종이 스캔은 162930뿐이라
스캔 표본을 보강하려고 같은 문서의 다음 쪽(19쪽)을 더했다. 텍스트 PDF 안의 이미지 표(154313 23쪽,
열차운행기록 프로그램 화면 캡처)는 정답을 정확히 만들 수 없어 채점에서 뺐다.

엔진
    docling_rapid   Docling + RapidOCR (한국어 PP-OCRv5 mobile, 쪽 전체 OCR)
    rapid           RapidOCR 단독 (같은 모델, 2배 렌더링 이미지)
    rapid_server    RapidOCR 단독, 검출 모델만 PP-OCRv5 server로 교체 (PaddleOCR와 같은 모델 조합)
    rapid_score0    RapidOCR 단독, 인식 신뢰도 기준(text_score)을 기본 0.5에서 0으로 (PaddleOCR 기본값과 같게)
    rapid_nodil     RapidOCR 단독, 검출 영역 팽창(Det.use_dilation)을 끔 (PaddleOCR 기본값과 같게)
    rapid_paddlelike RapidOCR 단독, 검출·인식 설정을 PaddleOCR 3.7 기본값에 맞춤
                    (server 검출, 팽창 끔, box_thresh 0.6, unclip_ratio 1.5, text_score 0)
    docling_rapid_nodil  Docling + RapidOCR, 검출 영역 팽창(Det.use_dilation)을 끔
    rapid_nodil_nocls    RapidOCR 단독, 팽창 끔 + 글자 방향 분류기(use_cls) 끔
    docling_rapid_nodil_nocls  Docling + RapidOCR, 팽창 끔 + 글자 방향 분류기 끔
    docling_rapid_final  Docling + RapidOCR, 팽창 끔 + 분류기 끔 + 영역 방향 감지(detect_orientation) 켬. 인제스트 설정
    docling_easy    Docling + EasyOCR (ko, en)
    paddle          PaddleOCR 3.7 단독 (korean_PP-OCRv5_mobile_rec + PP-OCRv5_server_det)

정답 파일 형식 (data/processed/ocr_compare/gt/{board_id}_{page}.txt, Git 제외):
    한 줄 = 지면의 한 줄. '@'로 시작하면 머리글·쪽번호, '~'로 시작하면 그림 안 글자.
    두 종류는 채점에서 빼고, 엔진 결과에서 같은 줄이 나오면 그 줄도 지운다.
    '|'로 시작하면 표 안 글자(칸 또는 행). 본문과 따로 채점한다.

지표 (공백 제거, NFKC 정규화 후)
    줄 유사도는 정답 줄(5자 이상)과 엔진 결과 전체의 부분 일치율(rapidfuzz partial_ratio, 0~100)이다.
    body_lost     본문 줄 중 유사도 60 미만인 비율. 줄이 통째로 또는 대부분 사라진 경우
    body_exact    본문 줄 중 유사도 90 이상인 비율. 거의 그대로 읽은 경우
    body_sim      본문 줄 유사도 평균
    table_lost    표 줄 중 유사도 60 미만인 비율
    number_recall 정답(본문+표)의 숫자 토큰 중 엔진 결과에 그대로 나타난 비율
    cer           글자 오류율. 그림 안 글자를 엔진이 읽으면 삽입 오류로 커지므로 참고만 한다
    sec           쪽당 처리 시간 (모델 적재 제외)

실행 (저장소 루트):
    uv run --project backend --group research python docs/research/ocr_compare.py render
    uv run --project backend --group research python docs/research/ocr_compare.py run docling_rapid
    uv run --project backend --group research python docs/research/ocr_compare.py run docling_rapid_nodil
    uv run --project backend --group research python docs/research/ocr_compare.py run rapid
    uv run --project backend --group research python docs/research/ocr_compare.py run rapid_server
    uv run --project backend --group research python docs/research/ocr_compare.py run rapid_score0
    uv run --project backend --group research python docs/research/ocr_compare.py run rapid_nodil
    uv run --project backend --group research python docs/research/ocr_compare.py run rapid_paddlelike
    uv run --project backend --group research python docs/research/ocr_compare.py run rapid_nodil_nocls
    uv run --project backend --group research python docs/research/ocr_compare.py run docling_rapid_nodil_nocls
    uv run --project backend --group research python docs/research/ocr_compare.py run docling_rapid_final
    uv run --project backend --group research --with easyocr python docs/research/ocr_compare.py run docling_easy
    uv run --with pypdfium2 --with paddleocr==3.7.0 --with paddlepaddle==3.3.1 python docs/research/ocr_compare.py run paddle
    uv run --with rapidfuzz python docs/research/ocr_compare.py score
"""
from __future__ import annotations

import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/archive"
OUT = ROOT / "data/processed/ocr_compare"
PAGES = [
    ("176018", 20, "render_pscript"), ("211479", 22, "render_pscript"),
    ("224353", 21, "render_ezpdf"), ("230392", 21, "render_ezpdf"), ("233359", 20, "render_ezpdf"),
    ("227883", 18, "render_msprint"), ("247538", 17, "render_msprint"), ("259542", 38, "render_msprint"),
    ("162930", 18, "scan"), ("162930", 19, "scan"),
]
SCALE = 2


def pdf_path(board_id: str) -> Path:
    return next((RAW / board_id).glob("*.pdf"))


def page_image(board_id: str, page: int) -> Path:
    return OUT / "pages" / f"{board_id}_{page}.png"


def render() -> None:
    import pypdfium2 as pdfium

    (OUT / "pages").mkdir(parents=True, exist_ok=True)
    for b, p, _ in PAGES:
        pdfium.PdfDocument(pdf_path(b))[p - 1].render(scale=SCALE).to_pil().save(page_image(b, p))


def docling_converter(engine: str):
    import truststore  # EasyOCR 모델 다운로드가 Windows 인증서 저장소를 쓰도록

    truststore.inject_into_ssl()
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import EasyOcrOptions, PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    if engine == "docling_rapid":
        ocr = RapidOcrOptions(lang=["korean"], force_full_page_ocr=True)
    elif engine == "docling_rapid_nodil":
        ocr = RapidOcrOptions(lang=["korean"], force_full_page_ocr=True, rapidocr_params={"Det.use_dilation": False})
    elif engine == "docling_rapid_nodil_nocls":
        ocr = RapidOcrOptions(lang=["korean"], force_full_page_ocr=True, use_cls=False,
                              rapidocr_params={"Det.use_dilation": False})
    elif engine == "docling_rapid_final":
        ocr = RapidOcrOptions(lang=["korean"], force_full_page_ocr=True, use_cls=False, detect_orientation=True,
                              rapidocr_params={"Det.use_dilation": False})
    else:
        ocr = EasyOcrOptions(lang=["ko", "en"], force_full_page_ocr=True)
    opts = PdfPipelineOptions(do_ocr=True, do_table_structure=True, ocr_options=ocr)
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})

    def run(b: str, p: int) -> str:
        md = conv.convert(pdf_path(b), page_range=(p, p)).document.export_to_markdown()
        md = md.replace("<!-- image -->", "")
        md = re.sub(r"^\s*\|?[-:| ]+\|?\s*$", "", md, flags=re.M)  # 표 구분선
        return re.sub(r"^#+\s*", "", md.replace("|", " "), flags=re.M)

    return run


def rapid_engine(det: str = "mobile", text_score: float = 0.5, dilation: bool = True, cls: bool = True, **det_params):
    from rapidocr import RapidOCR
    from rapidocr.utils.typings import LangRec, ModelType, OCRVersion

    eng = RapidOCR(params={
        "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE,
        "Det.ocr_version": OCRVersion.PPOCRV5,
        "Det.model_type": ModelType.SERVER if det == "server" else ModelType.MOBILE,
        "Global.text_score": text_score,
        "Det.use_dilation": dilation,
        **{f"Det.{k}": v for k, v in det_params.items()},
    })
    return lambda b, p: "\n".join(eng(str(page_image(b, p))).txts or [])


def paddle_engine():
    import os

    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    from paddleocr import PaddleOCR

    eng = PaddleOCR(lang="korean", enable_mkldnn=False, use_doc_orientation_classify=False,
                    use_doc_unwarping=False, use_textline_orientation=False)
    return lambda b, p: "\n".join(eng.predict(str(page_image(b, p)))[0]["rec_texts"])


def run(engine: str) -> None:
    fn = {"docling_rapid": lambda: docling_converter(engine), "docling_easy": lambda: docling_converter(engine),
          "docling_rapid_nodil": lambda: docling_converter(engine),
          "docling_rapid_nodil_nocls": lambda: docling_converter(engine),
          "docling_rapid_final": lambda: docling_converter(engine),
          "rapid_nodil_nocls": lambda: rapid_engine(dilation=False, cls=False),
          "rapid": rapid_engine, "rapid_server": lambda: rapid_engine("server"),
          "rapid_score0": lambda: rapid_engine(text_score=0.0),
          "rapid_nodil": lambda: rapid_engine(dilation=False),
          "rapid_paddlelike": lambda: rapid_engine("server", 0.0, False, box_thresh=0.6, unclip_ratio=1.5),
          "paddle": paddle_engine}[engine]()
    out = OUT / "hyp" / engine
    out.mkdir(parents=True, exist_ok=True)
    fn(*PAGES[0][:2])  # 모델 적재·예열
    times = {}
    for b, p, _ in PAGES:
        t = time.perf_counter()
        text = fn(b, p)
        times[f"{b}_{p}"] = round(time.perf_counter() - t, 2)
        (out / f"{b}_{p}.txt").write_text(text, encoding="utf-8")
        print(engine, b, p, times[f"{b}_{p}"], "s", flush=True)
    (out / "times.json").write_text(json.dumps(times), encoding="utf-8")


def norm(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


NUM = re.compile(r"\d+(?:[.,:]\d+)*")


def score() -> None:
    from rapidfuzz import fuzz

    engines = sorted(d.name for d in (OUT / "hyp").iterdir() if d.is_dir())
    rows = []
    for b, p, kind in PAGES:
        gt_lines = [l for l in (OUT / "gt" / f"{b}_{p}.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
        body = [l for l in gt_lines if l[0] not in "@~|"]
        table = [l[1:] for l in gt_lines if l[0] == "|"]
        skip = [norm(l[1:]) for l in gt_lines if l[0] in "@~"]
        gt = norm("".join(body + table))
        for e in engines:
            hyp_lines = (OUT / "hyp" / e / f"{b}_{p}.txt").read_text(encoding="utf-8").splitlines()
            hyp_lines = [l for l in hyp_lines if norm(l) and not any(
                s and fuzz.ratio(norm(l), s) >= 80 for s in skip)]
            hyp = norm("".join(hyp_lines))
            sims = lambda ls: [(l, fuzz.partial_ratio(l, hyp)) for l in map(norm, ls) if len(l) >= 5]
            bs, ts = sims(body), sims(table)
            nums = [n for l in body + table for n in NUM.findall(unicodedata.normalize("NFKC", l))]
            times = json.loads((OUT / "hyp" / e / "times.json").read_text())
            rows.append({
                "page": f"{b}_{p}", "kind": kind, "engine": e, "gt_chars": len(gt),
                "body_lines": len(bs),
                "body_lost": round(sum(v < 60 for _, v in bs) / len(bs), 3),
                "body_exact": round(sum(v >= 90 for _, v in bs) / len(bs), 3),
                "body_sim": round(sum(v for _, v in bs) / len(bs), 1),
                "table_lines": len(ts),
                "table_lost": round(sum(v < 60 for _, v in ts) / len(ts), 3) if ts else None,
                "number_recall": round(sum(n in hyp for n in nums) / len(nums), 3) if nums else None,
                "cer": round(levenshtein(gt, hyp) / len(gt), 3),
                "lost_lines": [l[:30] for l, v in bs if v < 60],
                "sec": times[f"{b}_{p}"],
            })
    (OUT / "scores.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    kinds = ["render_pscript", "render_ezpdf", "render_msprint", "scan", "all"]
    print(f"{'engine':14} {'kind':15} {'유실':>5} {'정확':>5} {'유사도':>5} {'표유실':>5} {'숫자':>5} {'CER':>5} {'초/쪽':>5}")
    for e in engines:
        for k in kinds:
            rs = [r for r in rows if r["engine"] == e and (k == "all" or r["kind"] == k)]
            bl = sum(r["body_lines"] for r in rs)
            w = lambda key: sum(r[key] * r["body_lines"] for r in rs) / bl
            tr = [r for r in rs if r["table_lost"] is not None]
            tl = sum(r["table_lost"] * r["table_lines"] for r in tr) / sum(r["table_lines"] for r in tr) if tr else float("nan")
            nr = [r["number_recall"] for r in rs if r["number_recall"] is not None]
            gc = sum(r["gt_chars"] for r in rs)
            print(f"{e:14} {k:15} {w('body_lost'):5.3f} {w('body_exact'):5.3f} {w('body_sim'):5.1f} {tl:5.3f} "
                  f"{sum(nr) / len(nr):5.3f} {sum(r['cer'] * r['gt_chars'] for r in rs) / gc:5.2f} "
                  f"{sum(r['sec'] for r in rs) / len(rs):5.1f}")


if __name__ == "__main__":
    {"render": render, "score": score}.get(sys.argv[1], lambda: run(sys.argv[2]))()
