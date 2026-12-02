"""Compare native PDF extraction with Korean OCR for one local PDF page.

Example:
  uv run --with pymupdf --with paddleocr==3.7.0 --with paddlepaddle==3.3.1 python docs/research/ocr_probe.py "C:/path/report.pdf" 72

Only prints extracted text and timing. A human must compare it with the page.
"""
import argparse
import os
import time
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from paddleocr import PaddleOCR


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("page", type=int, help="1-based PDF page number")
    args = parser.parse_args()
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"

    with pymupdf.open(args.pdf) as document:
        page = document[args.page - 1]
        native = page.get_text()
        with TemporaryDirectory(prefix="rail_ocr_") as temp:
            image_path = Path(temp) / "page.png"
            page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).save(image_path)
            ocr = PaddleOCR(
                lang="korean",
                enable_mkldnn=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
            started = time.perf_counter()
            result = ocr.predict(str(image_path))[0]
            elapsed = time.perf_counter() - started

    print("PDF:", args.pdf.name, "page:", args.page)
    print("versions:", version("pymupdf"), version("paddleocr"), version("paddlepaddle"))
    print("OCR prediction seconds:", round(elapsed, 2))
    print("=== NATIVE ===")
    print(native)
    print("=== OCR ===")
    print("\n".join(result.get("rec_texts", [])))


if __name__ == "__main__":
    main()
