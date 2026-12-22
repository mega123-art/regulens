"""Step 2: turn each PDF in data/ into Markdown text in parsed/."""
import sys
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

# OCR reads text from pictures of pages. Our PDFs already contain text, so it is off.
options = PdfPipelineOptions(do_ocr=False)
converter = DocumentConverter(
    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
)

out_dir = Path("parsed")
out_dir.mkdir(exist_ok=True)

# `python parse.py data/x.pdf` reads one file; with no argument it reads them all.
files = [Path(a) for a in sys.argv[1:]] or sorted(Path("data").glob("*.pdf"))
for pdf in files:
    document = converter.convert(pdf).document
    # One page at a time, each marked, so chunk.py knows which page text came from.
    text = "\n\n".join(
        f"<!-- page {n} -->\n{document.export_to_markdown(page_no=n)}" for n in sorted(document.pages)
    )
    # A file that "worked" but produced nothing must stop the run, not pass silently.
    if len(text.strip()) < 500:
        sys.exit(f"ERROR: almost no text from {pdf}")
    (out_dir / f"{pdf.stem}.md").write_text(text)
    # The full layout (tables, positions on the page), so we need not parse again later.
    document.save_as_json(out_dir / f"{pdf.stem}.json")
    print(f"{pdf.name}: {len(text):,} characters", flush=True)
