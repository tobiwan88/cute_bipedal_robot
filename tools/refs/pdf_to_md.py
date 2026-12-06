#!/usr/bin/env python3
"""Convert the PDFs in references/ to searchable Markdown with one page marker per PDF page.

    python3 tools/refs/pdf_to_md.py                    # every references/*.pdf -> references/text/<name>.md
    python3 tools/refs/pdf_to_md.py ina226 tps62933    # only files whose name starts with these
    python3 tools/refs/pdf_to_md.py --ocr              # also OCR image-only pages (needs tesseract)
    python3 tools/refs/pdf_to_md.py --selftest

Engines, local only (no document leaves the machine, no API key):
  1. pymupdf4llm (optional: `uv pip install pymupdf4llm`): tables become Markdown tables. PyMuPDF is AGPL-3.0:
     a developer tool here, nothing from it is committed or shipped.
  2. fallback `pdftotext -layout` (poppler): plain text per page, columns kept by layout.
Every page starts with `<!-- page N -->` so a value is cited as `<file>.pdf pN`. Scanned pages (no text layer) are
listed as `OCR-NEEDED` in the output header; `--ocr` turns on tesseract through pymupdf4llm. A hosted OCR service
(for example Mistral OCR) would upload the file and needs an API key: not used; datasheets here have a text layer.
The Markdown is a reading aid: a number that enters config or a decision is checked against the PDF page.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFS = ROOT / "references"
OUT = REFS / "text"


def page_count(pdf):
    if shutil.which("pdfinfo"):
        m = re.search(r"^Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout, re.M)
        if m:
            return int(m.group(1))
    import pymupdf
    return len(pymupdf.open(pdf))


def pages_pymupdf4llm(pdf, n, ocr):
    import pymupdf4llm
    for i in range(n):
        yield pymupdf4llm.to_markdown(str(pdf), pages=[i], show_progress=False, use_ocr=ocr)


def pages_pdftotext(pdf, n, ocr):
    for i in range(1, n + 1):
        yield subprocess.run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), str(pdf), "-"],
                             capture_output=True, text=True, check=True).stdout


def engine():
    try:
        import pymupdf4llm  # noqa: F401
        return "pymupdf4llm", pages_pymupdf4llm
    except ImportError:
        if shutil.which("pdftotext"):
            return "pdftotext -layout", pages_pdftotext
    sys.exit("pdf_to_md: install pymupdf4llm (uv pip install pymupdf4llm) or poppler (pdftotext)")


def convert(pdf, ocr):
    name, fn = engine()
    n = page_count(pdf)
    parts, empty = [], []
    for i, md in enumerate(fn(pdf, n, ocr), 1):
        md = re.sub(r"\n{3,}", "\n\n", md).strip()
        if len(re.sub(r"\W", "", md)) < 20:
            empty.append(i)
        parts.append(f"<!-- page {i} -->\n\n{md}\n")
    head = f"<!-- source: {pdf.name}; pages: {n}; engine: {name}" + (f"; OCR-NEEDED pages: {empty}" if empty else "") + " -->\n\n"
    OUT.mkdir(exist_ok=True)
    (OUT / (pdf.stem + ".md")).write_text(head + "\n".join(parts), encoding="utf-8")
    return n, empty


def selftest():
    assert re.sub(r"\n{3,}", "\n\n", "a\n\n\n\nb") == "a\n\nb"
    assert len(re.sub(r"\W", "", "  ---  ")) < 20
    print("pdf_to_md selftest: OK")


def main(argv):
    ocr = "--ocr" in argv
    prefixes = [a for a in argv if not a.startswith("--")]
    pdfs = [p for p in sorted(REFS.glob("*.pdf")) if not prefixes or any(p.name.startswith(x) for x in prefixes)]
    if not pdfs:
        sys.exit("pdf_to_md: no PDF matches in references/")
    for pdf in pdfs:
        n, empty = convert(pdf, ocr)
        print(f"{pdf.name}: {n} pages" + (f", no text layer on {empty}" if empty else ""))
    print("pdf_to_md: OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main(sys.argv[1:])
