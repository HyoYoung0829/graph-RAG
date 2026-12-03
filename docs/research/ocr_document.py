"""Local, resumable OCR diagnostic for a scanned survey document.

Example:
 uv run --with pymupdf --with paddleocr==3.7.0 --with paddlepaddle==3.3.1 python docs/research/ocr_document.py "data/raw/report.pdf" --last-page 10

OCR output contains report text and remains locally in ignored data/processed/.
"""
import argparse
import hashlib
import json
import os
import time
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from paddleocr import PaddleOCR

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--first-page", type=int, default=1)
    parser.add_argument("--last-page", type=int)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.first_page < 1 or args.threads < 1 or (args.last_page and args.last_page < args.first_page):
        parser.error("invalid page range or thread count")
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    os.environ["OMP_NUM_THREADS"] = str(args.threads)
    document_hash = hashlib.sha256(args.pdf.read_bytes()).hexdigest()
    directory = ROOT / "data/processed" / ("ocr-" + document_hash[:16])
    directory.mkdir(parents=True, exist_ok=True)
    print("source:", args.pdf.name, "sha256:", document_hash, "output:", directory, flush=True)
    model = PaddleOCR(
        lang="korean", enable_mkldnn=False, cpu_threads=args.threads,
        use_doc_orientation_classify=False, use_doc_unwarping=False,
        use_textline_orientation=False,
    )
    failed = []
    with pymupdf.open(args.pdf) as document, TemporaryDirectory(prefix="rail_doc_ocr_") as temp:
        end = min(args.last_page or len(document), len(document))
        for index in range(args.first_page - 1, end):
            output = directory / f"page-{index + 1:04}.json"
            if output.exists():
                saved = json.loads(output.read_text(encoding="utf-8"))
                if saved["sha256"] != document_hash or saved["page"] != index + 1:
                    raise ValueError(f"Unexpected existing result: {output}")
                print("cached", index + 1, flush=True)
                continue
            try:
                image = Path(temp) / "page.png"
                document[index].get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4), alpha=False).save(image)
                started = time.perf_counter()
                result = model.predict(str(image))[0]
                payload = {
                    "sha256": document_hash,
                    "page": index + 1,
                    "scale": 1.4,
                    "engine": "PaddleOCR korean_PP-OCRv5_mobile_rec",
                    "paddleocr_version": version("paddleocr"),
                    "paddlepaddle_version": version("paddlepaddle"),
                    "pymupdf_version": version("pymupdf"),
                    "cpu_threads": args.threads,
                    "prediction_seconds": round(time.perf_counter() - started, 2),
                    "lines": list(result.get("rec_texts", [])),
                }
                temporary = output.with_suffix(".tmp")
                temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                temporary.replace(output)
                print("page", index + 1, "seconds", payload["prediction_seconds"],
                      "lines", len(payload["lines"]), flush=True)
            except Exception as error:
                failed.append(index + 1)
                print("FAILED", index + 1, type(error).__name__, str(error), flush=True)
    if failed:
        raise SystemExit(f"Failed pages: {failed}")


if __name__ == "__main__":
    main()
